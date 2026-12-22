"""Shared persistent SQLite AI quota, rate-limit, concurrency, and kill-switch guard.

Covers ALL five AI routes:
- ``grade`` (/api/grade)
- ``reading`` (/api/reading)
- ``listening`` (/api/listening)
- ``enrich`` (/api/enrich)
- ``lemmatize`` (/api/lemmatize)

Design principles:
- Separate SQLite file (``ai_quota.db``) — never touches ``accounts.db`` or ``study_sync.db``.
- Lazy initialization: importing this module never creates a database file.
- Stores only pseudonymous ``user_id`` (still personal data under GDPR when linkable
  to an account; never represented as anonymous), route name, UTC day string, hit counts,
  and hit timestamps. Zero learner text, zero prompts, zero AI outputs, zero tokens.
- Enforces:
  1. Emergency AI shutdown (``AI_EMERGENCY_DISABLE=1`` -> HTTP 503).
  2. Per-route and combined global concurrency limits.
  3. Persistent per-user per-route sliding-window rate limits.
  4. Persistent per-user per-route daily caps.
  5. Persistent per-route global daily caps.
  6. Persistent combined global daily AI budget across ALL 5 routes.
- Fails closed (HTTP 503) if the quota store cannot be accessed, and HTTP 429 when
  concurrency, rate, or daily limits are exceeded.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

SCHEMA_VERSION = 1
_DEFAULT_DB_FILENAME = "ai_quota.db"
SUPPORTED_ROUTES = frozenset({"grade", "reading", "listening", "enrich", "lemmatize"})


@dataclass(frozen=True)
class RouteLimitConfig:
    max_per_window: int
    window_seconds: float
    max_per_user_day: int
    max_global_day: int
    max_concurrent_per_user: int
    max_concurrent_global: int


# Conservative initial Free Public Beta defaults (all env-overridable).
DEFAULT_COMBINED_GLOBAL_DAILY_LIMIT = 600
DEFAULT_COMBINED_MAX_CONCURRENT = 8

DEFAULT_ROUTE_LIMITS: Dict[str, RouteLimitConfig] = {
    "grade": RouteLimitConfig(
        max_per_window=10,
        window_seconds=60.0,
        max_per_user_day=40,
        max_global_day=250,
        max_concurrent_per_user=2,
        max_concurrent_global=6,
    ),
    "reading": RouteLimitConfig(
        max_per_window=3,
        window_seconds=60.0,
        max_per_user_day=6,
        max_global_day=80,
        max_concurrent_per_user=1,
        max_concurrent_global=4,
    ),
    "listening": RouteLimitConfig(
        max_per_window=3,
        window_seconds=60.0,
        max_per_user_day=6,
        max_global_day=80,
        max_concurrent_per_user=1,
        max_concurrent_global=4,
    ),
    "enrich": RouteLimitConfig(
        max_per_window=10,
        window_seconds=60.0,
        max_per_user_day=25,
        max_global_day=150,
        max_concurrent_per_user=2,
        max_concurrent_global=6,
    ),
    "lemmatize": RouteLimitConfig(
        max_per_window=30,
        window_seconds=60.0,
        max_per_user_day=80,
        max_global_day=300,
        max_concurrent_per_user=2,
        max_concurrent_global=8,
    ),
}


def default_db_path(folder: Optional[str] = None) -> str:
    """Path that would be opened for the persistent shared AI quota store."""
    base = (
        str(folder).strip()
        if folder
        else (os.getenv("AI_QUOTA_DIR") or "").strip()
        or (os.getenv("LEMMATIZE_QUOTA_DIR") or "").strip()
        or os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(base, _DEFAULT_DB_FILENAME)


def emergency_ai_disabled() -> bool:
    """Return True when ``AI_EMERGENCY_DISABLE`` is enabled."""
    val = (os.getenv("AI_EMERGENCY_DISABLE") or "").strip().lower()
    return val in ("1", "true", "yes", "on")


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


class PersistentAIQuotaGuard:
    """Thread-safe shared concurrency + persistent SQLite quota guard for all AI routes."""

    def __init__(
        self,
        *,
        db_path: Optional[str] = None,
        route_limits: Optional[Dict[str, RouteLimitConfig]] = None,
        max_combined_global_day: int = DEFAULT_COMBINED_GLOBAL_DAILY_LIMIT,
        max_combined_concurrent: int = DEFAULT_COMBINED_MAX_CONCURRENT,
    ) -> None:
        self._explicit_db_path = db_path
        self.route_limits: Dict[str, RouteLimitConfig] = dict(
            route_limits or DEFAULT_ROUTE_LIMITS
        )
        self.max_combined_global_day = max(1, int(max_combined_global_day))
        self.max_combined_concurrent = max(1, int(max_combined_concurrent))
        self._lock = threading.Lock()
        self._inflight_combined: int = 0
        self._inflight_route: Dict[str, int] = {}
        self._inflight_user_route: Dict[tuple[int, str], int] = {}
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
                "CREATE TABLE IF NOT EXISTS ai_window_hits ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "user_id INTEGER NOT NULL, "
                "route TEXT NOT NULL, "
                "ts REAL NOT NULL)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ai_window_hits_user_route_ts "
                "ON ai_window_hits(user_id, route, ts)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS ai_daily_user_usage ("
                "user_id INTEGER NOT NULL, "
                "route TEXT NOT NULL, "
                "utc_day TEXT NOT NULL, "
                "count INTEGER NOT NULL, "
                "PRIMARY KEY (user_id, route, utc_day))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS ai_daily_route_usage ("
                "route TEXT NOT NULL, "
                "utc_day TEXT NOT NULL, "
                "count INTEGER NOT NULL, "
                "PRIMARY KEY (route, utc_day))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS ai_daily_combined_usage ("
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
        self,
        user_id: int,
        route: str,
        *,
        now: Optional[float] = None,
    ) -> tuple[bool, int, str]:
        """Acquire concurrency + persistent rate/daily/combined AI quota.

        Returns ``(allowed, http_status, safe_error_message)``.
        Call :meth:`release` in ``finally`` whenever ``allowed`` is ``True``.
        """
        if emergency_ai_disabled():
            return (
                False,
                503,
                "Tính năng AI đang tạm dừng bảo trì. Hãy thử lại sau.",
            )

        route_name = (route or "").strip().lower()
        cfg = self.route_limits.get(route_name)
        if cfg is None:
            return False, 503, "Dịch vụ AI tạm thời không sẵn sàng."

        uid = int(user_id)
        ts = time.time() if now is None else float(now)

        # 1. Fast in-process concurrency guard
        with self._lock:
            if self._inflight_combined >= self.max_combined_concurrent:
                return False, 429, "Hệ thống AI đang bận. Hãy thử lại sau ít giây."
            if self._inflight_route.get(route_name, 0) >= cfg.max_concurrent_global:
                return False, 429, "Hệ thống AI đang bận. Hãy thử lại sau ít giây."
            if (
                self._inflight_user_route.get((uid, route_name), 0)
                >= cfg.max_concurrent_per_user
            ):
                return (
                    False,
                    429,
                    "Bạn đang có một yêu cầu AI khác đang xử lý. Hãy chờ hoàn tất.",
                )
            self._inflight_combined += 1
            self._inflight_route[route_name] = (
                self._inflight_route.get(route_name, 0) + 1
            )
            self._inflight_user_route[(uid, route_name)] = (
                self._inflight_user_route.get((uid, route_name), 0) + 1
            )

        # 2. Persistent SQLite window + per-user daily + per-route global + combined global
        conn = None
        try:
            conn = self._connect()
            conn.execute("BEGIN IMMEDIATE")
            cutoff_ts = ts - cfg.window_seconds
            day = _utc_day(ts)
            old_day = _prune_cutoff_day(ts, keep_days=14)

            conn.execute(
                "DELETE FROM ai_window_hits WHERE route = ? AND ts <= ?",
                (route_name, cutoff_ts),
            )
            conn.execute(
                "DELETE FROM ai_daily_user_usage WHERE utc_day < ?", (old_day,)
            )
            conn.execute(
                "DELETE FROM ai_daily_route_usage WHERE utc_day < ?", (old_day,)
            )
            conn.execute(
                "DELETE FROM ai_daily_combined_usage WHERE utc_day < ?", (old_day,)
            )

            win_row = conn.execute(
                "SELECT COUNT(*) FROM ai_window_hits WHERE user_id = ? AND route = ? AND ts > ?",
                (uid, route_name, cutoff_ts),
            ).fetchone()
            if int(win_row[0] if win_row else 0) >= cfg.max_per_window:
                conn.execute("ROLLBACK")
                self.release(uid, route_name)
                return (
                    False,
                    429,
                    "Bạn gửi yêu cầu AI quá nhanh. Hãy thử lại sau ít phút.",
                )

            user_row = conn.execute(
                "SELECT count FROM ai_daily_user_usage WHERE user_id = ? AND route = ? AND utc_day = ?",
                (uid, route_name, day),
            ).fetchone()
            if int(user_row[0] if user_row else 0) >= cfg.max_per_user_day:
                conn.execute("ROLLBACK")
                self.release(uid, route_name)
                return (
                    False,
                    429,
                    "Bạn đã dùng hết hạn mức AI hôm nay cho tính năng này. Hãy thử lại ngày mai.",
                )

            route_row = conn.execute(
                "SELECT count FROM ai_daily_route_usage WHERE route = ? AND utc_day = ?",
                (route_name, day),
            ).fetchone()
            if int(route_row[0] if route_row else 0) >= cfg.max_global_day:
                conn.execute("ROLLBACK")
                self.release(uid, route_name)
                return (
                    False,
                    429,
                    "Hệ thống đã chạm hạn mức AI hôm nay cho tính năng này. Hãy thử lại ngày mai.",
                )

            combined_row = conn.execute(
                "SELECT count FROM ai_daily_combined_usage WHERE utc_day = ?",
                (day,),
            ).fetchone()
            if int(combined_row[0] if combined_row else 0) >= self.max_combined_global_day:
                conn.execute("ROLLBACK")
                self.release(uid, route_name)
                return (
                    False,
                    429,
                    "Hệ thống đã chạm tổng hạn mức AI trong ngày. Hãy thử lại ngày mai.",
                )

            conn.execute(
                "INSERT INTO ai_window_hits(user_id, route, ts) VALUES (?, ?, ?)",
                (uid, route_name, ts),
            )
            conn.execute(
                "INSERT INTO ai_daily_user_usage(user_id, route, utc_day, count) VALUES (?, ?, ?, 1) "
                "ON CONFLICT(user_id, route, utc_day) DO UPDATE SET count = count + 1",
                (uid, route_name, day),
            )
            conn.execute(
                "INSERT INTO ai_daily_route_usage(route, utc_day, count) VALUES (?, ?, 1) "
                "ON CONFLICT(route, utc_day) DO UPDATE SET count = count + 1",
                (route_name, day),
            )
            conn.execute(
                "INSERT INTO ai_daily_combined_usage(utc_day, count) VALUES (?, 1) "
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
            self.release(uid, route_name)
            return False, 503, "Dịch vụ AI tạm thời không sẵn sàng."
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def release(self, user_id: int, route: str) -> None:
        uid = int(user_id)
        route_name = (route or "").strip().lower()
        with self._lock:
            key = (uid, route_name)
            cur_u = self._inflight_user_route.get(key, 0)
            if cur_u <= 1:
                self._inflight_user_route.pop(key, None)
            else:
                self._inflight_user_route[key] = cur_u - 1
            cur_r = self._inflight_route.get(route_name, 0)
            if cur_r <= 1:
                self._inflight_route.pop(route_name, None)
            else:
                self._inflight_route[route_name] = cur_r - 1
            if self._inflight_combined > 0:
                self._inflight_combined -= 1

    def reset(self, *, clear_db: bool = False) -> None:
        with self._lock:
            self._inflight_combined = 0
            self._inflight_route.clear()
            self._inflight_user_route.clear()
        if clear_db and os.path.isfile(self.db_path):
            conn = None
            try:
                conn = sqlite3.connect(self.db_path, timeout=5.0)
                conn.execute("DELETE FROM ai_window_hits")
                conn.execute("DELETE FROM ai_daily_user_usage")
                conn.execute("DELETE FROM ai_daily_route_usage")
                conn.execute("DELETE FROM ai_daily_combined_usage")
                conn.commit()
            except sqlite3.Error:
                pass
            finally:
                if conn is not None:
                    conn.close()


def build_default_guard() -> PersistentAIQuotaGuard:
    """Create the default shared AI quota guard from environment variables."""
    limits: Dict[str, RouteLimitConfig] = {}
    for route, base in DEFAULT_ROUTE_LIMITS.items():
        prefix = f"AI_{route.upper()}"
        limits[route] = RouteLimitConfig(
            max_per_window=_env_pos_int(f"{prefix}_RATE_PER_MIN", base.max_per_window),
            window_seconds=base.window_seconds,
            max_per_user_day=_env_pos_int(
                f"{prefix}_DAILY_PER_USER", base.max_per_user_day
            ),
            max_global_day=_env_pos_int(f"{prefix}_DAILY_GLOBAL", base.max_global_day),
            max_concurrent_per_user=_env_pos_int(
                f"{prefix}_MAX_CONCURRENT_PER_USER", base.max_concurrent_per_user
            ),
            max_concurrent_global=_env_pos_int(
                f"{prefix}_MAX_CONCURRENT_GLOBAL", base.max_concurrent_global
            ),
        )
    return PersistentAIQuotaGuard(
        route_limits=limits,
        max_combined_global_day=_env_pos_int(
            "AI_GLOBAL_DAILY_LIMIT", DEFAULT_COMBINED_GLOBAL_DAILY_LIMIT
        ),
        max_combined_concurrent=_env_pos_int(
            "AI_GLOBAL_MAX_CONCURRENT", DEFAULT_COMBINED_MAX_CONCURRENT
        ),
    )
