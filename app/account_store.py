"""Tài khoản người dùng. API key không lưu ở đây và không gửi cho người học.

Free Public Beta identity & security architecture (F1, F3, F4):
- Additive, transactional, idempotent schema migrations (concurrency-safe via
  ``BEGIN IMMEDIATE`` + ``busy_timeout``).
- Preserves legacy accounts (id, username, PBKDF2 hash, sessions, study_sync data).
  Legacy email-less accounts keep ``email = ''`` and ``email_verified = 0`` (never
  falsely marked email-verified) while continuing to authenticate by username.
- Anti-pre-hijacking pending registrations: unverified signups live in
  ``pending_registrations`` keyed by ``tx_id`` with their own password hash and
  HMAC-SHA256 keyed OTP hash. Verification atomically activates ONLY the verified
  registration transaction and invalidates competing pending rows.
- Modern ``scrypt`` password hashing for new accounts and password changes/resets,
  while seamlessly verifying legacy PBKDF2-HMAC-SHA256 hashes.
- Equal Free Public Beta Pilot access for all verified accounts:
  ``plan_tier = 'beta_pilot'``, ``ai_enabled = 1``, ``sync_enabled = 1``.
"""

from __future__ import annotations

import calendar
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

DB_FILE = "accounts.db"
IDENTITY_LEDGER_FILE = "accounts.identity-ledger.json"
SCHEMA_VERSION = 2
TOKEN_DAYS = 30
OTP_TTL_SECONDS = 15 * 60
OTP_MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
MIN_NEW_PASSWORD_LEN = 10
MAX_NEW_PASSWORD_LEN = 128

_EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
_OTP_RE = re.compile(r"^[0-9]{6}$")
_SCHEMA_LOCK = threading.Lock()
_SCRYPT_PREFIX = "scrypt$16384$8$1$"


class ConfigurationError(RuntimeError):
    """Raised when required server security configuration (e.g. OTP secret) is missing."""


class IdentityRecoveryError(ConfigurationError):
    """Raised when no trustworthy account-ID boundary exists (missing/stale recovery metadata)."""


class CleanupRefusedError(ConfigurationError):
    """Raised before the clean-up changes anything. ``reason`` is a fixed safe code."""

    def __init__(self, database: str, reason: str) -> None:
        self.database = database
        self.reason = reason
        super().__init__(f"{database}: {reason}; nothing was changed.")


class ErasureIncompleteError(RuntimeError):
    """Raised when an erasure did not finish. Repair the named database and run it again."""


class CooldownError(ValueError):
    """Raised when a verification resend is attempted during the cooldown period."""

    def __init__(self, retry_after: int) -> None:
        self.retry_after = max(1, int(retry_after))
        super().__init__(
            f"Please wait {self.retry_after} seconds before requesting another code."
        )


def db_path(folder: Optional[str] = None) -> str:
    root = folder or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(root, DB_FILE)


def _utc_now_str(ts: Optional[float] = None) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ts if ts is not None else time.time()))


def _utc_timestamp(text: str) -> int:
    return calendar.timegm(time.strptime(text, "%Y-%m-%d %H:%M:%S"))


def _ensure_schema(connection: sqlite3.Connection) -> None:
    """Additive, transactional, idempotent schema initialization & migration."""
    with _SCHEMA_LOCK:
        connection.execute("PRAGMA busy_timeout=5000")
        try:
            connection.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError:
            pass

        if not connection.in_transaction:
            connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )"""
            )

            existing_cols = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(users)").fetchall()
            }
            additive_columns = (
                ("email", "TEXT NOT NULL DEFAULT ''"),
                ("email_verified", "INTEGER NOT NULL DEFAULT 0"),
                ("plan_tier", "TEXT NOT NULL DEFAULT 'beta_pilot'"),
                ("ai_enabled", "INTEGER NOT NULL DEFAULT 1"),
                ("sync_enabled", "INTEGER NOT NULL DEFAULT 1"),
                ("research_opt_in", "INTEGER NOT NULL DEFAULT 0"),
                ("research_opt_in_updated_at", "TEXT NOT NULL DEFAULT ''"),
                ("age_confirmed_18_plus", "INTEGER NOT NULL DEFAULT 0"),
                ("age_confirmed_at", "TEXT NOT NULL DEFAULT ''"),
                ("updated_at", "TEXT NOT NULL DEFAULT ''"),
            )
            for col_name, col_def in additive_columns:
                if col_name not in existing_cols:
                    connection.execute(
                        f"ALTER TABLE users ADD COLUMN {col_name} {col_def}"
                    )

            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique "
                "ON users(email) WHERE email != ''"
            )

            connection.execute(
                """CREATE TABLE IF NOT EXISTS pending_registrations (
                    tx_id TEXT PRIMARY KEY,
                    email TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    research_opt_in INTEGER NOT NULL DEFAULT 0,
                    age_confirmed_18_plus INTEGER NOT NULL DEFAULT 0,
                    code_hash TEXT NOT NULL,
                    code_salt TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 5,
                    resend_available_at INTEGER NOT NULL,
                    consumed_at INTEGER,
                    created_at TEXT NOT NULL
                )"""
            )
            pending_cols = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(pending_registrations)").fetchall()
            }
            if "age_confirmed_18_plus" not in pending_cols:
                connection.execute(
                    "ALTER TABLE pending_registrations ADD COLUMN age_confirmed_18_plus INTEGER NOT NULL DEFAULT 0"
                )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_pending_reg_email "
                "ON pending_registrations(email, consumed_at)"
            )

            connection.execute(
                """CREATE TABLE IF NOT EXISTS password_reset_codes (
                    reset_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    email TEXT NOT NULL,
                    code_hash TEXT NOT NULL,
                    code_salt TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 5,
                    consumed_at INTEGER,
                    created_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_password_reset_email "
                "ON password_reset_codes(email, consumed_at)"
            )

            connection.execute(
                """CREATE TABLE IF NOT EXISTS data_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    request_type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'received',
                    created_at TEXT NOT NULL
                )"""
            )

            # Pseudonymous erasure ledger (integer user_id + UTC timestamp only) so
            # deleted IDs are never reused and disaster backup restores cannot resurrect erased users.
            connection.execute(
                """CREATE TABLE IF NOT EXISTS erased_user_ids (
                    user_id INTEGER PRIMARY KEY,
                    erased_at TEXT NOT NULL
                )"""
            )

            # Unfinished erasures only. Keeps the hashed auth_limits bucket keys (never the
            # username/email) that a retry needs once the users row is gone.
            connection.execute(
                """CREATE TABLE IF NOT EXISTS erasure_journal (
                    user_id INTEGER PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    auth_buckets TEXT NOT NULL
                )"""
            )

            # Monotonic high-water mark for user_id allocation (never decreases on DELETE).
            hwm_row = connection.execute(
                "SELECT value FROM schema_meta WHERE key = 'last_allocated_user_id'"
            ).fetchone()
            stored_hwm = (
                int(hwm_row["value"])
                if hwm_row is not None and str(hwm_row["value"]).isdigit()
                else 0
            )
            observed_max = max(
                stored_hwm,
                int(connection.execute("SELECT COALESCE(MAX(id), 0) FROM users").fetchone()[0] or 0),
                int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM sessions").fetchone()[0] or 0),
                int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM data_requests").fetchone()[0] or 0),
                int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM password_reset_codes").fetchone()[0] or 0),
                int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM erased_user_ids").fetchone()[0] or 0),
            )
            connection.execute(
                "INSERT INTO schema_meta(key, value) VALUES ('last_allocated_user_id', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(observed_max),),
            )

            # Preserve monotonic high-water mark even across raw manual SQL INSERT/DELETE on users.
            connection.execute(
                """CREATE TRIGGER IF NOT EXISTS trg_users_preserve_hwm_after_delete
                   AFTER DELETE ON users
                   BEGIN
                       INSERT INTO schema_meta(key, value)
                       VALUES ('last_allocated_user_id', CAST(OLD.id AS TEXT))
                       ON CONFLICT(key) DO UPDATE SET value = CAST(
                           CASE
                               WHEN CAST(schema_meta.value AS INTEGER) >= OLD.id
                               THEN CAST(schema_meta.value AS INTEGER)
                               ELSE OLD.id
                           END AS TEXT
                       );
                   END"""
            )
            connection.execute(
                """CREATE TRIGGER IF NOT EXISTS trg_users_preserve_hwm_after_insert
                   AFTER INSERT ON users
                   BEGIN
                       INSERT INTO schema_meta(key, value)
                       VALUES ('last_allocated_user_id', CAST(NEW.id AS TEXT))
                       ON CONFLICT(key) DO UPDATE SET value = CAST(
                           CASE
                               WHEN CAST(schema_meta.value AS INTEGER) >= NEW.id
                               THEN CAST(schema_meta.value AS INTEGER)
                               ELSE NEW.id
                           END AS TEXT
                       );
                   END"""
            )

            # Only an allocator that reserves the ID in the same transaction may insert a user.
            # The trigger lives in accounts.db, so it still binds after a rollback to code
            # (e.g. PR #50) that lets SQLite pick MAX(id) + 1 and has no 18+ check.
            connection.execute(
                """CREATE TRIGGER IF NOT EXISTS trg_users_require_reserved_id
                   AFTER INSERT ON users
                   BEGIN
                       SELECT RAISE(ABORT, 'account creation requires a reserved user_id')
                       WHERE NOT EXISTS (
                           SELECT 1 FROM schema_meta
                           WHERE key = 'reserved_user_id' AND value = CAST(NEW.id AS TEXT)
                       );
                       DELETE FROM schema_meta WHERE key = 'reserved_user_id';
                   END"""
            )

            connection.execute(
                "INSERT INTO schema_meta(key, value) VALUES ('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(SCHEMA_VERSION),),
            )
            connection.commit()
        except Exception:
            try:
                connection.rollback()
            except sqlite3.Error:
                pass
            raise


def _open_accounts_db(folder: Optional[str] = None) -> sqlite3.Connection:
    path = db_path(folder)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5.0)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA secure_delete=ON")
        _ensure_schema(connection)
        _link_identity_ledger(connection, folder)
    except Exception:
        connection.close()
        raise
    return connection


def _require_secure_delete(connection: sqlite3.Connection) -> None:
    """Refuse to delete personal data that SQLite would leave readable in free space.

    The setting belongs to one connection and its default depends on how SQLite was built,
    so it is read back. ``2`` (FAST) does not overwrite freed pages and is not enough.
    """
    row = connection.execute("PRAGMA secure_delete").fetchone()
    if row is None or int(row[0]) != 1:
        raise ConfigurationError("SQLite secure_delete is off; nothing was deleted.")


def connect(folder: Optional[str] = None) -> sqlite3.Connection:
    """Open accounts.db, refusing a restored snapshot that brings back an erased account."""
    connection = _open_accounts_db(folder)
    try:
        resurrected = _resurrected_user_ids(connection, folder)
        if resurrected:
            raise IdentityRecoveryError(
                f"accounts.db contains erased user_id(s) {resurrected}. Keep the service stopped "
                "and finish erase_account_records() or reconcile_after_restore()."
            )
    except Exception:
        connection.close()
        raise
    return connection


# --- Identity ledger: allocation high-water mark + erased IDs, kept outside accounts.db ---
#
# accounts.db cannot prove which IDs were allocated after the snapshot it was restored from.
# The ledger is a small file beside it that is written before the matching accounts.db commit,
# so it may run ahead of the database (an ID is skipped) but never behind it. Every write
# happens while the caller holds BEGIN IMMEDIATE on accounts.db, which serializes writers.


def identity_ledger_path(folder: Optional[str] = None) -> str:
    return os.path.join(os.path.dirname(db_path(folder)), IDENTITY_LEDGER_FILE)


def _retry_windows_sharing(action):
    """Windows briefly denies open/replace while another thread has the file open."""
    for _ in range(50 if os.name == "nt" else 0):
        try:
            return action()
        except PermissionError:
            time.sleep(0.01)
    return action()


def _read_identity_ledger(folder: Optional[str]) -> Dict[str, Any]:
    path = identity_ledger_path(folder)

    def _load() -> Any:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    try:
        ledger = _retry_windows_sharing(_load)
        valid = (
            isinstance(ledger["ledger_id"], str)
            and bool(ledger["ledger_id"])
            and type(ledger["high_water_mark"]) is int
            and ledger["high_water_mark"] >= 0
            and all(
                1 <= int(uid) <= ledger["high_water_mark"] and _utc_timestamp(entry["started_at"]) > 0
                for uid, entry in ledger["erased"].items()
            )
        )
    except FileNotFoundError as error:
        raise IdentityRecoveryError(f"Identity ledger is missing: {path}") from error
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise IdentityRecoveryError(f"Identity ledger is unreadable: {path}") from error
    if not valid:
        raise IdentityRecoveryError(f"Identity ledger is invalid: {path}")
    return ledger


def _write_identity_ledger(folder: Optional[str], ledger: Dict[str, Any]) -> None:
    """Durably replace the ledger. Caller holds BEGIN IMMEDIATE on accounts.db."""
    path = identity_ledger_path(folder)
    tmp = f"{path}.{secrets.token_hex(8)}.tmp"
    try:
        descriptor = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(ledger, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        _retry_windows_sharing(lambda: os.replace(tmp, path))
        if os.name == "posix":
            directory = os.open(os.path.dirname(path), os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    except OSError as error:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise IdentityRecoveryError(f"Identity ledger could not be written: {path}") from error


def _get_meta(connection: sqlite3.Connection, key: str) -> Optional[str]:
    row = connection.execute("SELECT value FROM schema_meta WHERE key = ?", (key,)).fetchone()
    return None if row is None else str(row["value"])


def _set_meta(connection: sqlite3.Connection, key: str, value: str) -> None:
    connection.execute(
        "INSERT INTO schema_meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _db_high_water_mark(connection: sqlite3.Connection) -> int:
    """Highest user_id accounts.db itself has evidence of."""
    stored = _get_meta(connection, "last_allocated_user_id") or ""
    evidence = [int(stored) if stored.isdigit() else 0]
    for table, column in (
        ("users", "id"),
        ("sessions", "user_id"),
        ("data_requests", "user_id"),
        ("password_reset_codes", "user_id"),
        ("erased_user_ids", "user_id"),
    ):
        evidence.append(
            int(connection.execute(f"SELECT COALESCE(MAX({column}), 0) FROM {table}").fetchone()[0])
        )
    return max(evidence)


def _link_identity_ledger(connection: sqlite3.Connection, folder: Optional[str]) -> None:
    """Create the ledger on the first upgrade, or adopt it for a database that predates it.

    A database that was already linked never gets a replacement ledger: its loss must block
    account creation. Failure here does not block sign-in, it leaves creation blocked.
    """
    if _get_meta(connection, "identity_ledger_id") is not None:
        return
    connection.execute("BEGIN IMMEDIATE")
    try:
        if _get_meta(connection, "identity_ledger_id") is None:
            observed = _db_high_water_mark(connection)
            if os.path.lexists(identity_ledger_path(folder)):
                ledger = _read_identity_ledger(folder)
                if ledger["high_water_mark"] < observed:
                    raise IdentityRecoveryError("Identity ledger is older than accounts.db.")
            else:
                for name, path in _default_companion_paths(folder).items():
                    if os.path.isfile(path):
                        observed = max(observed, _companion_max_user_id(name, path))
                ledger = {
                    "ledger_id": secrets.token_hex(16),
                    "high_water_mark": observed,
                    "erased": {
                        str(row["user_id"]): {"started_at": str(row["erased_at"]), "completed_at": None}
                        for row in connection.execute("SELECT user_id, erased_at FROM erased_user_ids")
                    },
                }
                _write_identity_ledger(folder, ledger)
            _set_meta(connection, "identity_ledger_id", ledger["ledger_id"])
        connection.commit()
    except (IdentityRecoveryError, sqlite3.Error) as error:
        connection.rollback()
        sys.stderr.write(f"[accounts] account creation blocked: {error}\n")


def _trusted_identity_ledger(
    connection: sqlite3.Connection, folder: Optional[str]
) -> Dict[str, Any]:
    """Return the ledger, or fail closed when it cannot prove which IDs were allocated."""
    ledger = _read_identity_ledger(folder)
    if _get_meta(connection, "identity_ledger_id") != ledger["ledger_id"]:
        raise IdentityRecoveryError("Identity ledger does not belong to this accounts.db.")
    if ledger["high_water_mark"] < _db_high_water_mark(connection):
        raise IdentityRecoveryError("Identity ledger is older than accounts.db.")
    for row in connection.execute("SELECT user_id FROM erased_user_ids"):
        if str(row["user_id"]) not in ledger["erased"]:
            raise IdentityRecoveryError("Identity ledger is missing an erased user_id.")
    return ledger


def _require_companion_agreement(
    ledger: Dict[str, Any], folder: Optional[str], supplied: Optional[Dict[str, str]] = None
) -> None:
    """Fail closed when surviving companion data belongs to an ID the ledger never allocated.

    An old accounts.db restored together with its equally old ledger looks consistent; only the
    companion databases can contradict it. Runs for account creation, erasure and recovery, never
    for sign-in or study requests. The ledger is not advanced: that would hide the conflict.
    """
    for name, path in {**_default_companion_paths(folder), **(supplied or {})}.items():
        if not os.path.isfile(path):
            continue
        try:
            highest = _companion_max_user_id(name, path)
        except sqlite3.Error as error:
            raise IdentityRecoveryError(f"{name} database could not be read: {error}") from error
        if highest > ledger["high_water_mark"]:
            raise IdentityRecoveryError(f"Identity ledger is older than the {name} database.")


def _resurrected_user_ids(connection: sqlite3.Connection, folder: Optional[str]) -> list[int]:
    try:
        ledger = _read_identity_ledger(folder)
    except IdentityRecoveryError:
        return []  # Creation is blocked separately; existing accounts keep signing in.
    if _get_meta(connection, "identity_ledger_id") != ledger["ledger_id"]:
        return []
    return [
        uid
        for uid in sorted(int(key) for key in ledger["erased"])
        if connection.execute("SELECT 1 FROM users WHERE id = ?", (uid,)).fetchone()
    ]


def _hash_password_legacy(password: str, salt: str) -> str:
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000
    )
    return digest.hex()


def _hash_password_modern(password: str, salt: str) -> str:
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return _SCRYPT_PREFIX + digest.hex()


def _hash_password(password: str, salt: str) -> str:
    """Hash a password with modern scrypt for all newly written credentials."""
    return _hash_password_modern(password, salt)


def _verify_password(password: str, salt: str, stored_hash: str) -> bool:
    """Verify both modern scrypt hashes and legacy PBKDF2-HMAC-SHA256 hashes."""
    if not stored_hash or not salt:
        return False
    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 5:
            return False
        try:
            n_val = int(parts[1])
            r_val = int(parts[2])
            p_val = int(parts[3])
        except ValueError:
            return False
        expected_hex = parts[4]
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=n_val,
            r=r_val,
            p=p_val,
            dklen=32,
        ).hex()
        return len(digest) == len(expected_hex) and hmac.compare_digest(
            digest, expected_hex
        )
    actual = _hash_password_legacy(password, salt)
    return len(actual) == len(stored_hash) and hmac.compare_digest(actual, stored_hash)


def normalize_email(raw_email: str) -> str:
    email = (raw_email or "").strip().lower()
    if not email or len(email) > 254 or any(ord(ch) < 32 for ch in email):
        raise ValueError("Please enter a valid email address.")
    if not _EMAIL_RE.match(email):
        raise ValueError("Please enter a valid email address.")
    local_part, _, domain_part = email.partition("@")
    if len(local_part) > 64 or ".." in local_part or ".." in domain_part:
        raise ValueError("Please enter a valid email address.")
    return email


def validate_new_password(password: str) -> None:
    if not isinstance(password, str):
        raise ValueError("Password must be between 10 and 128 characters.")
    if len(password) < MIN_NEW_PASSWORD_LEN or len(password) > MAX_NEW_PASSWORD_LEN:
        raise ValueError("Password must be between 10 and 128 characters.")
    if not password.strip():
        raise ValueError("Password cannot be blank spaces only.")


def validate_age_confirmation(age_confirmed_18_plus: Any) -> None:
    """Fail closed unless caller provides explicit boolean True for 18+ eligibility.

    Does not collect date of birth or identity documents.
    """
    if age_confirmed_18_plus is not True:
        raise ValueError("You must confirm that you are at least 18 years old to register.")


def _require_otp_secret() -> bytes:
    secret = (os.getenv("OTP_HMAC_SECRET") or "").strip()
    if len(secret) < 32:
        raise ConfigurationError("OTP signing secret is not configured.")
    return secret.encode("utf-8")


def _generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _hash_otp(
    code: str,
    *,
    purpose: str,
    email: str,
    tx_id: str,
    code_salt: str,
    secret: bytes,
) -> str:
    msg = f"{purpose}|{email}|{tx_id}|{code_salt}|{code}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def _user_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": int(row["id"]),
        "username": str(row["username"]),
        "email": str(row["email"] or ""),
        "email_verified": bool(row["email_verified"]),
        "plan_tier": str(row["plan_tier"] or "beta_pilot"),
        "ai_enabled": bool(row["ai_enabled"]),
        "sync_enabled": bool(row["sync_enabled"]),
        "research_opt_in": bool(row["research_opt_in"]),
        "research_opt_in_updated_at": str(row["research_opt_in_updated_at"] or ""),
        "age_confirmed_18_plus": bool(row["age_confirmed_18_plus"]),
        "age_confirmed_at": str(row["age_confirmed_at"] or ""),
        "created_at": str(row["created_at"] or ""),
    }


def _allocate_next_user_id(connection: sqlite3.Connection, folder: Optional[str]) -> int:
    """Allocate a strictly monotonic, non-reusable user_id inside an active BEGIN IMMEDIATE.

    Prevents SQLite INTEGER PRIMARY KEY from ever reusing a deleted highest user_id
    and exposing residual data in companion databases (study_sync.db, ai_quota.db, etc.).
    The ledger advances first: if this transaction then fails, the ID is skipped, not reused.
    """
    ledger = _trusted_identity_ledger(connection, folder)
    _require_companion_agreement(ledger, folder)
    next_id = int(ledger["high_water_mark"]) + 1
    ledger["high_water_mark"] = next_id
    _write_identity_ledger(folder, ledger)
    _set_meta(connection, "last_allocated_user_id", str(next_id))
    _set_meta(connection, "reserved_user_id", str(next_id))
    return next_id


def add_user(username: str, password: str, folder: Optional[str] = None) -> None:
    """CLI/legacy account creation. Preserves legacy >=6 char test/CLI compatibility."""
    name = username.strip().lower()
    if len(name) < 3 or len(password) < 6:
        raise ValueError("Tên tài khoản cần ít nhất 3 ký tự và mật khẩu ít nhất 6 ký tự.")
    salt = secrets.token_hex(16)
    now_str = _utc_now_str()
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        conflict = connection.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (name, name),
        ).fetchone()
        if conflict is not None:
            connection.rollback()
            raise ValueError(f"Tài khoản “{name}” đã có.")
        next_uid = _allocate_next_user_id(connection, folder)
        connection.execute(
            """INSERT INTO users (
                id, username, password_hash, salt, active, created_at,
                email, email_verified, plan_tier, ai_enabled, sync_enabled,
                research_opt_in, research_opt_in_updated_at, updated_at
            ) VALUES (?, ?, ?, ?, 1, ?, '', 0, 'beta_pilot', 1, 1, 0, '', ?)""",
            (next_uid, name, _hash_password_legacy(password, salt), salt, now_str, now_str),
        )
        connection.commit()
    except sqlite3.IntegrityError as error:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise ValueError(f"Tài khoản “{name}” đã có.") from error
    finally:
        connection.close()


def list_users(folder: Optional[str] = None) -> list:
    connection = connect(folder)
    try:
        rows = connection.execute(
            "SELECT username, email, email_verified, plan_tier, active, created_at "
            "FROM users ORDER BY username"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def set_password(username: str, password: str, folder: Optional[str] = None) -> None:
    """Admin CLI password update. Revokes all existing sessions for that user."""
    name = username.strip().lower()
    if len(password) < 6:
        raise ValueError("Mật khẩu cần ít nhất 6 ký tự.")
    salt = secrets.token_hex(16)
    now_str = _utc_now_str()
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT id FROM users WHERE username = ? OR (email = ? AND email_verified = 1)",
            (name, name),
        ).fetchone()
        if row is None:
            connection.rollback()
            raise ValueError("Không thấy tài khoản này.")
        uid = int(row["id"])
        connection.execute(
            "UPDATE users SET password_hash = ?, salt = ?, updated_at = ? WHERE id = ?",
            (_hash_password_modern(password, salt), salt, now_str, uid),
        )
        connection.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        connection.commit()
    finally:
        connection.close()


def set_active(username: str, active: bool, folder: Optional[str] = None) -> None:
    name = username.strip().lower()
    now_str = _utc_now_str()
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT id FROM users WHERE username = ? OR (email = ? AND email_verified = 1)",
            (name, name),
        ).fetchone()
        if row is None:
            connection.rollback()
            raise ValueError("Không thấy tài khoản này.")
        uid = int(row["id"])
        connection.execute(
            "UPDATE users SET active = ?, updated_at = ? WHERE id = ?",
            (1 if active else 0, now_str, uid),
        )
        if not active:
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        connection.commit()
    finally:
        connection.close()


def set_account_permissions(
    username: str,
    *,
    ai_enabled: Optional[bool] = None,
    sync_enabled: Optional[bool] = None,
    plan_tier: Optional[str] = None,
    folder: Optional[str] = None,
) -> None:
    """Explicit server-side entitlement update helper (commercial-ready boundary)."""
    name = username.strip().lower()
    now_str = _utc_now_str()
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT id, ai_enabled, sync_enabled, plan_tier FROM users "
            "WHERE username = ? OR (email = ? AND email_verified = 1)",
            (name, name),
        ).fetchone()
        if row is None:
            connection.rollback()
            raise ValueError("Không thấy tài khoản này.")
        uid = int(row["id"])
        next_ai = int(row["ai_enabled"]) if ai_enabled is None else (1 if ai_enabled else 0)
        next_sync = int(row["sync_enabled"]) if sync_enabled is None else (1 if sync_enabled else 0)
        next_tier = str(row["plan_tier"]) if plan_tier is None else str(plan_tier).strip()
        connection.execute(
            "UPDATE users SET ai_enabled = ?, sync_enabled = ?, plan_tier = ?, updated_at = ? WHERE id = ?",
            (next_ai, next_sync, next_tier, now_str, uid),
        )
        connection.commit()
    finally:
        connection.close()


def _stage_registration_tx(
    email: str,
    password: str,
    *,
    age_confirmed_18_plus: bool = False,
    research_opt_in: bool = False,
    staged: bool = False,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    norm_email = normalize_email(email)
    validate_new_password(password)
    validate_age_confirmation(age_confirmed_18_plus)
    secret = _require_otp_secret()
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)

    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (norm_email, norm_email),
        ).fetchone()
        if existing is not None:
            connection.rollback()
            return {
                "status": "exists",
                "tx_id": secrets.token_urlsafe(24),
                "email": norm_email,
                "code": "",
                "expires_in": OTP_TTL_SECONDS,
                "resend_after": RESEND_COOLDOWN_SECONDS,
            }

        # Prune stale expired pending rows older than 24h (and abandoned staged rows older than 1h).
        connection.execute(
            "DELETE FROM pending_registrations WHERE expires_at < ? OR (consumed_at = -1 AND expires_at < ?)",
            (ts - 86400, ts + OTP_TTL_SECONDS - 3600),
        )

        tx_id = secrets.token_urlsafe(24)
        pw_salt = secrets.token_hex(16)
        pw_hash = _hash_password_modern(password, pw_salt)
        code = _generate_otp()
        code_salt = secrets.token_hex(16)
        code_hash = _hash_otp(
            code,
            purpose="register",
            email=norm_email,
            tx_id=tx_id,
            code_salt=code_salt,
            secret=secret,
        )
        initial_consumed = -1 if staged else None
        connection.execute(
            """INSERT INTO pending_registrations (
                tx_id, email, password_hash, salt, research_opt_in,
                age_confirmed_18_plus, code_hash, code_salt, expires_at,
                attempts, max_attempts, resend_available_at, consumed_at, created_at
            ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, 0, ?, ?, ?, ?)""",
            (
                tx_id,
                norm_email,
                pw_hash,
                pw_salt,
                1 if research_opt_in else 0,
                code_hash,
                code_salt,
                ts + OTP_TTL_SECONDS,
                OTP_MAX_ATTEMPTS,
                ts + RESEND_COOLDOWN_SECONDS,
                initial_consumed,
                now_str,
            ),
        )
        connection.commit()
        return {
            "status": "pending",
            "tx_id": tx_id,
            "email": norm_email,
            "code": code,
            "expires_in": OTP_TTL_SECONDS,
            "resend_after": RESEND_COOLDOWN_SECONDS,
        }
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def start_registration(
    email: str,
    password: str,
    *,
    age_confirmed_18_plus: bool = False,
    research_opt_in: bool = False,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Start an email-verified registration transaction (anti-pre-hijacking).

    Requires explicit ``age_confirmed_18_plus=True`` (fails closed otherwise).
    Does NOT create an account row in ``users`` and does NOT overwrite other
    pending transactions for the same email. If the email collides with an
    existing account email or legacy username, returns ``status='exists'`` with
    an opaque dummy ``tx_id`` so callers can respond without enumerating accounts.
    """
    return _stage_registration_tx(
        email,
        password,
        age_confirmed_18_plus=age_confirmed_18_plus,
        research_opt_in=research_opt_in,
        staged=False,
        folder=folder,
        now=now,
    )


def stage_registration(
    email: str,
    password: str,
    *,
    age_confirmed_18_plus: bool = False,
    research_opt_in: bool = False,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Stage a pending registration row (consumed_at=-1) until email delivery succeeds."""
    return _stage_registration_tx(
        email,
        password,
        age_confirmed_18_plus=age_confirmed_18_plus,
        research_opt_in=research_opt_in,
        staged=True,
        folder=folder,
        now=now,
    )


def activate_registration(tx_id: str, *, folder: Optional[str] = None) -> bool:
    """Activate a staged pending registration after email delivery succeeds."""
    tx = (tx_id or "").strip()
    if not tx:
        return False
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        cur = connection.execute(
            "UPDATE pending_registrations SET consumed_at = NULL WHERE tx_id = ? AND consumed_at = -1",
            (tx,),
        )
        connection.commit()
        return cur.rowcount > 0
    finally:
        connection.close()


def abort_registration(tx_id: str, *, folder: Optional[str] = None) -> None:
    """Remove an undelivered staged registration row so failed sends leave no orphan."""
    tx = (tx_id or "").strip()
    if not tx:
        return
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "DELETE FROM pending_registrations WHERE tx_id = ? AND consumed_at = -1",
            (tx,),
        )
        connection.commit()
    finally:
        connection.close()


def prepare_resend_registration_code(
    email: str,
    tx_id: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Prepare a fresh OTP for a pending registration WITHOUT invalidating the existing code yet.

    Call ``commit_resend_registration_code`` only after email delivery succeeds so
    delivery failures or quota exhaustion never silently destroy a usable OTP.
    """
    norm_email = normalize_email(email)
    tx = (tx_id or "").strip()
    secret = _require_otp_secret()
    if not tx:
        return {"status": "ignored"}
    ts = int(time.time() if now is None else now)

    connection = connect(folder)
    try:
        existing = connection.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (norm_email, norm_email),
        ).fetchone()
        if existing is not None:
            return {"status": "ignored"}

        row = connection.execute(
            "SELECT tx_id, expires_at, resend_available_at, consumed_at FROM pending_registrations "
            "WHERE tx_id = ? AND email = ?",
            (tx, norm_email),
        ).fetchone()
        if (
            row is None
            or row["consumed_at"] is not None
            or int(row["expires_at"]) <= ts
        ):
            return {"status": "ignored"}

        if ts < int(row["resend_available_at"]):
            retry_after = int(row["resend_available_at"]) - ts
            raise CooldownError(retry_after)

        code = _generate_otp()
        code_salt = secrets.token_hex(16)
        code_hash = _hash_otp(
            code,
            purpose="register",
            email=norm_email,
            tx_id=tx,
            code_salt=code_salt,
            secret=secret,
        )
        return {
            "status": "resent",
            "tx_id": tx,
            "email": norm_email,
            "code": code,
            "code_salt": code_salt,
            "code_hash": code_hash,
            "ts": ts,
            "expires_in": OTP_TTL_SECONDS,
            "resend_after": RESEND_COOLDOWN_SECONDS,
        }
    finally:
        connection.close()


def commit_resend_registration_code(
    email: str,
    tx_id: str,
    code_hash: str,
    code_salt: str,
    *,
    ts: Optional[int] = None,
    folder: Optional[str] = None,
) -> bool:
    """Atomically activate a prepared registration OTP resend after email delivery succeeds."""
    norm_email = normalize_email(email)
    tx = (tx_id or "").strip()
    now_ts = int(time.time() if ts is None else ts)
    if not tx:
        return False
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        cur = connection.execute(
            """UPDATE pending_registrations
               SET code_hash = ?, code_salt = ?, expires_at = ?, attempts = 0,
                   resend_available_at = ?
               WHERE tx_id = ? AND email = ? AND consumed_at IS NULL""",
            (
                code_hash,
                code_salt,
                now_ts + OTP_TTL_SECONDS,
                now_ts + RESEND_COOLDOWN_SECONDS,
                tx,
                norm_email,
            ),
        )
        connection.commit()
        return cur.rowcount > 0
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def resend_registration_code(
    email: str,
    tx_id: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Issue a fresh single-use OTP for an existing unconsumed registration tx."""
    prepared = prepare_resend_registration_code(email, tx_id, folder=folder, now=now)
    if prepared["status"] != "resent":
        return prepared
    commit_resend_registration_code(
        prepared["email"],
        prepared["tx_id"],
        prepared["code_hash"],
        prepared["code_salt"],
        ts=prepared["ts"],
        folder=folder,
    )
    return {
        "status": "resent",
        "tx_id": prepared["tx_id"],
        "email": prepared["email"],
        "code": prepared["code"],
        "expires_in": OTP_TTL_SECONDS,
        "resend_after": RESEND_COOLDOWN_SECONDS,
    }


def verify_registration(
    email: str,
    tx_id: str,
    code: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Tuple[str, Dict[str, Any]]:
    """Atomically verify an OTP bound to ``(email, 'register', tx_id)`` and activate account."""
    norm_email = normalize_email(email)
    tx = (tx_id or "").strip()
    otp = (code or "").strip()
    secret = _require_otp_secret()
    if not tx or not _OTP_RE.match(otp):
        raise ValueError("Verification code is invalid or has expired.")
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)

    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT * FROM pending_registrations WHERE tx_id = ? AND email = ?",
            (tx, norm_email),
        ).fetchone()
        if (
            row is None
            or row["consumed_at"] is not None
            or int(row["expires_at"]) <= ts
            or int(row["attempts"]) >= int(row["max_attempts"])
        ):
            connection.rollback()
            raise ValueError("Verification code is invalid or has expired.")

        expected_hash = str(row["code_hash"])
        actual_hash = _hash_otp(
            otp,
            purpose="register",
            email=norm_email,
            tx_id=tx,
            code_salt=str(row["code_salt"]),
            secret=secret,
        )
        if not hmac.compare_digest(actual_hash, expected_hash):
            connection.execute(
                "UPDATE pending_registrations SET attempts = attempts + 1 WHERE tx_id = ?",
                (tx,),
            )
            connection.commit()
            raise ValueError("Verification code is invalid or has expired.")

        # Atomic check against concurrent account creation for the same email/username.
        conflict = connection.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (norm_email, norm_email),
        ).fetchone()
        if conflict is not None:
            connection.execute(
                "UPDATE pending_registrations SET consumed_at = ? WHERE tx_id = ?",
                (ts, tx),
            )
            connection.commit()
            raise ValueError("Verification could not be completed. Please sign in instead.")

        if int(row["age_confirmed_18_plus"]) != 1:
            connection.rollback()
            raise ValueError("You must confirm that you are at least 18 years old to register.")

        opt_in = 1 if int(row["research_opt_in"]) else 0
        opt_in_at = now_str if opt_in else ""
        user_id = _allocate_next_user_id(connection, folder)
        connection.execute(
            """INSERT INTO users (
                id, username, password_hash, salt, active, created_at,
                email, email_verified, plan_tier, ai_enabled, sync_enabled,
                research_opt_in, research_opt_in_updated_at,
                age_confirmed_18_plus, age_confirmed_at, updated_at
            ) VALUES (?, ?, ?, ?, 1, ?, ?, 1, 'beta_pilot', 1, 1, ?, ?, 1, ?, ?)""",
            (
                user_id,
                norm_email,
                str(row["password_hash"]),
                str(row["salt"]),
                now_str,
                norm_email,
                opt_in,
                opt_in_at,
                now_str,
                now_str,
            ),
        )

        # Consume this transaction AND invalidate all other competing pending txs for this email.
        connection.execute(
            "UPDATE pending_registrations SET consumed_at = ? "
            "WHERE email = ? AND consumed_at IS NULL",
            (ts, norm_email),
        )

        token = secrets.token_urlsafe(32)
        expires = ts + TOKEN_DAYS * 24 * 3600
        connection.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user_id, expires),
        )
        user_row = connection.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        connection.commit()
        return token, _user_dict(user_row)
    except ValueError:
        raise
    except sqlite3.IntegrityError as error:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise ValueError("Verification could not be completed. Please sign in instead.") from error
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def login(username: str, password: str, folder: Optional[str] = None) -> str:
    """Authenticate by legacy username OR verified email. Backward-compatible with v1.6.1.

    Serializes session issuance against concurrent password changes, password resets,
    and account deactivation via BEGIN IMMEDIATE + credential-snapshot revalidation so
    a paused login can never issue a valid session token against superseded credentials.
    """
    ident = (username or "").strip().lower()
    if not ident or not password:
        raise ValueError("Sai tên tài khoản hoặc mật khẩu.")
    connection = connect(folder)
    try:
        rows = connection.execute(
            """SELECT id, password_hash, salt, active
               FROM users
               WHERE username = ? OR (email = ? AND email_verified = 1)""",
            (ident, ident),
        ).fetchall()
        # Fail closed if ambiguous (>1 row should never happen due to collision checks).
        if len(rows) != 1:
            raise ValueError("Sai tên tài khoản hoặc mật khẩu.")
        row = rows[0]
        if not row["active"]:
            raise ValueError("Sai tên tài khoản hoặc mật khẩu.")
        uid = int(row["id"])
        expected_salt = str(row["salt"])
        expected_hash = str(row["password_hash"])
        if not _verify_password(password, expected_salt, expected_hash):
            raise ValueError("Sai tên tài khoản hoặc mật khẩu.")

        # Revalidate active status and exact credential snapshot inside BEGIN IMMEDIATE
        # before inserting a session so concurrent change_password / confirm_password_reset /
        # set_password / set_active(False) can never be raced by a paused login.
        connection.execute("BEGIN IMMEDIATE")
        fresh = connection.execute(
            "SELECT id, password_hash, salt, active FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
        if (
            fresh is None
            or not fresh["active"]
            or not hmac.compare_digest(str(fresh["password_hash"]), expected_hash)
            or not hmac.compare_digest(str(fresh["salt"]), expected_salt)
        ):
            connection.rollback()
            raise ValueError("Sai tên tài khoản hoặc mật khẩu.")

        token = secrets.token_urlsafe(32)
        expires = int(time.time()) + TOKEN_DAYS * 24 * 3600
        connection.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, uid, expires),
        )
        connection.commit()
        return token
    except ValueError:
        raise
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def user_for_token(token: str, folder: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    connection = connect(folder)
    try:
        row = connection.execute(
            """SELECT users.*
               FROM sessions
               JOIN users ON users.id = sessions.user_id
               WHERE sessions.token = ? AND sessions.expires_at > ? AND users.active = 1""",
            (token, int(time.time())),
        ).fetchone()
        return _user_dict(row) if row else None
    finally:
        connection.close()


def logout_token(token: str, folder: Optional[str] = None) -> bool:
    """Revoke one active bearer session token server-side."""
    if not token:
        return False
    connection = connect(folder)
    try:
        cursor = connection.execute("DELETE FROM sessions WHERE token = ?", (token,))
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def change_password(
    user_id: int,
    current_password: str,
    new_password: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> str:
    """Verify current password, update with scrypt, revoke old sessions, issue fresh token."""
    validate_new_password(new_password)
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT id, password_hash, salt, active FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if row is None or not row["active"]:
            connection.rollback()
            raise ValueError("Account is not available.")
        if not _verify_password(
            current_password or "", str(row["salt"]), str(row["password_hash"])
        ):
            connection.rollback()
            raise ValueError("Current password is incorrect.")
        salt = secrets.token_hex(16)
        pw_hash = _hash_password_modern(new_password, salt)
        connection.execute(
            "UPDATE users SET password_hash = ?, salt = ?, updated_at = ? WHERE id = ?",
            (pw_hash, salt, now_str, int(user_id)),
        )
        connection.execute("DELETE FROM sessions WHERE user_id = ?", (int(user_id),))
        new_token = secrets.token_urlsafe(32)
        expires = ts + TOKEN_DAYS * 24 * 3600
        connection.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (new_token, int(user_id), expires),
        )
        connection.commit()
        return new_token
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def stage_password_reset(
    email: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Stage a single-use password reset OTP (consumed_at=-1) WITHOUT invalidating existing codes yet.

    Call ``activate_password_reset`` only after email delivery succeeds, or
    ``abort_password_reset`` if delivery/quota fails, so a failed send never
    silently invalidates a previously usable recovery code.
    """
    norm_email = normalize_email(email)
    secret = _require_otp_secret()
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)

    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        user_row = connection.execute(
            "SELECT id, email FROM users WHERE email = ? AND email_verified = 1 AND active = 1",
            (norm_email,),
        ).fetchone()
        if user_row is None:
            connection.rollback()
            return None

        uid = int(user_row["id"])
        # Prune stale abandoned staged rows older than 1h.
        connection.execute(
            "DELETE FROM password_reset_codes WHERE user_id = ? AND consumed_at = -1 AND expires_at < ?",
            (uid, ts + OTP_TTL_SECONDS - 3600),
        )
        reset_id = secrets.token_urlsafe(24)
        code = _generate_otp()
        code_salt = secrets.token_hex(16)
        code_hash = _hash_otp(
            code,
            purpose="password_reset",
            email=norm_email,
            tx_id=reset_id,
            code_salt=code_salt,
            secret=secret,
        )
        connection.execute(
            """INSERT INTO password_reset_codes (
                reset_id, user_id, email, code_hash, code_salt,
                expires_at, attempts, max_attempts, consumed_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, -1, ?)""",
            (
                reset_id,
                uid,
                norm_email,
                code_hash,
                code_salt,
                ts + OTP_TTL_SECONDS,
                OTP_MAX_ATTEMPTS,
                now_str,
            ),
        )
        connection.commit()
        return {
            "reset_id": reset_id,
            "user_id": uid,
            "email": norm_email,
            "code": code,
            "expires_in": OTP_TTL_SECONDS,
            "ts": ts,
        }
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def activate_password_reset(
    reset_id: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> bool:
    """Atomically supersede prior unconsumed reset codes and activate a delivered reset code."""
    rid = (reset_id or "").strip()
    if not rid:
        return False
    ts = int(time.time() if now is None else now)
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT user_id FROM password_reset_codes WHERE reset_id = ? AND consumed_at = -1",
            (rid,),
        ).fetchone()
        if row is None:
            connection.rollback()
            return False
        uid = int(row["user_id"])
        connection.execute(
            "UPDATE password_reset_codes SET consumed_at = ? "
            "WHERE user_id = ? AND consumed_at IS NULL",
            (ts, uid),
        )
        cur = connection.execute(
            "UPDATE password_reset_codes SET consumed_at = NULL "
            "WHERE reset_id = ? AND consumed_at = -1",
            (rid,),
        )
        connection.commit()
        return cur.rowcount > 0
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def abort_password_reset(reset_id: str, *, folder: Optional[str] = None) -> None:
    """Delete an undelivered staged reset code without affecting previously usable codes."""
    rid = (reset_id or "").strip()
    if not rid:
        return
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "DELETE FROM password_reset_codes WHERE reset_id = ? AND consumed_at = -1",
            (rid,),
        )
        connection.commit()
    finally:
        connection.close()


def request_password_reset(
    email: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Create and immediately activate a single-use password reset OTP for an active, verified account."""
    staged = stage_password_reset(email, folder=folder, now=now)
    if staged is None:
        return None
    activate_password_reset(staged["reset_id"], folder=folder, now=staged["ts"])
    return {
        "reset_id": staged["reset_id"],
        "email": staged["email"],
        "code": staged["code"],
        "expires_in": OTP_TTL_SECONDS,
    }


def confirm_password_reset(
    email: str,
    code: str,
    new_password: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> None:
    """Verify a password reset OTP, update password with scrypt, and revoke all sessions."""
    norm_email = normalize_email(email)
    otp = (code or "").strip()
    validate_new_password(new_password)
    secret = _require_otp_secret()
    if not _OTP_RE.match(otp):
        raise ValueError("Reset code is invalid or has expired.")
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)

    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """SELECT * FROM password_reset_codes
               WHERE email = ? AND consumed_at IS NULL
               ORDER BY rowid DESC LIMIT 1""",
            (norm_email,),
        ).fetchone()
        if (
            row is None
            or int(row["expires_at"]) <= ts
            or int(row["attempts"]) >= int(row["max_attempts"])
        ):
            connection.rollback()
            raise ValueError("Reset code is invalid or has expired.")

        expected_hash = str(row["code_hash"])
        actual_hash = _hash_otp(
            otp,
            purpose="password_reset",
            email=norm_email,
            tx_id=str(row["reset_id"]),
            code_salt=str(row["code_salt"]),
            secret=secret,
        )
        if not hmac.compare_digest(actual_hash, expected_hash):
            connection.execute(
                "UPDATE password_reset_codes SET attempts = attempts + 1 WHERE reset_id = ?",
                (str(row["reset_id"]),),
            )
            connection.commit()
            raise ValueError("Reset code is invalid or has expired.")

        uid = int(row["user_id"])
        user_row = connection.execute(
            "SELECT id FROM users WHERE id = ? AND email = ? AND email_verified = 1 AND active = 1",
            (uid, norm_email),
        ).fetchone()
        if user_row is None:
            connection.rollback()
            raise ValueError("Reset code is invalid or has expired.")

        salt = secrets.token_hex(16)
        pw_hash = _hash_password_modern(new_password, salt)
        connection.execute(
            "UPDATE users SET password_hash = ?, salt = ?, updated_at = ? WHERE id = ?",
            (pw_hash, salt, now_str, uid),
        )
        connection.execute(
            "UPDATE password_reset_codes SET consumed_at = ? WHERE user_id = ? AND consumed_at IS NULL",
            (ts, uid),
        )
        connection.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        connection.commit()
    except ValueError:
        raise
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()


def set_research_opt_in(
    user_id: int,
    opt_in: bool,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Update voluntary product-improvement / research learning-statistics consent."""
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(
            """UPDATE users
               SET research_opt_in = ?, research_opt_in_updated_at = ?, updated_at = ?
               WHERE id = ? AND active = 1""",
            (1 if opt_in else 0, now_str, now_str, int(user_id)),
        )
        if cursor.rowcount == 0:
            connection.rollback()
            raise ValueError("Account is not available.")
        connection.commit()
        return {
            "research_opt_in": bool(opt_in),
            "research_opt_in_updated_at": now_str,
        }
    finally:
        connection.close()


def create_data_request(
    user_id: int,
    request_type: str,
    *,
    folder: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Record an authenticated GDPR access or deletion request for manual fulfillment."""
    req_type = (request_type or "").strip().lower()
    if req_type not in ("access", "deletion"):
        raise ValueError("Invalid data request type.")
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)
    connection = connect(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(
            "INSERT INTO data_requests (user_id, request_type, status, created_at) "
            "VALUES (?, ?, 'received', ?)",
            (int(user_id), req_type, now_str),
        )
        req_id = int(cursor.lastrowid)
        connection.commit()
        return {
            "request_id": req_id,
            "request_type": req_type,
            "status": "received",
            "created_at": now_str,
        }
    finally:
        connection.close()


# Tables holding user_id-scoped rows in each companion database. The first table is always
# created with the database, so its absence means the path points at the wrong file.
_COMPANION_TABLES: Dict[str, Tuple[str, ...]] = {
    "study_sync": (
        "vocabulary_entities",
        "vocabulary_changes",
        "learning_attempts",
        "user_progress",
        "progress_changes",
    ),
    "ai_quota": ("ai_window_hits", "ai_daily_user_usage"),
    "lemmatize_quota": ("window_hits", "daily_user_usage"),
    "auth_limits": ("auth_hits",),
}
_SYNC_PREFS_PREFIX = "user_preferences_v1:"
# Longest rate-limit window account_server.py uses (data_req_uid). Older hits limit nothing.
AUTH_HIT_MAX_WINDOW_SECONDS = 24 * 60 * 60


def _default_companion_paths(folder: Optional[str]) -> Dict[str, str]:
    """Where the server keeps each companion database (same env overrides as their modules)."""
    root = os.path.dirname(db_path(folder))

    def _dir(*env_names: str) -> str:
        if folder is None:
            for env_name in env_names:
                value = (os.getenv(env_name) or "").strip()
                if value:
                    return value
        return root

    return {
        "study_sync": os.path.join(_dir("STUDY_SYNC_DIR"), "study_sync.db"),
        "ai_quota": os.path.join(_dir("AI_QUOTA_DIR", "LEMMATIZE_QUOTA_DIR"), "ai_quota.db"),
        "lemmatize_quota": os.path.join(_dir("LEMMATIZE_QUOTA_DIR"), "lemmatize_quota.db"),
        "auth_limits": os.path.join(_dir("AUTH_LIMITS_DIR", "AI_QUOTA_DIR"), "auth_limits.db"),
    }


def _open_companion(path: str) -> sqlite3.Connection:
    """Open an existing companion database read-write without ever creating one."""
    connection = sqlite3.connect(
        Path(os.path.abspath(path)).as_uri() + "?mode=rw", timeout=5.0, uri=True
    )
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA secure_delete=ON")
    return connection


def _table_names(connection: sqlite3.Connection) -> set:
    return {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _companion_row_filters(
    name: str, tables: set, user_id: int, buckets: Tuple[str, ...]
) -> list[Tuple[str, tuple]]:
    """Every ``FROM ... WHERE ...`` that selects this user's rows in one companion database."""
    if name == "auth_limits":
        return [("auth_hits WHERE bucket = ?", (bucket,)) for bucket in buckets]
    filters = [
        (f"{table} WHERE user_id = ?", (user_id,))
        for table in _COMPANION_TABLES[name]
        if table in tables
    ]
    if name == "study_sync" and "sync_meta" in tables:
        filters.append(("sync_meta WHERE key = ?", (f"{_SYNC_PREFS_PREFIX}{user_id}",)))
    return filters


def _check_companion(name: str, path: str) -> None:
    """Fail before anything is deleted when a companion database is missing, wrong or corrupt."""
    if not os.path.isfile(path):
        raise ErasureIncompleteError(f"{name} database not found: {path}")
    try:
        connection = _open_companion(path)
        try:
            _require_secure_delete(connection)
            if _COMPANION_TABLES[name][0] not in _table_names(connection):
                raise ErasureIncompleteError(f"{path} is not a {name} database.")
            result = connection.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            connection.close()
    except sqlite3.Error as error:
        raise ErasureIncompleteError(f"{name} database check failed: {error}") from error
    if result != "ok":
        raise ErasureIncompleteError(f"{name} database is corrupt: {result}")


def _companion_max_user_id(name: str, path: str) -> int:
    """Highest user_id with surviving rows. auth_limits stores only hashes, so it has none."""
    if name == "auth_limits":
        return 0
    connection = _open_companion(path)
    try:
        return _max_user_id(name, connection)
    finally:
        connection.close()


def _max_user_id(name: str, connection: sqlite3.Connection) -> int:
    if name == "auth_limits":
        return 0
    highest = 0
    tables = _table_names(connection)
    for table in _COMPANION_TABLES[name]:
        if table in tables:
            row = connection.execute(f"SELECT COALESCE(MAX(user_id), 0) FROM {table}").fetchone()
            highest = max(highest, int(row[0]))
    if name == "study_sync" and "sync_meta" in tables:
        for (key,) in connection.execute(
            "SELECT key FROM sync_meta WHERE key LIKE ?", (_SYNC_PREFS_PREFIX + "%",)
        ):
            suffix = str(key)[len(_SYNC_PREFS_PREFIX):]
            highest = max(highest, int(suffix) if suffix.isdigit() else 0)
    return highest


def _auth_bucket(namespace: str, value: str) -> str:
    digest = hashlib.sha256(f"{namespace}|{value}".encode("utf-8")).hexdigest()
    return f"{namespace}:{digest[:32]}"


def _auth_buckets_for(user_id: int, identifiers: list[str]) -> set:
    buckets = {_auth_bucket(ns, str(user_id)) for ns in ("change_pw_uid", "data_req_uid")}
    for identifier in identifiers:
        for ns in (
            "login_id",
            "login_fail_id",
            "register_email",
            "verify_email",
            "resend_email",
            "reset_req_email",
            "reset_confirm_email",
        ):
            buckets.add(_auth_bucket(ns, identifier))
    return buckets


def _purge_companion(name: str, path: str, user_id: int, buckets: Tuple[str, ...]) -> int:
    """Delete this user's rows from one companion database in a single transaction."""
    connection = _open_companion(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        deleted = 0
        for clause, params in _companion_row_filters(name, _table_names(connection), user_id, buckets):
            deleted += int(connection.execute(f"DELETE FROM {clause}", params).rowcount or 0)
        connection.commit()
        return deleted
    finally:
        connection.close()  # Rolls back when the transaction did not commit.


def _count_companion_rows(name: str, path: str, user_id: int, buckets: Tuple[str, ...]) -> int:
    connection = _open_companion(path)
    try:
        return sum(
            int(connection.execute(f"SELECT COUNT(*) FROM {clause}", params).fetchone()[0])
            for clause, params in _companion_row_filters(
                name, _table_names(connection), user_id, buckets
            )
        )
    finally:
        connection.close()


def _settle_auth_limits(
    path: str, user_id: int, *, identifiers_known: bool, erased_ts: int, now_ts: float
) -> Optional[float]:
    """Prove auth_limits.db holds nothing of an erased user. Return None, or when to try again.

    Its rows carry only hashes of the username/email, which are not kept after an erasure. So each
    finished cleanup leaves a receipt (user_id only) in the database it cleaned. A restored older
    file lacks the receipt. Its rows from before the erasure might then be the erased user's; they
    are not guessed at or bulk-deleted. Hits past the longest rate-limit window are removed because
    they no longer limit anything, and the cleanup waits until every such row has expired.
    """
    receipt = f"erased_user:{user_id}"
    connection = _open_companion(path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        proven = identifiers_known or connection.execute(
            "SELECT 1 FROM meta WHERE key = ?", (receipt,)
        ).fetchone()
        latest = None
        if not proven:
            connection.execute(
                "DELETE FROM auth_hits WHERE ts <= ?", (now_ts - AUTH_HIT_MAX_WINDOW_SECONDS,)
            )
            # erased_ts has whole-second resolution, so include the rest of that second.
            latest = connection.execute(
                "SELECT MAX(ts) FROM auth_hits WHERE ts < ?", (erased_ts + 1,)
            ).fetchone()[0]
        if latest is None:
            connection.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
                (receipt, _utc_now_str(erased_ts)),
            )
        connection.commit()
        return None if latest is None else float(latest) + AUTH_HIT_MAX_WINDOW_SECONDS
    finally:
        connection.close()


def _resolve_companions(
    folder: Optional[str], paths: Dict[str, Optional[str]], absent_databases: Tuple[str, ...]
) -> Tuple[Dict[str, str], list[str]]:
    """Return ``(supplied paths, names neither supplied nor confirmed absent)``."""
    supplied = {name: str(path) for name, path in paths.items() if path}
    for name in absent_databases:
        if name not in _COMPANION_TABLES or name in supplied:
            raise ValueError(f"Invalid absent database: {name}")
        default_path = _default_companion_paths(folder)[name]
        if os.path.lexists(default_path):
            raise ErasureIncompleteError(f"{name} database exists: {default_path}")
    unaccounted = [
        name for name in _COMPANION_TABLES if name not in supplied and name not in absent_databases
    ]
    return supplied, unaccounted


def erase_account_records(
    user_id: int,
    *,
    folder: Optional[str] = None,
    sync_db_path: Optional[str] = None,
    ai_quota_db_path: Optional[str] = None,
    lemmatize_quota_db_path: Optional[str] = None,
    auth_limits_db_path: Optional[str] = None,
    absent_databases: Tuple[str, ...] = (),
    expected_identifier: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Offline maintenance: erase all records for ``user_id``. Safe to run again after a failure.

    Stop ``language-guard.service`` first. The databases are separate files, so this is NOT
    atomic across them. Instead it is ordered so that every interruption can be retried:

    1. Check every supplied database and the identity ledger. A missing, wrong or corrupt
       database, or a ledger that is missing, corrupt, foreign or stale, stops here, before
       anything is deleted.
    2. In one accounts.db transaction, delete the account and its sessions, codes and requests,
       and journal the hashed auth_limits bucket keys a retry will need.
    3. Purge each companion database, then re-read all of them to confirm no row is left.
    4. Record completion in the identity ledger and drop the journal row.

    A failure raises and leaves the journal row. ``complete`` is True only when all four companion
    databases were supplied (or named in ``absent_databases`` and really absent) and proven clean;
    otherwise ``pending`` lists what is missing, and ``auth_limits_retry_after`` (UTC) says when a
    restored auth_limits.db can be proven clean. The ID is never reused. ``expected_identifier`` (username or email) guards against a mistyped ``user_id``.
    """
    uid = int(user_id)
    if uid < 1:
        raise ValueError("Invalid user_id.")
    now_ts = time.time() if now is None else float(now)
    now_str = _utc_now_str(now_ts)
    companions, pending = _resolve_companions(
        folder,
        {
            "study_sync": sync_db_path,
            "ai_quota": ai_quota_db_path,
            "lemmatize_quota": lemmatize_quota_db_path,
            "auth_limits": auth_limits_db_path,
        },
        tuple(absent_databases),
    )
    for name, path in companions.items():
        _check_companion(name, path)

    counts: Dict[str, int] = {}
    connection = _open_accounts_db(folder)
    try:
        _require_secure_delete(connection)
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT id, username, email FROM users WHERE id = ?", (uid,)
        ).fetchone()
        identifiers: list[str] = []
        if row is not None:
            for val in (row["username"], row["email"]):
                clean = str(val or "").strip().lower()
                if clean and clean not in identifiers:
                    identifiers.append(clean)
        journal = connection.execute(
            "SELECT started_at, auth_buckets FROM erasure_journal WHERE user_id = ?", (uid,)
        ).fetchone()
        journaled = set(json.loads(journal["auth_buckets"])) if journal is not None else set()
        already_erased = connection.execute(
            "SELECT erased_at FROM erased_user_ids WHERE user_id = ?", (uid,)
        ).fetchone()
        if expected_identifier is not None:
            expected = expected_identifier.strip().lower()
            if row is not None or journal is not None:
                matches = expected in identifiers or _auth_bucket("login_id", expected) in journaled
            else:
                matches = already_erased is not None
            if not matches:
                raise ValueError(f"user_id {uid} does not belong to the expected account.")
        # Before any deletion: an erasure the ledger cannot record could never be completed.
        ledger = _trusted_identity_ledger(connection, folder)
        _require_companion_agreement(ledger, folder, companions)
        if uid > ledger["high_water_mark"]:
            raise ValueError(f"user_id {uid} was never allocated.")

        identifiers_known = bool(identifiers) or any(
            bucket.startswith("login_id:") for bucket in journaled
        )
        buckets = tuple(sorted(journaled | _auth_buckets_for(uid, identifiers)))
        connection.execute(
            "INSERT INTO erasure_journal(user_id, started_at, auth_buckets) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET auth_buckets = excluded.auth_buckets",
            (uid, now_str, json.dumps(buckets)),
        )
        _set_meta(
            connection, "last_allocated_user_id", str(max(uid, _db_high_water_mark(connection)))
        )
        connection.execute(
            "INSERT OR IGNORE INTO erased_user_ids(user_id, erased_at) VALUES (?, ?)",
            (uid, now_str),
        )

        counts["sessions"] = int(
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (uid,)).rowcount or 0
        )
        reset_del = int(
            connection.execute("DELETE FROM password_reset_codes WHERE user_id = ?", (uid,)).rowcount or 0
        )
        pending_del = 0
        for ident in identifiers:
            reset_del += int(
                connection.execute("DELETE FROM password_reset_codes WHERE email = ?", (ident,)).rowcount or 0
            )
            pending_del += int(
                connection.execute("DELETE FROM pending_registrations WHERE email = ?", (ident,)).rowcount or 0
            )
        counts["password_reset_codes"] = reset_del
        counts["pending_registrations"] = pending_del
        counts["data_requests"] = int(
            connection.execute("DELETE FROM data_requests WHERE user_id = ?", (uid,)).rowcount or 0
        )
        counts["users"] = int(
            connection.execute("DELETE FROM users WHERE id = ?", (uid,)).rowcount or 0
        )
        entry = ledger["erased"].setdefault(str(uid), {"started_at": now_str})
        entry["completed_at"] = None
        _write_identity_ledger(folder, ledger)
        connection.commit()

        for name in _COMPANION_TABLES:
            counts[f"{name}_rows"] = 0
        for name, path in companions.items():
            try:
                counts[f"{name}_rows"] = _purge_companion(name, path, uid, buckets)
            except sqlite3.Error as error:
                raise ErasureIncompleteError(
                    f"Erasure of user_id {uid} is incomplete: {name} cleanup failed ({error}). "
                    "Repair it and run the erasure again."
                ) from error

        connection.execute("BEGIN IMMEDIATE")
        leftovers = [
            table
            for table, column in (
                ("users", "id"),
                ("sessions", "user_id"),
                ("password_reset_codes", "user_id"),
                ("data_requests", "user_id"),
            )
            if connection.execute(f"SELECT 1 FROM {table} WHERE {column} = ?", (uid,)).fetchone()
        ]
        for name, path in companions.items():
            try:
                if _count_companion_rows(name, path, uid, buckets):
                    leftovers.append(name)
            except sqlite3.Error as error:
                raise ErasureIncompleteError(
                    f"Erasure of user_id {uid} is incomplete: {name} could not be verified ({error})."
                ) from error
        if leftovers:
            raise ErasureIncompleteError(
                f"Erasure of user_id {uid} is incomplete: rows remain in {', '.join(leftovers)}. "
                "Make sure the service is stopped and run the erasure again."
            )
        retry_after = None
        if "auth_limits" in companions:
            try:
                retry_after = _settle_auth_limits(
                    companions["auth_limits"],
                    uid,
                    identifiers_known=identifiers_known,
                    erased_ts=_utc_timestamp(entry["started_at"]),
                    now_ts=now_ts,
                )
            except sqlite3.Error as error:
                raise ErasureIncompleteError(
                    f"Erasure of user_id {uid} is incomplete: auth_limits could not be verified ({error})."
                ) from error
            if retry_after is not None:
                pending.append("auth_limits")
        if not pending:
            ledger = _trusted_identity_ledger(connection, folder)
            ledger["erased"][str(uid)]["completed_at"] = now_str
            _write_identity_ledger(folder, ledger)
            connection.execute("DELETE FROM erasure_journal WHERE user_id = ?", (uid,))
        connection.commit()
    finally:
        connection.close()  # Rolls back when the open transaction did not commit.

    return {
        "user_id": uid,
        "erased_at": str(already_erased["erased_at"]) if already_erased is not None else now_str,
        **counts,
        "complete": not pending,
        "pending": pending,
        "auth_limits_retry_after": None if retry_after is None else _utc_now_str(retry_after + 1),
    }


def reconcile_after_restore(
    *,
    folder: Optional[str] = None,
    sync_db_path: Optional[str] = None,
    ai_quota_db_path: Optional[str] = None,
    lemmatize_quota_db_path: Optional[str] = None,
    auth_limits_db_path: Optional[str] = None,
    absent_databases: Tuple[str, ...] = (),
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Offline maintenance: make a restored snapshot safe before the service starts again.

    Raises the restored high-water mark to the ledger's and erases every recorded erased ID again.
    Fails closed when the ledger is missing, unreadable, foreign, or older than anything the
    restored or surviving databases show. A stale ledger that nothing contradicts cannot be
    detected, so never restore an old ledger copy together with an old accounts.db.

    Returns only when every recorded erasure is complete; otherwise raises ErasureIncompleteError.
    """
    paths = {
        "study_sync": sync_db_path,
        "ai_quota": ai_quota_db_path,
        "lemmatize_quota": lemmatize_quota_db_path,
        "auth_limits": auth_limits_db_path,
    }
    companions, unaccounted = _resolve_companions(folder, paths, tuple(absent_databases))
    if unaccounted:
        raise ValueError(f"Supply or confirm absent: {', '.join(unaccounted)}")
    for name, path in companions.items():
        _check_companion(name, path)

    connection = _open_accounts_db(folder)
    try:
        connection.execute("BEGIN IMMEDIATE")
        ledger = _trusted_identity_ledger(connection, folder)
        high_water_mark = int(ledger["high_water_mark"])
        _require_companion_agreement(ledger, folder, companions)
        _set_meta(connection, "last_allocated_user_id", str(high_water_mark))
        connection.commit()
    finally:
        connection.close()

    erased = sorted(int(key) for key in ledger["erased"])
    incomplete = []
    for uid in erased:
        result = erase_account_records(
            uid,
            folder=folder,
            sync_db_path=sync_db_path,
            ai_quota_db_path=ai_quota_db_path,
            lemmatize_quota_db_path=lemmatize_quota_db_path,
            auth_limits_db_path=auth_limits_db_path,
            absent_databases=absent_databases,
            now=now,
        )
        if result["complete"] is not True:
            detail = f"user_id {uid}: {', '.join(result['pending'])}"
            if result["auth_limits_retry_after"]:
                detail += f" (run again after {result['auth_limits_retry_after']} UTC)"
            incomplete.append(detail)
    if incomplete:
        raise ErasureIncompleteError(
            "Recovery is incomplete; keep the service stopped. " + "; ".join(incomplete)
        )
    connect(folder).close()
    return {"high_water_mark": high_water_mark, "erased_user_ids": erased, "complete": True}


def list_pending_erasures(folder: Optional[str] = None) -> list[int]:
    """Return user_ids whose erasure started but has not been confirmed complete."""
    connection = _open_accounts_db(folder)
    try:
        return [
            int(row["user_id"])
            for row in connection.execute("SELECT user_id FROM erasure_journal ORDER BY user_id")
        ]
    finally:
        connection.close()


def list_erased_user_ids(folder: Optional[str] = None) -> list[int]:
    """Return sorted erased user_ids (pseudonymous) recorded in accounts.db."""
    connection = connect(folder)
    try:
        rows = connection.execute(
            "SELECT user_id FROM erased_user_ids ORDER BY user_id ASC"
        ).fetchall()
        return [int(r["user_id"]) for r in rows]
    finally:
        connection.close()


# --- Clean-up of rows that no longer have any effect (GDPR-RET-01) ---
#
# Values from GDPR_OPERATIONS.md, Section 1.3, remedy A. They delete only rows that are already
# without effect, and never less than the window that a running check still uses.
RETAIN_EXPIRED_CODES_SECONDS = 24 * 60 * 60
RETAIN_UNSENT_CODES_SECONDS = 60 * 60
RETAIN_DAILY_COUNTS_DAYS = 14
PURGE_BATCH_ROWS = 500
PURGE_MAX_BATCHES = 40
_SQLITE_MAGIC = b"SQLite format 3\x00"
_PRIVATE_COPY_MAX_BYTES = 256 * 1024 * 1024


def _purge_rules(now_ts: float) -> Dict[str, list[Tuple[str, str, tuple]]]:
    """``(table, WHERE, parameters)`` for each database. Every other table is left alone."""
    ts = int(now_ts)
    # An unsent code has consumed_at = -1. The same rule already runs on the next request.
    codes = (
        "expires_at < ? OR (consumed_at = -1 AND expires_at < ?)",
        (ts - RETAIN_EXPIRED_CODES_SECONDS, ts + OTP_TTL_SECONDS - RETAIN_UNSENT_CODES_SECONDS),
    )
    hits = ("ts <= ?", (now_ts - AUTH_HIT_MAX_WINDOW_SECONDS,))
    oldest_day = time.strftime("%Y-%m-%d", time.gmtime(now_ts - RETAIN_DAILY_COUNTS_DAYS * 86400))
    days = ("utc_day < ?", (oldest_day,))
    return {
        "accounts": [
            ("pending_registrations", *codes),
            ("password_reset_codes", *codes),
            ("sessions", "expires_at <= ?", (ts,)),
        ],
        "auth_limits": [("auth_hits", *hits), ("email_daily_usage", *days)],
        "ai_quota": [
            ("ai_window_hits", *hits),
            ("ai_daily_user_usage", *days),
            ("ai_daily_route_usage", *days),
            ("ai_daily_combined_usage", *days),
        ],
        "lemmatize_quota": [
            ("window_hits", *hits),
            ("daily_user_usage", *days),
            ("daily_global_usage", *days),
        ],
    }


def _private_copy(path: str) -> Optional[bytearray]:
    """The content of a WAL-format database that nobody has open, or None to open it by path.

    Even a ``mode=ro`` connection creates ``-wal`` and ``-shm`` files beside such a database and
    leaves them there. The copy is used only when no ``-wal`` exists and the file did not change
    while it was read. For the clean-up command only: on POSIX, closing the file releases the
    SQLite locks that the same process holds on it, so a running server must not call this.
    """

    def state():
        info = os.stat(path)
        return info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    before = state()
    if before[1] > _PRIVATE_COPY_MAX_BYTES or not hasattr(sqlite3.Connection, "deserialize"):
        return None
    with open(path, "rb") as handle:
        if handle.read(20)[18:] != b"\x02\x02" or os.path.lexists(path + "-wal"):
            return None
        handle.seek(0)
        content = bytearray(handle.read())
    if os.path.lexists(path + "-wal") or state() != before:
        return None
    # An in-memory database cannot use a WAL, and there is none to miss.
    content[18:20] = b"\x01\x01"
    return content


def _open_read_only(path: str) -> sqlite3.Connection:
    """Open an existing database for reading. Never creates, migrates, repairs or writes one."""
    content = _private_copy(path)
    if content is None:
        connection = sqlite3.connect(
            Path(os.path.abspath(path)).as_uri() + "?mode=ro", timeout=5.0, uri=True
        )
    else:
        connection = sqlite3.connect(":memory:")
    try:
        if content is not None:
            connection.deserialize(content)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")  # One consistent view for every check.
    except Exception:
        connection.close()
        raise
    return connection


def _reference_database(name: str, version: Optional[str]) -> sqlite3.Connection:
    """An empty in-memory database made by the server's own initialization code.

    ``study_sync.db`` is migrated only when a sync request opens it, so an older version is still
    supported and is compared with the schema of that version.
    """
    if name in ("accounts", "study_sync"):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        if name == "accounts":
            _ensure_schema(connection)
            return connection
        import sync_store

        supported = [str(number) for number in range(1, sync_store.SCHEMA_VERSION + 1)]
        if version not in supported:
            connection.close()
            raise CleanupRefusedError(name, "unexpected-schema")
        sync_store._create_base_schema_objects(connection)
        if int(version) >= 2:
            sync_store._migrate_schema_to_v2(connection)
        if int(version) >= 3:
            sync_store._ensure_progress_schema(connection)
        connection.execute("INSERT INTO sync_meta VALUES ('schema_version', ?)", (version,))
        return connection
    import ai_quota
    import auth_limits
    import lemmatize_quota

    guard = {
        "ai_quota": ai_quota.PersistentAIQuotaGuard,
        "auth_limits": auth_limits.PersistentAuthAbuseGuard,
        "lemmatize_quota": lemmatize_quota.PersistentLemmatizeGuard,
    }[name]
    return guard(db_path=":memory:")._connect()


_SCHEMA_META = {"accounts": "schema_meta", "study_sync": "sync_meta"}  # Others use "meta".


def _schema_version(name: str, connection: sqlite3.Connection) -> Optional[str]:
    meta = _SCHEMA_META.get(name, "meta")
    if meta not in _table_names(connection):
        return None
    row = connection.execute(f"SELECT value FROM {meta} WHERE key = 'schema_version'").fetchone()
    return None if row is None else str(row[0])


def _schema_facts(connection: sqlite3.Connection) -> Tuple[Dict[str, set], set, set]:
    """``(columns of each ordinary table, indexes, objects that can act on other rows)``."""
    tables: Dict[str, set] = {}
    indexes = set()
    active = set()
    for kind, item, table, sql in connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master"
    ).fetchall():
        text = " ".join((sql or "").split())
        if kind == "trigger":
            active.add((kind, item, table, text))
        elif kind == "index" and sql:  # Indexes that SQLite makes itself have no text.
            indexes.add((item, table))
        elif kind == "table" and text.upper().startswith("CREATE VIRTUAL"):
            active.add(("virtual", item, table, text))
        elif kind == "table":
            tables[item] = {
                (row[0], row[1].upper(), row[2], row[3], row[4])
                for row in connection.execute(
                    'SELECT name, type, "notnull", pk, hidden FROM pragma_table_xinfo(?)', (item,)
                )
            }
            if connection.execute("SELECT 1 FROM pragma_foreign_key_list(?)", (item,)).fetchone():
                active.add(("foreign-key", item, table, ""))
    return tables, indexes, active


def _require_expected_schema(name: str, connection: sqlite3.Connection) -> None:
    """Refuse a schema that is not the server's own, or in which a delete could reach other rows.

    Everything that the server creates must be there. The tables that are cleaned, or read as
    evidence of allocated user_ids, must have exactly the server's columns. Other plain tables,
    columns and indexes may be extra, because they cannot change what a delete does. Triggers,
    foreign keys and virtual tables can, and the server makes no others than its own triggers.
    """
    version = _schema_version(name, connection)
    reference = _reference_database(name, version)
    try:
        expected_version = _schema_version(name, reference)
        expected_tables, expected_indexes, expected_active = _schema_facts(reference)
    finally:
        reference.close()
    tables, indexes, active = _schema_facts(connection)
    if active - expected_active:
        raise CleanupRefusedError(name, "unsafe-schema")
    exact = {table for table, _where, _params in _purge_rules(0).get(name, ())}
    if name == "study_sync":
        exact.update(_COMPANION_TABLES[name], ("sync_meta",))
    if (
        version != expected_version
        or expected_active - active
        # study_sync.db is only read, and an old one gets its indexes with the next migration.
        or (name != "study_sync" and expected_indexes - indexes)
        or any(columns - tables.get(table, set()) for table, columns in expected_tables.items())
        or any(tables.get(table) != expected_tables.get(table) for table in exact)
    ):
        raise CleanupRefusedError(name, "unexpected-schema")
    for table in exact & set(tables):
        # Raises for a table without the row numbers that the deletes select by.
        connection.execute(f"SELECT rowid FROM {table} LIMIT 0")


def _open_checked(name: str, path: str) -> sqlite3.Connection:
    """Open one existing database read-only, or refuse one that is not complete and expected."""
    if not os.path.isfile(path):
        raise CleanupRefusedError(name, "not-a-file")
    connection = None
    try:
        with open(path, "rb") as handle:
            magic = handle.read(len(_SQLITE_MAGIC))
        if magic != _SQLITE_MAGIC:
            raise CleanupRefusedError(name, "not-a-database" if magic else "empty")
        connection = _open_read_only(path)
        _require_expected_schema(name, connection)
        # Unlike quick_check it also compares each index with its table. A wrong index could
        # select the wrong rows or hide the highest user_id.
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise CleanupRefusedError(name, "damaged")
    except (OSError, sqlite3.Error) as error:
        if connection is not None:
            connection.close()
        raise CleanupRefusedError(name, "unreadable") from error
    except CleanupRefusedError:
        if connection is not None:
            connection.close()
        raise
    return connection


def _require_cleanup_state(folder: Optional[str], companions: Dict[str, str]) -> None:
    """Refuse, without writing anything, unless every existing database can be trusted.

    An ID reaches the ledger first, then accounts.db, then the companion databases. They are read
    in the opposite order, so an account created meanwhile does not look like a stale ledger.
    """
    highest = {}
    for name, path in companions.items():
        connection = _open_checked(name, path)
        try:
            highest[name] = _max_user_id(name, connection)
        except (sqlite3.Error, TypeError, ValueError) as error:
            raise CleanupRefusedError(name, "unreadable") from error
        finally:
            connection.close()
    connection = _open_checked("accounts", db_path(folder))
    try:
        if not (_get_meta(connection, "last_allocated_user_id") or "").isdigit():
            raise CleanupRefusedError("accounts", "no-identity-metadata")
        ledger = _trusted_identity_ledger(connection, folder)
        if _resurrected_user_ids(connection, folder):
            raise IdentityRecoveryError("accounts.db contains an erased user_id.")
    except sqlite3.Error as error:
        raise CleanupRefusedError("accounts", "unreadable") from error
    finally:
        connection.close()
    for name, user_id in highest.items():
        if user_id > ledger["high_water_mark"]:
            raise IdentityRecoveryError(f"Identity ledger is older than the {name} database.")


def purge_expired_records(
    folder: Optional[str] = None, *, apply: bool = False, now: Optional[float] = None
) -> Dict[str, Any]:
    """Delete rows that no longer have any effect. Without ``apply`` it only counts them.

    Safe while the service runs: each batch is a short transaction of its own, and a run is
    bounded. An interrupted or bounded run leaves valid databases; the next run continues.
    A database that fails is named in ``errors`` and does not stop the others.

    It never creates, migrates or repairs a database or the identity ledger, so it does not use
    ``connect()``. Every existing database is first checked read-only, and nothing is changed when
    one is empty, foreign, incomplete or damaged, or when the identity ledger is not trustworthy.
    Old quota rows can be the only proof that a restored ledger is stale, so they must not be
    cleaned up before recovery. Counting uses read-only connections only.
    """
    now_ts = time.time() if now is None else float(now)
    if not os.path.isfile(db_path(folder)):
        raise ConfigurationError("accounts.db was not found.")
    companions = {
        name: path
        for name, path in _default_companion_paths(folder).items()
        if os.path.lexists(path)
    }
    _require_cleanup_state(folder, companions)

    paths = {"accounts": db_path(folder), **companions}
    counts: Dict[str, int] = {}
    errors: Dict[str, str] = {}
    absent = []
    more = False
    for name, rules in _purge_rules(now_ts).items():
        if name not in paths:
            absent.append(name)
            continue
        try:
            database = _open_companion(paths[name]) if apply else _open_read_only(paths[name])
            try:
                cookie = None
                if apply:
                    _require_secure_delete(database)
                    # Read before the check: every batch then proves that the checked schema,
                    # and no later one, is what it deletes from.
                    cookie = _schema_cookie(database)
                    _require_expected_schema(name, database)
                for table, where, params in rules:
                    if apply:
                        counts[f"{name}.{table}"] = 0
                        for deleted in _purge_batches(database, table, where, params, cookie):
                            counts[f"{name}.{table}"] += deleted
                    left = database.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE {where}", params
                    ).fetchone()[0]
                    if apply:
                        more = more or bool(left)
                    else:
                        counts[f"{name}.{table}"] = int(left)
            finally:
                database.close()  # Rolls back a batch that did not commit.
        except (sqlite3.Error, OSError, ConfigurationError) as error:
            errors[name] = type(error).__name__
    return {
        "applied": apply,
        "rows": counts,
        "absent": absent,
        "errors": errors,
        "complete": apply and not errors and not more,
    }


def _schema_cookie(connection: sqlite3.Connection) -> int:
    """SQLite's own counter, which changes with every change of the schema."""
    return int(connection.execute("PRAGMA schema_version").fetchone()[0])


def _purge_batches(
    connection: sqlite3.Connection, table: str, where: str, params: tuple, cookie: Optional[int]
):
    for _ in range(PURGE_MAX_BATCHES):
        connection.execute("BEGIN IMMEDIATE")
        if _schema_cookie(connection) != cookie:
            raise ConfigurationError("The schema changed after it was checked.")
        deleted = connection.execute(
            f"DELETE FROM {table} WHERE rowid IN (SELECT rowid FROM {table} WHERE {where} LIMIT ?)",
            (*params, PURGE_BATCH_ROWS),
        ).rowcount
        connection.commit()
        yield deleted
        if deleted < PURGE_BATCH_ROWS:
            return
