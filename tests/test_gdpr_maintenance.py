"""Clean-up of expired rows and explicit secure deletion. Synthetic data only."""

from __future__ import annotations

import importlib.util
import io
import json
import sqlite3
import sys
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
    real_connect = account_store.connect

    class Dying:
        def __init__(self, connection):
            self._connection = connection

        def __getattr__(self, name):
            return getattr(self._connection, name)

        def commit(self):
            raise KeyboardInterrupt

    opened = []

    def connect(folder_name=None):
        opened.append(1)
        connection = real_connect(folder_name)
        return Dying(connection) if len(opened) == 2 else connection

    monkeypatch.setattr(account_store, "connect", connect)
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


def test_request_log_drops_the_query_string(capsys):
    handler = account_server.Handler.__new__(account_server.Handler)
    handler.client_address = ("127.0.0.1", 1)
    handler.log_message('"%s" %s %s', "GET /x?email=someone@example.test&a=b HTTP/1.1", "200", "-")
    assert capsys.readouterr().err == '127.0.0.1 - "GET /x?[removed] HTTP/1.1" 200 -\n'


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
