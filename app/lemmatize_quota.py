"""Persistent SQLite rate-limit, daily quota, and concurrency guard for /api/lemmatize.

Design principles:
- Separate SQLite file (``lemmatize_quota.db``) — never touches ``accounts.db``
  or ``study_sync.db``.
- Lazy initialization: importing this module never creates a database file.
- Zero PII / zero learner text / zero tokens stored: records only ``user_id``,
  UTC date string, hit counts, and monotonic/wall-clock hit timestamps.
- Persists per-account sliding-window rate limits, per-account daily quotas,
  and a global daily request budget across service restarts.
- Fails closed (HTTP 503) if the quota store cannot be accessed, and HTTP 429
  when concurrency, rate, per-account daily, or global daily caps are exceeded.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

SCHEMA_VERSION = 1
_DEFAULT_DB_FILENAME = "lemmatize_quota.db"


def default_db_path(folder: Optional[str] = None) -> str:
    """Path that would be opened for the persistent lemmatize quota store."""
    base = (
        str(folder).strip()
        if folder
        else (os.getenv("LEMMATIZE_QUOTA_DIR") or "").strip()
        or os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(base, _DEFAULT_DB_FILENAME)


def _env_pos_int(name: str, default: int) -> int:
    try:
        val = int((os.getenv(name) or "").strip() or default)
        return val if val > 0 else default
    except ValueError:
        return default


def _utc_day(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _prune_cutoff_day(ts: float, keep_days: int = 14) -> str:
    dt = datetime.fromtimestamp(ts, tz=timezone.utc) - timedelta(days=keep_days)
    return dt.strftime("%Y-%m-%d")


class PersistentLemmatizeGuard:
    """Thread-safe concurrency guard + SQLite-backed persistent rate/quota store."""

    def __init__(
        self,
        *,
        db_path: Optional[str] = None,
        max_per_window: int = 30,
        window_seconds: float = 60.0,
        max_per_user_day: int = 300,
        max_global_day: int = 5000,
        max_concurrent_per_user: int = 2,
        max_concurrent_global: int = 8,
    ):
        self._explicit_db_path = db_path
        self.max_per_window = max(1, int(max_per_window))
        self.window_seconds = max(1.0, float(window_seconds))
        self.max_per_user_day = max(1, int(max_per_user_day))
        self.max_global_day = max(1, int(max_global_day))
        self.max_concurrent_per_user = max(1, int(max_concurrent_per_user))
        self.max_concurrent_global = max(1, int(max_concurrent_global))
        self._lock = threading.Lock()
        self._inflight_user: dict[int, int] = {}
        self._inflight_global: int = 0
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
                "CREATE TABLE IF NOT EXISTS window_hits ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "user_id INTEGER NOT NULL, "
                "ts REAL NOT NULL)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_window_hits_user_ts "
                "ON window_hits(user_id, ts)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS daily_user_usage ("
                "user_id INTEGER NOT NULL, "
                "utc_day TEXT NOT NULL, "
                "count INTEGER NOT NULL, "
                "PRIMARY KEY (user_id, utc_day))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS daily_global_usage ("
                "utc_day TEXT PRIMARY KEY, "
                "count INTEGER NOT NULL)"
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

    def try_acquire(
        self, user_id: int, *, now: Optional[float] = None
    ) -> tuple[bool, int, str]:
        """Acquire a concurrency slot + persistent rate/daily quota unit.

        Returns ``(allowed, http_status, safe_error_message)``.
        Call :meth:`release` in ``finally`` whenever ``allowed`` is ``True``.
        """
        uid = int(user_id)
        ts = time.time() if now is None else float(now)

        # 1. Fast in-process concurrency guard
        with self._lock:
            if self._inflight_global >= self.max_concurrent_global:
                return False, 429, "Hệ thống đang bận, hãy thử lại sau."
            if self._inflight_user.get(uid, 0) >= self.max_concurrent_per_user:
                return False, 429, "Đang có yêu cầu chuẩn hóa từ khác đang xử lý."
            self._inflight_user[uid] = self._inflight_user.get(uid, 0) + 1
            self._inflight_global += 1

        # 2. Persistent SQLite sliding-window + per-account daily + global daily cap
        conn = None
        try:
            conn = self._connect()
            conn.execute("BEGIN IMMEDIATE")
            cutoff_ts = ts - self.window_seconds
            day = _utc_day(ts)
            old_day = _prune_cutoff_day(ts, keep_days=14)

            conn.execute("DELETE FROM window_hits WHERE ts <= ?", (cutoff_ts,))
            conn.execute("DELETE FROM daily_user_usage WHERE utc_day < ?", (old_day,))
            conn.execute("DELETE FROM daily_global_usage WHERE utc_day < ?", (old_day,))

            win_row = conn.execute(
                "SELECT COUNT(*) FROM window_hits WHERE user_id = ? AND ts > ?",
                (uid, cutoff_ts),
            ).fetchone()
            win_count = int(win_row[0] if win_row else 0)
            if win_count >= self.max_per_window:
                conn.execute("ROLLBACK")
                self.release(uid)
                return False, 429, "Bạn gửi yêu cầu quá nhanh. Hãy thử lại sau ít phút."

            user_day_row = conn.execute(
                "SELECT count FROM daily_user_usage WHERE user_id = ? AND utc_day = ?",
                (uid, day),
            ).fetchone()
            user_day_count = int(user_day_row[0] if user_day_row else 0)
            if user_day_count >= self.max_per_user_day:
                conn.execute("ROLLBACK")
                self.release(uid)
                return (
                    False,
                    429,
                    "Bạn đã dùng hết lượt chuẩn hóa từ bằng AI hôm nay. Hãy dùng chế độ offline hoặc thử lại ngày mai.",
                )

            global_row = conn.execute(
                "SELECT count FROM daily_global_usage WHERE utc_day = ?",
                (day,),
            ).fetchone()
            global_count = int(global_row[0] if global_row else 0)
            if global_count >= self.max_global_day:
                conn.execute("ROLLBACK")
                self.release(uid)
                return (
                    False,
                    429,
                    "Hệ thống đã chạm hạn mức AI chuẩn hóa từ trong ngày. Hãy dùng chế độ offline hoặc thử lại ngày mai.",
                )

            conn.execute(
                "INSERT INTO window_hits(user_id, ts) VALUES (?, ?)",
                (uid, ts),
            )
            conn.execute(
                "INSERT INTO daily_user_usage(user_id, utc_day, count) VALUES (?, ?, 1) "
                "ON CONFLICT(user_id, utc_day) DO UPDATE SET count = count + 1",
                (uid, day),
            )
            conn.execute(
                "INSERT INTO daily_global_usage(utc_day, count) VALUES (?, 1) "
                "ON CONFLICT(utc_day) DO UPDATE SET count = count + 1",
                (day,),
            )
            conn.execute("COMMIT")
            return True, 200, ""
        except (sqlite3.Error, OSError):
            if conn is not None:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            self.release(uid)
            # Fail closed: never silently disable quota enforcement on DB error.
            return False, 503, "Dịch vụ chuẩn hóa từ tạm thời không sẵn sàng."
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def release(self, user_id: int) -> None:
        uid = int(user_id)
        with self._lock:
            current = self._inflight_user.get(uid, 0)
            if current <= 1:
                self._inflight_user.pop(uid, None)
            else:
                self._inflight_user[uid] = current - 1
            if self._inflight_global > 0:
                self._inflight_global -= 1

    def reset(self, *, clear_db: bool = False) -> None:
        """Clear in-process concurrency state (and optionally persistent tables for tests)."""
        with self._lock:
            self._inflight_user.clear()
            self._inflight_global = 0
        if clear_db and os.path.isfile(self.db_path):
            conn = None
            try:
                conn = sqlite3.connect(self.db_path, timeout=5.0)
                conn.execute("DELETE FROM window_hits")
                conn.execute("DELETE FROM daily_user_usage")
                conn.execute("DELETE FROM daily_global_usage")
                conn.commit()
            except sqlite3.Error:
                pass
            finally:
                if conn is not None:
                    conn.close()


def build_default_guard() -> PersistentLemmatizeGuard:
    """Create the default server guard configured from environment variables."""
    return PersistentLemmatizeGuard(
        max_per_window=_env_pos_int("LEMMATIZE_RATE_LIMIT_PER_MIN", 30),
        window_seconds=60.0,
        max_per_user_day=_env_pos_int("LEMMATIZE_DAILY_LIMIT_PER_USER", 300),
        max_global_day=_env_pos_int("LEMMATIZE_DAILY_LIMIT_GLOBAL", 5000),
        max_concurrent_per_user=_env_pos_int("LEMMATIZE_MAX_CONCURRENT_PER_USER", 2),
        max_concurrent_global=_env_pos_int("LEMMATIZE_MAX_CONCURRENT_GLOBAL", 8),
    )
