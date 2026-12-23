"""A file that cannot be used for a moment must not end account sync."""

from __future__ import annotations

import errno
import gc
import json
import sqlite3
import time

import pytest

import account_prefs
import account_session
import account_sync_engine
import config
from account_local_store import STATUS_CONFLICT, STATUS_PENDING, STATUS_SYNCED, STATUS_UNAVAILABLE
from account_local_store import AccountLocalStore
from account_sync_engine import AccountSyncEngine, is_file_error
from vocab_identity import new_vocab_id

TOKEN = "synthetic-token-alice"


class Server:
    """Accepts everything and records what it received."""

    def __init__(self):
        self.syncs = 0
        self.words = []
        self.values = {"native": "en", "study_languages": ["nl", "de"], "activities": {}}

    def vocabulary_changes(self, **_kwargs):
        self.syncs += 1
        return {"changes": [], "next_cursor": 0, "has_more": False}

    def put_vocabulary(self, body):
        self.words.append(body["vocab_id"])
        known = ("language_code", "vocab_id", "revision", "expected_revision", "deleted")
        payload = body.get("payload") or {k: v for k, v in body.items() if k not in known}
        return {
            "language_code": body["language_code"],
            "vocab_id": body["vocab_id"],
            "revision": 1,
            "deleted": False,
            "payload": payload,
        }

    def progress_changes(self, **_kwargs):
        return {"changes": [], "next_cursor": 0, "has_more": False}

    def get_preferences(self):
        return {"values": dict(self.values), "revision": 1}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    # Tk fonts left by earlier test files must end here. The app's window sees to that
    # (tk_lifetime), but no window runs here, and in the worker they would block it.
    gc.collect()
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(config, "ACCOUNT_TOKEN", "")
    config.save_account("alice", TOKEN, user_id=1)
    config.save_language_choices("vi", ["nl"])
    config.clear_pending_native(1, "vi")
    store = AccountLocalStore(1, data_root=str(tmp_path))
    engine = AccountSyncEngine(store, Server(), poll_seconds=0.05)
    engine._file_retry_seconds = 0.02
    yield engine
    engine.stop()


@pytest.fixture
def files(monkeypatch):
    """``files.broken = error`` makes every write of settings.json fail with it."""

    class Files:
        broken = None
        attempts = 0

    replace = config.os.replace

    def failing(source, target):
        if str(target).endswith("settings.json") and Files.broken is not None:
            Files.attempts += 1
            raise Files.broken
        return replace(source, target)

    monkeypatch.setattr(config.os, "replace", failing)
    return Files


def wait_until(condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


IN_USE = PermissionError(errno.EACCES, "Access is denied", "settings.json")


@pytest.mark.parametrize(
    "error", [IN_USE, OSError(errno.ENOSPC, "No space left"), BlockingIOError(errno.EAGAIN, "busy")]
)
def test_sync_continues_by_itself_after_a_file_error(setup, files, error):
    files.broken = error
    setup.start()
    wait_until(lambda: files.attempts >= 4)
    assert setup._thread.is_alive()
    assert setup.status().status != STATUS_SYNCED
    files.broken = None
    wait_until(lambda: setup.status().status == STATUS_SYNCED)
    assert config.study_codes() == ["nl", "de"]
    assert config.native_code() == "en"


def test_never_says_synced_while_the_file_fails(setup, files, monkeypatch):
    monkeypatch.setattr(account_session, "is_signed_in", lambda: True)
    monkeypatch.setattr(account_sync_engine, "_active_engine", setup)
    seen = []
    setup.on_status = lambda snapshot: seen.append(snapshot.status)
    files.broken = IN_USE
    setup.start()
    wait_until(lambda: len(seen) >= 4)
    # The store has nothing pending, so on its own it would say that all is saved.
    assert setup.store.status().status == STATUS_SYNCED
    assert seen[:4] == [STATUS_PENDING, STATUS_PENDING, STATUS_UNAVAILABLE, STATUS_UNAVAILABLE]
    label, _detail = account_session.describe_cloud_sync()
    assert account_session.friendly_sync(label).short == config.ui("Chưa đồng bộ", "Not synced")


def test_waits_longer_after_each_failure_and_local_edits_do_not_shorten_it(setup, monkeypatch):
    waits = []

    class Stop:
        def is_set(self):
            return len(waits) >= 10

        def set(self):
            pass

        def wait(self, timeout):
            setup.notify()  # a local edit while the file still fails
            waits.append(timeout)

    def fail():
        raise IN_USE

    monkeypatch.setattr(setup, "sync_once", fail)
    setup._file_retry_seconds = 1.0
    setup._stop = Stop()
    setup._run()
    for index, wait in enumerate(waits):
        planned = min(2.0**index, 60.0)
        assert planned <= wait <= planned * 1.25


def test_pending_words_stay_and_are_sent_once(setup):
    word = new_vocab_id()
    setup.store.upsert_vocabulary(language_code="nl", vocab_id=word, payload={"word": "fiets"})
    accept = setup.client.put_vocabulary

    def fail(_body):
        raise IN_USE

    setup.client.put_vocabulary = fail
    setup.start()
    wait_until(lambda: setup._file_failures >= 2)
    assert setup.store.status().pending_vocab == 1
    setup.client.put_vocabulary = accept
    wait_until(lambda: setup.status().status == STATUS_SYNCED)
    assert setup.client.words == [word]


def test_an_open_conflict_stays_visible(setup):
    setup.store.set_preference("_prefs_conflict", True)
    setup.store.set_preference("_prefs_dirty", True)

    def fail():
        raise IN_USE

    setup.sync_once = fail
    setup.start()
    wait_until(lambda: setup._file_failures >= 4)
    assert setup.status().status == STATUS_CONFLICT
    assert setup.store.get_preferences()["_prefs_conflict"] is True


def test_stop_does_not_wait_for_the_next_try(setup, files):
    files.broken = IN_USE
    setup._file_retry_seconds = 60.0
    setup.start()
    wait_until(lambda: setup._file_failures == 1)
    started = time.monotonic()
    setup.stop()
    assert time.monotonic() - started < 2
    assert not setup._thread.is_alive()


def test_a_sign_out_during_the_failure_is_final(setup, files, tmp_path):
    files.broken = IN_USE
    setup.start()
    wait_until(lambda: files.attempts >= 2)
    setup.stop()
    files.broken = None
    config.clear_account()
    time.sleep(0.2)
    assert config.account_token() == ""
    assert "account_token" not in json.loads((tmp_path / "settings.json").read_text("utf-8"))


def test_an_unreadable_file_does_not_sign_the_learner_out(setup, monkeypatch):
    load = config._load_settings

    def fail(*_args):
        raise IN_USE

    monkeypatch.setattr(config, "_load_settings", fail)
    with pytest.raises(PermissionError):
        config.reload(must_read=True)
    assert config.account_token() == TOKEN
    monkeypatch.setattr(config, "_load_settings", load)


def test_an_activity_that_could_not_be_saved_is_an_error(setup, files):
    files.broken = IN_USE
    with pytest.raises(PermissionError):
        account_prefs.apply_preferences_to_settings({"activities": {"reading": False}})


@pytest.mark.parametrize("error", [TypeError("bug"), sqlite3.OperationalError("no such table: x")])
def test_programming_errors_are_not_hidden(setup, error):
    def fail():
        raise error

    setup.sync_once = fail
    with pytest.raises(type(error)):
        setup._run()


def test_a_locked_database_is_a_file_error(tmp_path):
    path = str(tmp_path / "locked.db")
    first, second = sqlite3.connect(path, timeout=0), sqlite3.connect(path, timeout=0)
    first.execute("CREATE TABLE words (id)")
    first.execute("BEGIN EXCLUSIVE")
    with pytest.raises(sqlite3.OperationalError) as locked:
        second.execute("INSERT INTO words VALUES (1)")
    first.close()
    with pytest.raises(sqlite3.OperationalError) as fault:
        second.execute("SELECT * FROM missing")
    second.close()
    assert is_file_error(locked.value)
    assert not is_file_error(fault.value)


def test_the_log_has_no_account_data(setup, files, capsys):
    files.broken = PermissionError(errno.EACCES, TOKEN, "C:/Users/Alice/settings.json")
    setup.start()
    wait_until(lambda: files.attempts >= 3)
    setup.stop()
    text = "".join(capsys.readouterr())
    assert text.count("[AccountSync]") == 1
    assert TOKEN not in text and "Alice" not in text
