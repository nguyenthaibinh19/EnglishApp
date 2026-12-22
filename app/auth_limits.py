"""Persistent SQLite rate-limiting and transactional email capacity guard for auth routes.

Design principles:
- Separate SQLite file (``auth_limits.db``) — never touches ``accounts.db``,
  ``study_sync.db``, or ``ai_quota.db``.
- Lazy initialization: importing this module never creates a database file.
- Stores only SHA-256 digests of normalized rate-limit keys (IP / email / identifier),
  never plaintext emails or raw IP addresses.
- Protects registration, OTP verification, OTP resend, login, and password-reset routes.
- Enforces separate daily transactional email caps for registration vs password recovery
  so registration spam can never starve legitimate password resets.
- Fails closed (HTTP 503) if the persistent store cannot be accessed.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

SCHEMA_VERSION = 1
_DEFAULT_DB_FILENAME = "auth_limits.db"

# Default separate daily email budgets (within Resend Free tier 100/day with headroom).
DEFAULT_EMAIL_DAILY_LIMIT_REGISTER = 60
DEFAULT_EMAIL_DAILY_LIMIT_RECOVERY = 30


def default_db_path(folder: Optional[str] = None) -> str:
    base = (
        str(folder).strip()
        if folder
        else (os.getenv("AUTH_LIMITS_DIR") or "").strip()
        or (os.getenv("AI_QUOTA_DIR") or "").strip()
        or os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(base, _DEFAULT_DB_FILENAME)


def _env_pos_int(name: str, default: int) -> int:
    try:
        raw = (os.getenv(name) or "").strip()
        if not raw:
            return default
        val = int(raw)
        return val if val > 0 else default
    except ValueError:
        return default


def _utc_day(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _prune_cutoff_day(ts: float, keep_days: int = 14) -> str:
    dt = datetime.fromtimestamp(ts, tz=timezone.utc) - timedelta(days=keep_days)
    return dt.strftime("%Y-%m-%d")


def _bucket_key(namespace: str, raw_value: str) -> str:
    normalized = (raw_value or "").strip().lower()
    digest = hashlib.sha256(f"{namespace}|{normalized}".encode("utf-8")).hexdigest()
    return f"{namespace}:{digest[:32]}"


class PersistentAuthAbuseGuard:
    """Persistent sliding-window auth rate limiter + segregated daily email capacity guard."""

    def __init__(
        self,
        *,
        db_path: Optional[str] = None,
        email_daily_limit_register: int = DEFAULT_EMAIL_DAILY_LIMIT_REGISTER,
        email_daily_limit_recovery: int = DEFAULT_EMAIL_DAILY_LIMIT_RECOVERY,
    ) -> None:
        self._explicit_db_path = db_path
        self.email_daily_limit_register = max(1, int(email_daily_limit_register))
        self.email_daily_limit_recovery = max(1, int(email_daily_limit_recovery))
        self._schema_ready_path: Optional[str] = None

    @property
    def db_path(self) -> str:
        return self._explicit_db_path or default_db_path()

    def _connect(self) -> sqlite3.Connection:
        path = self.db_path
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        existed = os.path.exists(path)
        conn = sqlite3.connect(path, timeout=5.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA secure_delete=ON")
        if self._schema_ready_path != path:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS auth_hits ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "bucket TEXT NOT NULL, "
                "ts REAL NOT NULL)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_auth_hits_bucket_ts "
                "ON auth_hits(bucket, ts)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS email_daily_usage ("
                "purpose TEXT NOT NULL, "
                "utc_day TEXT NOT NULL, "
                "count INTEGER NOT NULL, "
                "PRIMARY KEY (purpose, utc_day))"
            )
            conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            self._schema_ready_path = path
        if not existed and os.name == "posix":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        return conn

    def is_limited(
        self,
        *,
        namespace: str,
        subject: str,
        max_hits: int,
        window_seconds: float,
        now: Optional[float] = None,
    ) -> tuple[bool, int, str]:
        """Check whether a bucket has already reached its sliding-window cap without recording a hit."""
        ts = time.time() if now is None else float(now)
        bucket = _bucket_key(namespace, subject)
        cutoff = ts - max(1.0, float(window_seconds))
        conn = None
        try:
            conn = self._connect()
            row = conn.execute(
                "SELECT COUNT(*) FROM auth_hits WHERE bucket = ? AND ts > ?",
                (bucket, cutoff),
            ).fetchone()
            if int(row[0] if row else 0) >= max(1, int(max_hits)):
                return (
                    True,
                    429,
                    "Too many failed attempts. Please wait a few minutes and try again.",
                )
            return False, 200, ""
        except (sqlite3.Error, OSError):
            return True, 503, "Authentication service temporarily unavailable."
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def check_and_record(
        self,
        *,
        namespace: str,
        subject: str,
        max_hits: int,
        window_seconds: float,
        now: Optional[float] = None,
    ) -> tuple[bool, int, str]:
        """Sliding-window rate check for a single auth bucket.

        Returns ``(allowed, http_status, safe_error_message)``.
        """
        ts = time.time() if now is None else float(now)
        bucket = _bucket_key(namespace, subject)
        cutoff = ts - max(1.0, float(window_seconds))
        conn = None
        try:
            conn = self._connect()
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "DELETE FROM auth_hits WHERE bucket = ? AND ts <= ?",
                (bucket, cutoff),
            )
            row = conn.execute(
                "SELECT COUNT(*) FROM auth_hits WHERE bucket = ? AND ts > ?",
                (bucket, cutoff),
            ).fetchone()
            if int(row[0] if row else 0) >= max(1, int(max_hits)):
                conn.execute("ROLLBACK")
                return (
                    False,
                    429,
                    "Too many requests. Please wait a few minutes and try again.",
                )
            conn.execute(
                "INSERT INTO auth_hits(bucket, ts) VALUES (?, ?)",
                (bucket, ts),
            )
            conn.execute("COMMIT")
            return True, 200, ""
        except (sqlite3.Error, OSError):
            if conn is not None:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            return False, 503, "Authentication service temporarily unavailable."
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def check_email_quota(
        self,
        purpose: str,
        *,
        now: Optional[float] = None,
    ) -> tuple[bool, int, str]:
        """Read-only check whether the segregated daily email budget still has capacity.

        Called BEFORE account lookup so exhausted email quota fails uniformly for
        existing and non-existing accounts (no account-existence oracle) and without
        mutating or invalidating any previously issued OTP.
        """
        norm = (purpose or "").strip().lower()
        if norm == "register":
            cap = self.email_daily_limit_register
        elif norm == "password_reset":
            cap = self.email_daily_limit_recovery
        else:
            return False, 503, "Email delivery unavailable."

        ts = time.time() if now is None else float(now)
        day = _utc_day(ts)
        conn = None
        try:
            conn = self._connect()
            row = conn.execute(
                "SELECT count FROM email_daily_usage WHERE purpose = ? AND utc_day = ?",
                (norm, day),
            ).fetchone()
            used = int(row[0] if row else 0)
            if used >= cap:
                return (
                    False,
                    429,
                    "Daily email capacity reached. Please try again tomorrow.",
                )
            return True, 200, ""
        except (sqlite3.Error, OSError):
            return False, 503, "Email capacity store unavailable."
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def try_consume_email_quota(
        self,
        purpose: str,
        *,
        now: Optional[float] = None,
    ) -> tuple[bool, int, str]:
        """Consume 1 unit from the segregated daily transactional email cap.

        ``purpose`` must be ``"register"`` or ``"password_reset"``.
        Password recovery has its own reserved daily quota that registration traffic
        cannot exhaust.
        """
        norm = (purpose or "").strip().lower()
        if norm == "register":
            cap = self.email_daily_limit_register
        elif norm == "password_reset":
            cap = self.email_daily_limit_recovery
        else:
            return False, 503, "Email delivery unavailable."

        ts = time.time() if now is None else float(now)
        day = _utc_day(ts)
        old_day = _prune_cutoff_day(ts, keep_days=14)
        conn = None
        try:
            conn = self._connect()
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "DELETE FROM email_daily_usage WHERE utc_day < ?", (old_day,)
            )
            row = conn.execute(
                "SELECT count FROM email_daily_usage WHERE purpose = ? AND utc_day = ?",
                (norm, day),
            ).fetchone()
            if int(row[0] if row else 0) >= cap:
                conn.execute("ROLLBACK")
                return (
                    False,
                    429,
                    "Daily email capacity has been reached. Please try again tomorrow.",
                )
            conn.execute(
                "INSERT INTO email_daily_usage(purpose, utc_day, count) VALUES (?, ?, 1) "
                "ON CONFLICT(purpose, utc_day) DO UPDATE SET count = count + 1",
                (norm, day),
            )
            conn.execute("COMMIT")
            return True, 200, ""
        except (sqlite3.Error, OSError):
            if conn is not None:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            return False, 503, "Email service temporarily unavailable."
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def reset(self, *, clear_db: bool = False) -> None:
        if clear_db and os.path.isfile(self.db_path):
            conn = None
            try:
                conn = sqlite3.connect(self.db_path, timeout=5.0)
                conn.execute("DELETE FROM auth_hits")
                conn.execute("DELETE FROM email_daily_usage")
                conn.commit()
            except sqlite3.Error:
                pass
            finally:
                if conn is not None:
                    conn.close()


def build_default_guard() -> PersistentAuthAbuseGuard:
    return PersistentAuthAbuseGuard(
        email_daily_limit_register=_env_pos_int(
            "EMAIL_DAILY_LIMIT_REGISTER", DEFAULT_EMAIL_DAILY_LIMIT_REGISTER
        ),
        email_daily_limit_recovery=_env_pos_int(
            "EMAIL_DAILY_LIMIT_RECOVERY", DEFAULT_EMAIL_DAILY_LIMIT_RECOVERY
        ),
    )
