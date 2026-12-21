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

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from typing import Any, Dict, Optional, Tuple

DB_FILE = "accounts.db"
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

            # Minimal non-PII erasure ledger (integer user_id + UTC timestamp only) so
            # deleted IDs are never reused and disaster backup restores cannot resurrect erased users.
            connection.execute(
                """CREATE TABLE IF NOT EXISTS erased_user_ids (
                    user_id INTEGER PRIMARY KEY,
                    erased_at TEXT NOT NULL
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


def connect(folder: Optional[str] = None) -> sqlite3.Connection:
    path = db_path(folder)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5.0)
    connection.row_factory = sqlite3.Row
    _ensure_schema(connection)
    return connection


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


def _allocate_next_user_id(connection: sqlite3.Connection) -> int:
    """Allocate a strictly monotonic, non-reusable user_id inside an active BEGIN IMMEDIATE.

    Prevents SQLite INTEGER PRIMARY KEY from ever reusing a deleted highest user_id
    and exposing residual data in companion databases (study_sync.db, ai_quota.db, etc.).
    """
    hwm_row = connection.execute(
        "SELECT value FROM schema_meta WHERE key = 'last_allocated_user_id'"
    ).fetchone()
    stored = (
        int(hwm_row["value"])
        if hwm_row is not None and str(hwm_row["value"]).isdigit()
        else 0
    )
    highest = max(
        stored,
        int(connection.execute("SELECT COALESCE(MAX(id), 0) FROM users").fetchone()[0] or 0),
        int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM sessions").fetchone()[0] or 0),
        int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM data_requests").fetchone()[0] or 0),
        int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM password_reset_codes").fetchone()[0] or 0),
        int(connection.execute("SELECT COALESCE(MAX(user_id), 0) FROM erased_user_ids").fetchone()[0] or 0),
    )
    next_id = highest + 1
    connection.execute(
        "INSERT INTO schema_meta(key, value) VALUES ('last_allocated_user_id', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (str(next_id),),
    )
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
        next_uid = _allocate_next_user_id(connection)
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
        user_id = _allocate_next_user_id(connection)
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


def _purge_user_from_companion_dbs(
    user_id: int,
    *,
    identifiers: Tuple[str, ...] = (),
    sync_db_path: Optional[str] = None,
    ai_quota_db_path: Optional[str] = None,
    lemmatize_quota_db_path: Optional[str] = None,
    auth_limits_db_path: Optional[str] = None,
) -> Dict[str, int]:
    """Delete all user_id-scoped rows from companion SQLite databases when present."""
    uid = int(user_id)
    deleted: Dict[str, int] = {
        "study_sync_rows": 0,
        "ai_quota_rows": 0,
        "lemmatize_quota_rows": 0,
        "auth_limits_rows": 0,
    }

    def _delete_where_table_exists(conn: sqlite3.Connection, table: str, sql: str, params: tuple) -> int:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if not exists:
            return 0
        return int(conn.execute(sql, params).rowcount or 0)

    if sync_db_path and os.path.isfile(sync_db_path):
        sconn = sqlite3.connect(sync_db_path, timeout=5.0)
        try:
            sconn.execute("PRAGMA busy_timeout=5000")
            sconn.execute("BEGIN IMMEDIATE")
            total = 0
            for tbl in (
                "vocabulary_entities",
                "vocabulary_changes",
                "learning_attempts",
                "user_progress",
                "progress_changes",
            ):
                total += _delete_where_table_exists(
                    sconn, tbl, f"DELETE FROM {tbl} WHERE user_id = ?", (uid,)
                )
            total += _delete_where_table_exists(
                sconn,
                "sync_meta",
                "DELETE FROM sync_meta WHERE key = ?",
                (f"user_preferences_v1:{uid}",),
            )
            sconn.commit()
            deleted["study_sync_rows"] = total
        except Exception:
            try:
                sconn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            sconn.close()

    if ai_quota_db_path and os.path.isfile(ai_quota_db_path):
        aconn = sqlite3.connect(ai_quota_db_path, timeout=5.0)
        try:
            aconn.execute("PRAGMA busy_timeout=5000")
            aconn.execute("BEGIN IMMEDIATE")
            total = 0
            for tbl in ("ai_window_hits", "ai_daily_user_usage"):
                total += _delete_where_table_exists(
                    aconn, tbl, f"DELETE FROM {tbl} WHERE user_id = ?", (uid,)
                )
            aconn.commit()
            deleted["ai_quota_rows"] = total
        except Exception:
            try:
                aconn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            aconn.close()

    if lemmatize_quota_db_path and os.path.isfile(lemmatize_quota_db_path):
        lconn = sqlite3.connect(lemmatize_quota_db_path, timeout=5.0)
        try:
            lconn.execute("PRAGMA busy_timeout=5000")
            lconn.execute("BEGIN IMMEDIATE")
            total = 0
            for tbl in ("window_hits", "daily_user_usage"):
                total += _delete_where_table_exists(
                    lconn, tbl, f"DELETE FROM {tbl} WHERE user_id = ?", (uid,)
                )
            lconn.commit()
            deleted["lemmatize_quota_rows"] = total
        except Exception:
            try:
                lconn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            lconn.close()

    if auth_limits_db_path and os.path.isfile(auth_limits_db_path):
        buckets = []
        uid_str = str(uid)
        for ns in ("change_pw_uid", "data_req_uid"):
            digest = hashlib.sha256(f"{ns}|{uid_str}".encode("utf-8")).hexdigest()
            buckets.append(f"{ns}:{digest[:32]}")
        for raw_ident in identifiers:
            norm = (raw_ident or "").strip().lower()
            if not norm:
                continue
            for ns in (
                "login_id",
                "login_fail_id",
                "register_email",
                "verify_email",
                "resend_email",
                "reset_req_email",
                "reset_confirm_email",
            ):
                digest = hashlib.sha256(f"{ns}|{norm}".encode("utf-8")).hexdigest()
                buckets.append(f"{ns}:{digest[:32]}")
        if buckets:
            uconn = sqlite3.connect(auth_limits_db_path, timeout=5.0)
            try:
                uconn.execute("PRAGMA busy_timeout=5000")
                uconn.execute("BEGIN IMMEDIATE")
                total = 0
                for bkey in set(buckets):
                    total += _delete_where_table_exists(
                        uconn, "auth_hits", "DELETE FROM auth_hits WHERE bucket = ?", (bkey,)
                    )
                uconn.commit()
                deleted["auth_limits_rows"] = total
            except Exception:
                try:
                    uconn.rollback()
                except sqlite3.Error:
                    pass
                raise
            finally:
                uconn.close()

    return deleted


def erase_account_records(
    user_id: int,
    *,
    folder: Optional[str] = None,
    sync_db_path: Optional[str] = None,
    ai_quota_db_path: Optional[str] = None,
    lemmatize_quota_db_path: Optional[str] = None,
    auth_limits_db_path: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Erase all records for ``user_id`` across accounts.db and companion DBs without allowing ID reuse.

    - Advances and preserves ``schema_meta['last_allocated_user_id'] >= user_id`` so no
      future registration can ever be assigned this deleted ID.
    - Records ``user_id`` in the non-PII ``erased_user_ids`` ledger so any disaster backup
      recovery can re-purge erased accounts and never resurrect deleted learner data.
    - Deletes ``users``, ``sessions``, ``password_reset_codes``, ``pending_registrations``,
      ``data_requests``, and (when provided) companion ``study_sync.db``, ``ai_quota.db``,
      ``lemmatize_quota.db``, and hashed ``auth_limits.db`` buckets.
    """
    uid = int(user_id)
    if uid < 1:
        raise ValueError("Invalid user_id.")
    ts = int(time.time() if now is None else now)
    now_str = _utc_now_str(ts)

    connection = connect(folder)
    identifiers: list[str] = []
    counts: Dict[str, int] = {}
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT id, username, email FROM users WHERE id = ?", (uid,)
        ).fetchone()
        if row is not None:
            for val in (row["username"], row["email"]):
                clean = str(val or "").strip().lower()
                if clean and clean not in identifiers:
                    identifiers.append(clean)

        # Ensure monotonic high-water mark never regresses and record non-PII erasure ledger.
        hwm_row = connection.execute(
            "SELECT value FROM schema_meta WHERE key = 'last_allocated_user_id'"
        ).fetchone()
        stored = (
            int(hwm_row["value"])
            if hwm_row is not None and str(hwm_row["value"]).isdigit()
            else 0
        )
        if uid > stored:
            connection.execute(
                "INSERT INTO schema_meta(key, value) VALUES ('last_allocated_user_id', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(uid),),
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
        connection.commit()
    except Exception:
        try:
            connection.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        connection.close()

    companion = _purge_user_from_companion_dbs(
        uid,
        identifiers=tuple(identifiers),
        sync_db_path=sync_db_path,
        ai_quota_db_path=ai_quota_db_path,
        lemmatize_quota_db_path=lemmatize_quota_db_path,
        auth_limits_db_path=auth_limits_db_path,
    )
    return {
        "user_id": uid,
        "erased_at": now_str,
        **counts,
        **companion,
    }


def list_erased_user_ids(folder: Optional[str] = None) -> list[int]:
    """Return sorted non-PII erased user_ids recorded in accounts.db."""
    connection = connect(folder)
    try:
        rows = connection.execute(
            "SELECT user_id FROM erased_user_ids ORDER BY user_id ASC"
        ).fetchall()
        return [int(r["user_id"]) for r in rows]
    finally:
        connection.close()
