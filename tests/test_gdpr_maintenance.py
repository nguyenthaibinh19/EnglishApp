"""Clean-up of expired rows and explicit secure deletion. Synthetic data only."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import socket
import sqlite3
import sys
import threading
import time
from pathlib import Path

import pytest

import account_server
import account_store
import ai_quota
import auth_limits
import lemmatize_quota
import sync_http
import sync_store

ROOT = Path(__file__).resolve().parents[1]
DAY = 24 * 60 * 60
PASSWORD = "synthetic-password-1"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    for name in ("STUDY_SYNC_DIR", "AI_QUOTA_DIR", "LEMMATIZE_QUOTA_DIR", "AUTH_LIMITS_DIR"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setenv("OTP_HMAC_SECRET", "synthetic-otp-secret-of-sufficient-length")
    account_store.add_user("anna@example.test", PASSWORD, str(tmp_path))
    connection = account_store.connect(str(tmp_path))
    connection.execute("UPDATE users SET email = username, email_verified = 1")
    connection.commit()
    connection.close()
    return tmp_path


def _guards(folder: Path):
    return (
        auth_limits.PersistentAuthAbuseGuard(db_path=str(folder / "auth_limits.db")),
        ai_quota.PersistentAIQuotaGuard(db_path=str(folder / "ai_quota.db")),
        lemmatize_quota.PersistentLemmatizeGuard(db_path=str(folder / "lemmatize_quota.db")),
    )


def _create_companions(folder: Path) -> None:
    for guard in _guards(folder):
        guard._connect().close()


def _sql(path: Path, statement: str, rows=None):
    connection = sqlite3.connect(path)
    try:
        if rows is None:
            return connection.execute(statement).fetchall()
        connection.executemany(statement, rows)
        connection.commit()
    finally:
        connection.close()


def _codes(folder: Path, table: str, rows) -> None:
    """``rows`` are (key, expires_at, consumed_at)."""
    if table == "pending_registrations":
        statement = (
            "INSERT INTO pending_registrations(tx_id, email, password_hash, salt, code_hash, code_salt,"
            " expires_at, resend_available_at, consumed_at, created_at)"
            " VALUES (?, 'p@example.test', 'h', 's', 'c', 's', ?, 0, ?, 'x')"
        )
    else:
        statement = (
            "INSERT INTO password_reset_codes(reset_id, user_id, email, code_hash, code_salt,"
            " expires_at, consumed_at, created_at) VALUES (?, 1, 'anna@example.test', 'c', 's', ?, ?, 'x')"
        )
    _sql(folder / "accounts.db", statement, rows)


def _purge(folder: Path, **kwargs) -> dict:
    return account_store.purge_expired_records(str(folder), **{"apply": True, **kwargs})


def _dump(path: Path) -> list:
    connection = sqlite3.connect(path)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def test_time_boundaries_of_codes_and_sessions(folder):
    now = 1_800_000_000
    rows = [
        ("old", now - DAY - 1, None),
        ("used-old", now - DAY - 1, now - DAY - 500),
        ("edge", now - DAY, None),
        ("expired-recent", now - 1, None),
        ("used-recent", now - 1, now - 300),
        ("live", now + 900, None),
        # Created 61 and 59 minutes ago, never delivered.
        ("unsent-old", now + 900 - 3660, -1),
        ("unsent-recent", now + 900 - 3540, -1),
    ]
    for table in ("pending_registrations", "password_reset_codes"):
        _codes(folder, table, rows)
    _sql(
        folder / "accounts.db",
        "INSERT INTO sessions(token, user_id, expires_at) VALUES (?, 1, ?)",
        [("gone", now - 1), ("gone-now", now), ("active", now + 1), ("fresh", now + 30 * DAY)],
    )
    result = _purge(folder, now=now)
    kept = {"edge", "expired-recent", "used-recent", "live", "unsent-recent"}
    assert {row[0] for row in _sql(folder / "accounts.db", "SELECT tx_id FROM pending_registrations")} == kept
    assert {row[0] for row in _sql(folder / "accounts.db", "SELECT reset_id FROM password_reset_codes")} == kept
    assert {row[0] for row in _sql(folder / "accounts.db", "SELECT token FROM sessions")} == {"active", "fresh"}
    assert result["complete"] is True
    assert result["rows"]["accounts.sessions"] == 2


def test_time_boundaries_of_limit_and_quota_rows(folder):
    _create_companions(folder)
    now = 1_800_000_000.5
    day = lambda age: time.strftime("%Y-%m-%d", time.gmtime(now - age * DAY))
    hits = [("k", now - DAY - 0.01), ("k", now - DAY), ("k", now - DAY + 0.01), ("k", now)]
    _sql(folder / "auth_limits.db", "INSERT INTO auth_hits(bucket, ts) VALUES (?, ?)", hits)
    _sql(folder / "auth_limits.db", "INSERT INTO email_daily_usage VALUES ('register', ?, 3)",
         [(day(15),), (day(14),), (day(0),)])
    _sql(folder / "ai_quota.db", "INSERT INTO ai_window_hits(user_id, route, ts) VALUES (1, ?, ?)", hits)
    _sql(folder / "ai_quota.db", "INSERT INTO ai_daily_user_usage VALUES (1, 'grade', ?, 3)",
         [(day(15),), (day(14),), (day(0),)])
    _sql(folder / "lemmatize_quota.db", "INSERT INTO window_hits(user_id, ts) VALUES (1, ?)",
         [(ts,) for _key, ts in hits])
    assert _purge(folder, now=now)["complete"] is True
    for name, table in (
        ("auth_limits", "auth_hits"), ("ai_quota", "ai_window_hits"), ("lemmatize_quota", "window_hits")
    ):
        assert _sql(folder / f"{name}.db", f"SELECT ts FROM {table} ORDER BY ts") == [
            (now - DAY + 0.01,), (now,)
        ]
    for name, table in (("auth_limits", "email_daily_usage"), ("ai_quota", "ai_daily_user_usage")):
        assert _sql(folder / f"{name}.db", f"SELECT utc_day FROM {table} ORDER BY utc_day") == [
            (day(14),), (day(0),)
        ]


def test_running_limits_quotas_sessions_and_codes_still_work(folder):
    now = time.time()
    auth, quota, _lemma = _guards(folder)
    hit = dict(namespace="data_req_uid", subject="1", max_hits=5, window_seconds=DAY)
    for step in range(5):
        assert auth.check_and_record(now=now - DAY + 60 + step, **hit)[0]
    day_start = now - now % DAY
    for step in range(6):
        assert quota.try_acquire(1, "reading", now=day_start + 0.001 * step + 61 * (step // 3))[0]
        quota.release(1, "reading")
    token = account_store.login("anna@example.test", PASSWORD, str(folder))
    code = account_store.request_password_reset("anna@example.test", folder=str(folder))["code"]
    assert _purge(folder)["complete"] is True
    assert auth.check_and_record(now=now, **hit)[1] == 429
    assert quota.try_acquire(1, "reading", now=day_start + 600)[1] == 429
    assert account_store.user_for_token(token, str(folder))["id"] == 1
    account_store.confirm_password_reset(
        "anna@example.test", code, "synthetic-password-2", folder=str(folder)
    )
    assert account_store.user_for_token(token, str(folder)) is None


def test_protected_records_are_untouched(folder):
    _create_companions(folder)
    accounts = folder / "accounts.db"
    _sql(accounts, "INSERT INTO data_requests(user_id, request_type, created_at) VALUES (?, 'erasure', '2001-01-01')", [(1,)])
    _sql(accounts, "INSERT INTO erasure_journal VALUES (?, '2001-01-01 00:00:00', '[]')", [(1,)])
    _sql(folder / "auth_limits.db", "INSERT INTO meta VALUES (?, '2001-01-01 00:00:00')", [("erased_user:9",)])
    sync_store.connect(str(folder / "study_sync.db")).close()
    ledger = folder / account_store.IDENTITY_LEDGER_FILE
    files = [ledger, folder / "study_sync.db"]
    before = [path.read_bytes() for path in files], _dump(accounts), _dump(folder / "auth_limits.db")
    assert _purge(folder, now=time.time() + 5 * 365 * DAY)["complete"] is True
    assert before == ([path.read_bytes() for path in files], _dump(accounts), _dump(folder / "auth_limits.db"))


def test_count_only_is_the_default_and_deletes_nothing(folder):
    _codes(folder, "password_reset_codes", [("old", 5, None)])
    before = _dump(folder / "accounts.db")
    result = account_store.purge_expired_records(str(folder))
    assert result["rows"]["accounts.password_reset_codes"] == 1
    assert (result["applied"], result["complete"]) == (False, False)
    assert result["absent"] == ["auth_limits", "ai_quota", "lemmatize_quota"]
    assert _dump(folder / "accounts.db") == before
    assert not (folder / "auth_limits.db").exists()


def test_missing_accounts_database_is_not_created(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(account_store.ConfigurationError):
        _purge(empty)
    assert list(empty.iterdir()) == []


def test_each_run_is_bounded_and_the_next_run_continues(folder, monkeypatch):
    monkeypatch.setattr(account_store, "PURGE_BATCH_ROWS", 10)
    monkeypatch.setattr(account_store, "PURGE_MAX_BATCHES", 3)
    _codes(folder, "password_reset_codes", [(f"r{n}", 5, None) for n in range(50)])
    first = _purge(folder)
    assert (first["rows"]["accounts.password_reset_codes"], first["complete"]) == (30, False)
    second = _purge(folder)
    assert (second["rows"]["accounts.password_reset_codes"], second["complete"]) == (20, True)


def test_locked_database_does_not_stop_the_others_and_is_retried(folder, monkeypatch):
    _create_companions(folder)
    _codes(folder, "password_reset_codes", [("old", 5, None)])
    for name, table, columns in (
        ("auth_limits", "auth_hits", "bucket, ts"), ("lemmatize_quota", "window_hits", "user_id, ts")
    ):
        _sql(folder / f"{name}.db", f"INSERT INTO {table}({columns}) VALUES (?, 5)", [(1,)])
    real_open = account_store._open_companion

    def impatient(path):
        connection = real_open(path)
        connection.execute("PRAGMA busy_timeout=0")
        return connection

    monkeypatch.setattr(account_store, "_open_companion", impatient)
    holder = sqlite3.connect(folder / "auth_limits.db", isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    result = _purge(folder)
    holder.close()
    assert result["errors"] == {"auth_limits": "OperationalError"}
    assert result["complete"] is False
    assert result["rows"]["accounts.password_reset_codes"] == 1
    assert result["rows"]["lemmatize_quota.window_hits"] == 1
    assert _sql(folder / "auth_limits.db", "SELECT COUNT(*) FROM auth_hits") == [(1,)]
    assert _purge(folder)["complete"] is True
    assert _sql(folder / "auth_limits.db", "SELECT COUNT(*) FROM auth_hits") == [(0,)]


def test_interrupted_batch_is_rolled_back_and_can_run_again(folder, monkeypatch):
    _codes(folder, "password_reset_codes", [(f"r{n}", 5, None) for n in range(3)])
    real_open = account_store._open_companion

    class Dying:
        def __init__(self, connection):
            self._connection = connection

        def __getattr__(self, name):
            return getattr(self._connection, name)

        def commit(self):
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(account_store, "_open_companion", lambda path: Dying(real_open(path)))
        with pytest.raises(KeyboardInterrupt):
            _purge(folder)
    assert _sql(folder / "accounts.db", "SELECT COUNT(*) FROM password_reset_codes") == [(3,)]
    assert _purge(folder)["rows"]["accounts.password_reset_codes"] == 3


@pytest.mark.parametrize("damage", ["missing", "stale", "companion-ahead"])
def test_untrusted_ledger_stops_the_cleanup_and_keeps_the_evidence(folder, damage):
    _create_companions(folder)
    _codes(folder, "password_reset_codes", [("old", 5, None)])
    ledger = folder / account_store.IDENTITY_LEDGER_FILE
    if damage == "missing":
        ledger.unlink()
    elif damage == "stale":
        content = json.loads(ledger.read_text())
        content["high_water_mark"] = 0
        ledger.write_text(json.dumps(content))
    # Old usage of an ID that this accounts.db never allocated: proof of a stale restore.
    owner = 7 if damage == "companion-ahead" else 1
    _sql(folder / "ai_quota.db", "INSERT INTO ai_daily_user_usage VALUES (?, 'grade', '2001-01-01', 1)", [(owner,)])
    with pytest.raises(account_store.IdentityRecoveryError):
        _purge(folder)
    assert _sql(folder / "ai_quota.db", "SELECT user_id FROM ai_daily_user_usage") == [(owner,)]
    assert _sql(folder / "accounts.db", "SELECT COUNT(*) FROM password_reset_codes") == [(1,)]


def test_command_prints_counts_only(folder, monkeypatch, capsys):
    _codes(folder, "password_reset_codes", [("secret-reset-id", 5, None)])
    monkeypatch.setattr(account_store, "db_path", lambda _folder=None: str(folder / "accounts.db"))
    run = lambda *words: (
        monkeypatch.setattr(sys, "argv", ["account_server.py", "cleanup", *words]),
        account_server.main(),
        capsys.readouterr().out,
    )[1:]
    code, out = run()
    assert code == 0 and json.loads(out)["applied"] is False
    code, out = run("--aply")
    assert code == 2
    assert _sql(folder / "accounts.db", "SELECT COUNT(*) FROM password_reset_codes") == [(1,)]
    code, out = run("--apply")
    assert code == 0 and json.loads(out)["rows"]["accounts.password_reset_codes"] == 1
    assert "@" not in out and "secret" not in out
    (folder / account_store.IDENTITY_LEDGER_FILE).unlink()
    code, out = run("--apply")
    assert code == 1 and json.loads(out) == {"applied": False, "refused": "IdentityRecoveryError"}


def test_unit_templates_are_not_installed_by_any_script():
    hetzner = ROOT / "deploy" / "hetzner"
    for script in ("setup.sh", "deploy_lemmatize_update.sh"):
        assert "language-guard-cleanup" not in (hetzner / script).read_text(encoding="utf-8")
    for unit in ("service", "timer"):
        text = (hetzner / f"language-guard-cleanup.{unit}").read_text(encoding="utf-8")
        assert text.startswith("# TEMPLATE ONLY")


# --- The clean-up never creates, migrates or repairs anything ---


def _state(folder: Path) -> dict:
    """Name, size and hash of every file, so that a new sidecar or ledger also shows."""
    return {
        path.name: (path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
        for path in sorted(folder.iterdir())
        if path.is_file()
    }


def _everything(folder: Path) -> Path:
    """All databases as the server makes them, closed, with one expired row in each."""
    _create_companions(folder)
    sync_store.connect(str(folder / "study_sync.db")).close()
    _codes(folder, "password_reset_codes", [("old", 5, None)])
    _sql(folder / "auth_limits.db", "INSERT INTO auth_hits(bucket, ts) VALUES (?, 5)", [("k",)])
    _sql(folder / "ai_quota.db", "INSERT INTO ai_window_hits(user_id, route, ts) VALUES (?, 'grade', 5)", [(1,)])
    _sql(folder / "lemmatize_quota.db", "INSERT INTO window_hits(user_id, ts) VALUES (?, 5)", [(1,)])
    return folder


EXPIRED = {
    "accounts.password_reset_codes": 1,
    "auth_limits.auth_hits": 1,
    "ai_quota.ai_window_hits": 1,
    "lemmatize_quota.window_hits": 1,
}


def _found(result: dict) -> dict:
    return {name: count for name, count in result["rows"].items() if count}


@pytest.mark.parametrize("journal", ["WAL", "DELETE"])
def test_count_only_leaves_every_file_exactly_as_it_was(folder, journal):
    _everything(folder)
    for path in folder.glob("*.db"):
        connection = sqlite3.connect(path)
        connection.execute(f"PRAGMA journal_mode={journal}")
        connection.close()
        assert path.read_bytes()[18:20] == (b"\x02\x02" if journal == "WAL" else b"\x01\x01")
    before = _state(folder)
    assert len(before) == 6  # Five databases and the ledger, without sidecars.
    result = account_store.purge_expired_records(str(folder))
    assert _found(result) == EXPIRED and result["errors"] == {}
    assert _state(folder) == before


def test_count_only_sees_rows_in_the_wal_and_does_not_checkpoint_it(folder):
    _everything(folder)
    writer = sqlite3.connect(folder / "accounts.db")
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute("INSERT INTO sessions(token, user_id, expires_at) VALUES ('synthetic', 1, 5)")
    writer.commit()
    names = ("accounts.db", "accounts.db-wal")
    before = [(folder / name).read_bytes() for name in names]
    assert before[1]
    try:
        result = account_store.purge_expired_records(str(folder))
        assert result["rows"]["accounts.sessions"] == 1
        assert [(folder / name).read_bytes() for name in names] == before
    finally:
        writer.close()


def test_count_only_opens_no_connection_that_can_write(folder, monkeypatch):
    _everything(folder)

    def refuse(*_args, **_kwargs):
        raise AssertionError("a writing or initializing function was used")

    for name in ("connect", "_open_accounts_db", "_open_companion", "_link_identity_ledger", "_write_identity_ledger"):
        monkeypatch.setattr(account_store, name, refuse)
    opened = []
    real_open = account_store._open_read_only

    def record(path):
        connection = real_open(path)
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("CREATE TABLE should_not_exist(a)")
        opened.append(Path(path).name)
        return connection

    monkeypatch.setattr(account_store, "_open_read_only", record)
    assert _found(account_store.purge_expired_records(str(folder))) == EXPIRED
    assert set(opened) == {path.name for path in folder.glob("*.db")}


@pytest.mark.parametrize("apply", [False, True])
@pytest.mark.parametrize("name", ["accounts", "auth_limits", "ai_quota", "lemmatize_quota", "study_sync"])
@pytest.mark.parametrize(
    "kind, reason",
    [("empty", "empty"), ("foreign", "unexpected-schema"), ("text", "not-a-database"), ("folder", "not-a-file"),
     ("damaged", None)],
)
def test_unusable_database_is_refused_and_nothing_changes(folder, apply, name, kind, reason):
    _everything(folder)
    path = folder / f"{name}.db"
    if kind == "damaged":
        content = bytearray(path.read_bytes())
        content[4096:] = b"\xff" * (len(content) - 4096)
        path.write_bytes(content)
    else:
        path.unlink()
    if kind == "empty":
        path.touch()
    elif kind == "foreign":
        _sql(path, "CREATE TABLE unrelated(a)", [()])
    elif kind == "text":
        path.write_text("synthetic text, not a database")
    elif kind == "folder":
        path.mkdir()
        if name == "accounts":  # The same answer as for a missing file.
            with pytest.raises(account_store.ConfigurationError):
                account_store.purge_expired_records(str(folder), apply=apply)
            return
    files = {item: item.read_bytes() for item in folder.iterdir() if item.is_file()}
    with pytest.raises(account_store.CleanupRefusedError) as caught:
        account_store.purge_expired_records(str(folder), apply=apply)
    assert caught.value.database == name
    assert caught.value.reason == reason or (reason is None and caught.value.reason in {"damaged", "unreadable"})
    assert {item: item.read_bytes() for item in folder.iterdir() if item.is_file()} == files


@pytest.mark.parametrize("apply", [False, True])
def test_empty_or_foreign_accounts_alone_gets_no_schema_and_no_ledger(tmp_path, apply):
    for number, statement in enumerate((None, "CREATE TABLE unrelated(a)")):
        root = tmp_path / str(number)
        root.mkdir()
        (root / "accounts.db").touch()
        if statement:
            _sql(root / "accounts.db", statement, [()])
        before = _state(root)
        with pytest.raises(account_store.CleanupRefusedError):
            account_store.purge_expired_records(str(root), apply=apply)
        assert _state(root) == before
        assert list(before) == ["accounts.db"]


@pytest.mark.parametrize("apply", [False, True])
@pytest.mark.parametrize(
    "name, statement, reason",
    [
        ("accounts", "DROP TABLE erasure_journal", "unexpected-schema"),
        ("accounts", "DROP TRIGGER trg_users_require_reserved_id", "unexpected-schema"),
        ("accounts", "DROP INDEX idx_users_email_unique", "unexpected-schema"),
        ("accounts", "ALTER TABLE users DROP COLUMN age_confirmed_at", "unexpected-schema"),
        ("accounts", "UPDATE schema_meta SET value = '1' WHERE key = 'schema_version'", "unexpected-schema"),
        ("accounts", "UPDATE schema_meta SET value = '3' WHERE key = 'schema_version'", "unexpected-schema"),
        ("accounts", "DELETE FROM schema_meta WHERE key = 'last_allocated_user_id'", "no-identity-metadata"),
        ("accounts", "DELETE FROM schema_meta WHERE key = 'identity_ledger_id'", None),
        ("auth_limits", "DROP TABLE email_daily_usage", "unexpected-schema"),
        ("ai_quota", "DROP TABLE ai_daily_combined_usage", "unexpected-schema"),
        ("lemmatize_quota", "DELETE FROM meta", "unexpected-schema"),
    ],
)
def test_incomplete_database_is_refused_and_not_repaired(folder, apply, name, statement, reason):
    _everything(folder)
    _sql(folder / f"{name}.db", statement, [()])
    before = _state(folder)
    expected = account_store.CleanupRefusedError if reason else account_store.IdentityRecoveryError
    with pytest.raises(expected) as caught:
        account_store.purge_expired_records(str(folder), apply=apply)
    assert getattr(caught.value, "reason", None) == reason
    assert _state(folder) == before


@pytest.mark.parametrize("apply", [False, True])
@pytest.mark.parametrize("damage", ["missing", "invalid", "foreign", "erased-account"])
def test_unusable_ledger_is_refused_and_not_replaced(folder, apply, damage):
    _everything(folder)
    ledger = folder / account_store.IDENTITY_LEDGER_FILE
    content = json.loads(ledger.read_text())
    if damage == "missing":
        ledger.unlink()
    elif damage == "invalid":
        ledger.write_text("{")
    else:
        if damage == "foreign":
            content["ledger_id"] = "0" * 32
        else:
            content["erased"]["1"] = {"started_at": "2026-01-01 00:00:00", "completed_at": None}
        ledger.write_text(json.dumps(content))
    before = _state(folder)
    with pytest.raises(account_store.IdentityRecoveryError):
        account_store.purge_expired_records(str(folder), apply=apply)
    assert _state(folder) == before


def test_apply_changes_only_the_expired_rows(folder):
    _everything(folder)
    ledger = folder / account_store.IDENTITY_LEDGER_FILE
    paths = sorted(folder.glob("*.db"))
    before = {path.name: _dump(path) for path in paths}
    kept = ledger.read_bytes(), ledger.stat().st_mtime_ns
    result = _purge(folder)
    assert _found(result) == EXPIRED and result["complete"] is True
    assert (ledger.read_bytes(), ledger.stat().st_mtime_ns) == kept
    for path in paths:
        after = _dump(path)
        removed = [line for line in before[path.name] if line not in after]
        assert [line for line in after if line not in before[path.name]] == []
        assert len(removed) == (0 if path.name == "study_sync.db" else 1)
        assert all(line.startswith("INSERT INTO") for line in removed)
    assert set(_state(folder)) == {ledger.name, *before}


def test_account_created_during_the_check_is_not_a_stale_ledger(folder, monkeypatch):
    _everything(folder)
    real_open = account_store._open_checked

    def busy(name, path):
        connection = real_open(name, path)
        if name == "accounts":  # After every companion was read, before the ledger is.
            monkeypatch.setattr(account_store, "_open_checked", real_open)
            account_store.add_user("later@example.test", PASSWORD, str(folder))
        return connection

    monkeypatch.setattr(account_store, "_open_checked", busy)
    assert account_store.purge_expired_records(str(folder))["errors"] == {}


def test_accounts_database_migrated_from_the_first_version_is_accepted(tmp_path):
    _sql(tmp_path / "accounts.db", "CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,"
         " password_hash TEXT NOT NULL, salt TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,"
         " created_at TEXT NOT NULL)", [()])
    with pytest.raises(account_store.CleanupRefusedError):
        account_store.purge_expired_records(str(tmp_path))
    account_store.connect(str(tmp_path)).close()  # What a normal server start does.
    assert _purge(tmp_path)["complete"] is True


def test_command_names_the_refused_database(folder, monkeypatch, capsys):
    monkeypatch.setattr(account_store, "db_path", lambda _folder=None: str(folder / "accounts.db"))
    (folder / "ai_quota.db").touch()
    monkeypatch.setattr(sys, "argv", ["account_server.py", "cleanup", "--apply"])
    assert account_server.main() == 1
    assert json.loads(capsys.readouterr().out) == {
        "applied": False, "refused": "CleanupRefusedError", "database": "ai_quota", "reason": "empty",
    }


# --- The request log holds only fixed values ---

SECRET = "PRIVATE"


@pytest.fixture
def ask(capsys):
    """Send raw bytes to a real server. Returns (first response line, log text)."""
    server = account_server._Server(("127.0.0.1", 0), account_server.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def send(raw: bytes) -> tuple:
        with socket.create_connection(server.server_address, timeout=10) as client:
            client.sendall(raw)
            client.shutdown(socket.SHUT_WR)
            answer = b""
            while piece := client.recv(65536):
                answer += piece
        return answer.split(b"\r\n", 1)[0].decode(), capsys.readouterr().err

    yield send
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.mark.parametrize(
    "request_line, status, fields",
    [
        (b'GET /abc?text=one"tail=PRIVATE HTTP/1.1', 200, "GET other"),
        (b"GET /abc?text='PRIVATE' HTTP/1.1", 200, "GET other"),
        (b"GET /?email=PRIVATE%40example.test%22%0a HTTP/1.1", 200, "GET other"),
        (b"GET /%50RIVATE/PRIVATE HTTP/1.1", 200, "GET other"),
        (b"GET http://PRIVATE:PRIVATE@example.test/ HTTP/1.1", 200, "GET other"),
        (b"GET /#PRIVATE;PRIVATE HTTP/1.1", 200, "GET other"),
        (b"GET /\xff\x1b[31mPRIVATE\x07\x00 HTTP/1.1", 200, "GET other"),
        (b"GET /\rPRIVATE HTTP/1.1", 400, "invalid invalid"),
        (b"GET /abc?a=one PRIVATE HTTP/1.1", 400, "invalid invalid"),
        (b"GET /abc?a=one\tPRIVATE HTTP/1.1", 400, "invalid invalid"),
        (b"PRIVATE", 400, "invalid invalid"),
        (b"GET / PRIVATE/1.1", 400, "invalid invalid"),
        (b"GET / HTTP/9.PRIVATE", 400, "invalid invalid"),
        (b"PRIVATE / HTTP/1.1", 501, "other /"),
        (b"DELETE /PRIVATE HTTP/1.1", 501, "DELETE other"),
        (b"GET /" + b"PRIVATE" * 10000 + b" HTTP/1.1", 414, "invalid invalid"),
        (b"POST /api/login?password=PRIVATE HTTP/1.1", 400, "POST other"),
        (b"POST /api/login HTTP/1.1", 400, "POST /api/login"),
        (b"GET / HTTP/1.1", 200, "GET /"),
    ],
)
def test_log_never_holds_text_from_the_request_line(ask, request_line, status, fields):
    _answer, log = ask(request_line + b"\r\n\r\n")
    method, route = fields.split()
    assert log == f"127.0.0.1 - method={method} route={route} status={status}\n"
    assert SECRET not in log


@pytest.mark.parametrize(
    "head, body, status",
    [
        (b"Authorization: Bearer PRIVATE\r\nCookie: PRIVATE", b"", 400),
        (b"PRIVATE" * 10000 + b": x", b"", 431),
        (b"\r\n".join(b"X-%d: PRIVATE" % n for n in range(200)), b"", 431),
        (b"Content-Length: PRIVATE", b"", 400),
        (b"Content-Length: 9", b'"PRIVATE"', 400),
        (b"Content-Length: 9", b"{PRIVATE}", 400),
    ],
)
def test_log_never_holds_headers_or_bodies_of_refused_requests(ask, head, body, status):
    _answer, log = ask(b"POST /api/login HTTP/1.1\r\n" + head + b"\r\n\r\n" + body)
    assert log == f"127.0.0.1 - method=POST route=/api/login status={status}\n"


def test_failure_inside_a_request_logs_the_type_only(ask, monkeypatch):
    def fail(self):
        raise ValueError(f"bad value {self.path}")

    monkeypatch.setattr(account_server.Handler, "do_GET", fail)
    answer, log = ask(b"GET /PRIVATE HTTP/1.1\r\n\r\n")
    assert (answer, log) == ("", "[server] connection failed: ValueError\n")


def test_free_text_from_the_standard_library_is_not_logged(capsys):
    handler = account_server.Handler.__new__(account_server.Handler)
    handler.client_address = ("127.0.0.1", 1)
    handler.log_message("%s", "PRIVATE\nforged line")
    handler.log_error("Request timed out: %r", TimeoutError("PRIVATE"))
    handler.log_request("PRIVATE", "PRIVATE")
    assert capsys.readouterr().err == "127.0.0.1 - method=invalid route=invalid status=-\n"


def test_every_dispatched_route_has_a_log_name():
    source = (ROOT / "app" / "account_server.py").read_text(encoding="utf-8")
    dispatched = set(re.findall(r'self\.path == "([^"]+)"', source))
    assert len(dispatched) > 10
    assert dispatched | sync_http.SYNC_PATHS <= account_server._LOG_ROUTES


# --- Secure deletion ---


def _erase(folder: Path, **kwargs) -> dict:
    return account_store.erase_account_records(
        1,
        folder=str(folder),
        sync_db_path=str(folder / "study_sync.db"),
        ai_quota_db_path=str(folder / "ai_quota.db"),
        lemmatize_quota_db_path=str(folder / "lemmatize_quota.db"),
        auth_limits_db_path=str(folder / "auth_limits.db"),
        expected_identifier="anna@example.test",
        **kwargs,
    )


def _with_learning_text(folder: Path, marker: str, secure_delete: str = "ON") -> None:
    _raise_high_water_mark(folder)
    _create_companions(folder)
    connection = sync_store.connect(str(folder / "study_sync.db"))
    connection.execute(f"PRAGMA secure_delete={secure_delete}")
    for number in range(400):
        sync_store.put_vocabulary(
            connection,
            user_id=1 + number % 2 * 4,
            language_code="nl",
            # Out of order, so that pages split and rows move.
            vocab_id=f"00000000-0000-4000-8000-{number * 7919 % 1000:012d}",
            payload={"word": f"{marker if number % 2 == 0 else 'other'}{number}", "meaning": "synthetic"},
            operation_id=f"op-{number}",
            expected_revision=0,
        )
    connection.close()


def _raise_high_water_mark(folder: Path) -> None:
    for number in range(4):
        account_store.add_user(f"user{number}", PASSWORD, str(folder))


def _bytes(folder: Path, name: str) -> bytes:
    return b"".join(
        path.read_bytes() for path in (folder / name, folder / f"{name}-wal") if path.exists()
    )


def _backup(folder: Path) -> bytes:
    script = ROOT / "deploy" / "hetzner" / "backup_accounts.py"
    spec = importlib.util.spec_from_file_location("backup_accounts_gdpr", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.backup_file(str(folder / "accounts.db"), str(folder / "backups"))
    return next((folder / "backups").glob("accounts-*.db")).read_bytes()


def test_every_server_connection_turns_secure_delete_on(folder, monkeypatch):
    connections = [guard._connect() for guard in _guards(folder)]
    connections += [
        account_store.connect(str(folder)),
        account_store._open_companion(str(folder / "auth_limits.db")),
    ]
    for connection in connections:
        assert connection.execute("PRAGMA secure_delete").fetchone()[0] == 1
        connection.close()


def test_sync_requests_write_with_secure_delete_on(folder, monkeypatch):
    seen = []

    def record(connection, **_kwargs):
        seen.append(connection.execute("PRAGMA secure_delete").fetchone()[0])
        raise sync_store.SyncValidationError("stop")

    monkeypatch.setenv("STUDY_SYNC_ENABLED", "1")
    monkeypatch.setattr(sync_http.account_store, "user_for_token", lambda _token: {"id": 1})
    monkeypatch.setattr(sync_http, "_prepare", lambda _route, _body: {})
    monkeypatch.setattr(sync_http.sync_store, "put_vocabulary", record)
    headers = {"Authorization": "Bearer synthetic", "Content-Type": "application/json", "Content-Length": "2"}
    sync_http.handle_request(sync_http.SYNC_PUT, headers, io.BytesIO(b"{}"))
    assert seen == [1]


def test_erased_data_is_gone_from_the_files_and_the_next_snapshot(folder):
    _with_learning_text(folder, "SYNTHETICWORD")
    assert b"anna@example.test" in _bytes(folder, "accounts.db")
    assert _erase(folder)["complete"] is True
    assert b"anna@example.test" not in _bytes(folder, "accounts.db")
    assert b"anna@example.test" not in _backup(folder)
    study = _bytes(folder, "study_sync.db")
    assert b"SYNTHETICWORD" not in study
    assert b"other1" in study


def test_erasure_refuses_before_deleting_when_secure_delete_is_not_on(folder, monkeypatch):
    _with_learning_text(folder, "SYNTHETICWORD")
    names = ("accounts.db", "study_sync.db")
    before = [_dump(folder / name) for name in names]
    for opener in ("_open_companion", "_open_accounts_db"):
        real_open = getattr(account_store, opener)

        def weak(*args, _real=real_open, **kwargs):
            connection = _real(*args, **kwargs)
            connection.execute("PRAGMA secure_delete=FAST")
            return connection

        with monkeypatch.context() as patch:
            patch.setattr(account_store, opener, weak)
            with pytest.raises(account_store.ConfigurationError, match="nothing was deleted"):
                _erase(folder)
        assert [_dump(folder / name) for name in names] == before
    assert _erase(folder)["complete"] is True


def test_purged_codes_are_overwritten(folder):
    _codes(folder, "pending_registrations", [("synthetic-tx-marker", 5, None)])
    assert b"synthetic-tx-marker" in _bytes(folder, "accounts.db")
    assert _purge(folder)["complete"] is True
    assert b"synthetic-tx-marker" not in _bytes(folder, "accounts.db")


def test_limit_text_deleted_earlier_without_secure_delete_is_not_repaired(folder):
    """Documents a limit: the setting works from now on, not backwards."""
    connection = sqlite3.connect(folder / "accounts.db")
    connection.execute("PRAGMA secure_delete=OFF")
    connection.execute("CREATE TABLE old_note(body TEXT)")
    connection.executemany("INSERT INTO old_note VALUES (?)", [("OLDTRACE" * 400,)] * 5)
    connection.commit()
    connection.execute("DROP TABLE old_note")
    connection.commit()
    connection.close()
    assert _purge(folder)["complete"] is True
    assert b"OLDTRACE" in _bytes(folder, "accounts.db")


def test_limit_text_moved_earlier_without_secure_delete_survives_an_erasure(folder):
    """Documents a limit: SQLite leaves copies when rows move, and only VACUUM removes them."""
    _with_learning_text(folder, "SYNTHETICWORD", secure_delete="OFF")
    assert _erase(folder)["complete"] is True
    study = folder / "study_sync.db"
    assert b"SYNTHETICWORD" in study.read_bytes()
    connection = sqlite3.connect(study)
    connection.execute("VACUUM")
    connection.close()
    assert b"SYNTHETICWORD" not in study.read_bytes()


def test_limit_open_connection_keeps_deleted_text_in_the_wal(folder):
    """Documents a limit, and why the runbook stops the service before an erasure."""
    reader = sqlite3.connect(folder / "accounts.db")
    reader.execute("SELECT COUNT(*) FROM users").fetchone()
    _codes(folder, "pending_registrations", [("synthetic-tx-marker", 5, None)])
    assert _purge(folder)["complete"] is True
    assert b"synthetic-tx-marker" in _bytes(folder, "accounts.db")
    reader.close()
    account_store.connect(str(folder)).close()
    assert b"synthetic-tx-marker" not in _bytes(folder, "accounts.db")
