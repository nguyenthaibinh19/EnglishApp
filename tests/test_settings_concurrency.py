"""settings.json is changed by the window and by the sync worker at the same time.

A change that one thread makes must never erase a change from another thread.
"""

from __future__ import annotations

import gc
import json
import os
import threading

import pytest

import account_prefs
import app_environment
import config
import voice_prefs
from account_local_store import AccountLocalStore

WAIT = 10  # seconds; only reached when something is wrong


@pytest.fixture
def settings(tmp_path, monkeypatch):
    # Tk objects left by other tests would make the threads below wait for this one.
    gc.collect()
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    path = tmp_path / "settings.json"
    monkeypatch.setattr(config, "SETTINGS_FILE", str(path))
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "READING_LEVEL", "A2")
    # Restored afterwards, because these tests sign in.
    monkeypatch.setattr(config, "ACCOUNT_TOKEN", "")
    # The tests that need an account store pass it themselves.
    monkeypatch.setattr(account_prefs, "mark_preferences_dirty", lambda **_: False)
    config.save_account("alice", "synthetic-alice", user_id=1)
    config.save_language_choices("vi", ["nl", "de"])
    config.clear_pending_native(1, "vi")
    return path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def in_thread(action):
    """Start ``action``. The returned function waits for it and raises its error."""
    errors = []

    def run():
        try:
            action()
        except BaseException as error:  # noqa: BLE001 - reported by finish()
            errors.append(error)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    def finish():
        thread.join(WAIT)
        assert not thread.is_alive(), "deadlock"
        if errors:
            raise errors[0]

    return finish


def remote(values):
    account_prefs.apply_preferences_to_settings(values, from_remote=True)


# name: (change, what must be in the file afterwards)
CHANGES = {
    "sign_in": (
        lambda: config.save_account("bob", "synthetic-bob", user_id=2),
        lambda data: data["account_username"] == "bob" and data["account_user_id"] == 2,
    ),
    "sign_out": (
        config.clear_account,
        lambda data: "account_token" not in data and "account_username" not in data,
    ),
    "study_language": (
        lambda: config.set_language("de"),
        lambda data: data["language"] == "de",
    ),
    "study_languages": (
        lambda: config.set_study_codes(["nl", "es"]),
        lambda data: data["study_languages"] == ["nl", "es"],
    ),
    "add_language": (
        lambda: config.add_study_code("fr"),
        lambda data: "fr" in data["study_languages"],
    ),
    "remove_language": (
        lambda: config.remove_study_code("de"),
        lambda data: "de" not in data["study_languages"],
    ),
    "first_setup": (
        lambda: config.save_language_choices("en", ["nl", "es"]),
        lambda data: data["native"] == "en" and data["study_languages"] == ["nl", "es"],
    ),
    "own_language": (
        lambda: config.set_native("en"),
        lambda data: data["native"] == "en" and data["native_pending"]["1"] == "en",
    ),
    "own_language_before_sign_in": (
        lambda: config.choose_native_before_login("en"),
        lambda data: data["native"] == "en",
    ),
    "activity": (
        lambda: config.set_activity_enabled("listening", True),
        lambda data: data["activities"]["listening"] is True,
    ),
    "own_language_from_account": (
        lambda: remote({"native": "en"}),
        lambda data: data["native"] == "en",
    ),
}


def pause_first_write(monkeypatch):
    """Hold the first writer just before its file becomes visible.

    Returns (writer is waiting, let it go on).
    """
    waiting, go_on = threading.Event(), threading.Event()
    replace = os.replace

    def slow_replace(source, target):
        if not waiting.is_set():
            waiting.set()
            go_on.wait(WAIT)
        replace(source, target)

    monkeypatch.setattr(config.os, "replace", slow_replace)
    return waiting, go_on


def run_overlapping(monkeypatch, first, second):
    waiting, go_on = pause_first_write(monkeypatch)
    finish_first = in_thread(first)
    assert waiting.wait(WAIT)
    done = threading.Event()
    finish_second = in_thread(lambda: (second(), done.set()))
    # Without protection the second change is complete here and is then overwritten.
    done.wait(0.3)
    go_on.set()
    finish_first()
    finish_second()


@pytest.mark.parametrize("voice_first", [False, True])
@pytest.mark.parametrize("name", CHANGES)
def test_overlapping_changes_are_both_kept(settings, monkeypatch, name, voice_first):
    change, is_saved = CHANGES[name]

    def choose_voice():
        voice_prefs.set_selected_voice_name("nl", "Synthetic voice")

    pair = (choose_voice, change) if voice_first else (change, choose_voice)
    run_overlapping(monkeypatch, *pair)
    data = read(settings)
    assert is_saved(data)
    assert data["device_voices"] == {"nl": "Synthetic voice"}


def test_language_added_here_and_on_another_device_are_both_kept(settings, monkeypatch):
    run_overlapping(
        monkeypatch,
        lambda: remote({"study_languages": ["nl", "de", "es"]}),
        lambda: config.add_study_code("fr"),
    )
    assert read(settings)["study_languages"] == ["nl", "de", "es", "fr"]


def test_forgetting_an_uploaded_choice_keeps_other_changes(settings, monkeypatch):
    config.set_native("en")
    run_overlapping(
        monkeypatch,
        lambda: config.clear_pending_native(1, "en"),
        lambda: config.set_language("de"),
    )
    data = read(settings)
    assert data["language"] == "de"
    assert "native_pending" not in data


def test_sign_out_wins_over_a_reload_that_started_earlier(settings, monkeypatch):
    has_read, go_on = threading.Event(), threading.Event()
    compatible = app_environment.settings_token_compatible

    def slow(*args):
        result = compatible(*args)
        if not has_read.is_set():
            has_read.set()
            go_on.wait(WAIT)
        return result

    monkeypatch.setattr(app_environment, "settings_token_compatible", slow)
    finish_reload = in_thread(config.reload)
    assert has_read.wait(WAIT)
    signed_out = threading.Event()
    finish_sign_out = in_thread(lambda: (config.clear_account(), signed_out.set()))
    signed_out.wait(0.3)
    go_on.set()
    finish_reload()
    finish_sign_out()
    assert config.account_token() == ""


def test_unreadable_file_is_not_replaced_by_an_almost_empty_one(settings, monkeypatch):
    before = settings.read_bytes()

    def locked(path, mode="r", **kwargs):
        if "r" in mode:
            raise PermissionError(13, "used by another program", path)
        return open(path, mode, **kwargs)

    monkeypatch.setattr(config, "open", locked, raising=False)
    with pytest.raises(PermissionError):
        config.set_language("de")
    assert settings.read_bytes() == before
    assert config.native_code() == "vi"  # reading still falls back to the defaults


def test_damaged_file_can_still_be_replaced(settings):
    settings.write_text("{ damaged", encoding="utf-8")
    config.set_language("de")
    assert read(settings) == {"language": "de"}


def test_failed_change_writes_nothing_and_does_not_block_the_next(settings):
    before = settings.read_bytes()
    with pytest.raises(ZeroDivisionError):
        with config.edit_settings() as payload:
            payload["language"] = "es"
            1 / 0
    assert settings.read_bytes() == before
    in_thread(lambda: config.set_language("de"))()
    assert read(settings)["language"] == "de"


def test_window_and_worker_do_not_wait_for_each_other_in_garbage_collection(settings):
    """A Tk font destroyed in the worker waits for the window thread.

    That thread must not be waiting for the settings at that moment. ``Leftover`` stands
    in for the font: it waits until the main thread has read the settings.
    """
    was_read = threading.Event()
    stuck = []

    class Leftover:
        def __init__(self):
            self.cycle = self

        def __del__(self):
            if not was_read.wait(2):
                stuck.append(True)

    changing, go_on = threading.Event(), threading.Event()

    def change():
        with config.edit_settings() as payload:
            Leftover()
            changing.set()
            go_on.wait(WAIT)
            for _ in range(20):  # enough new objects for several collections
                [[] for _ in range(5000)]
            payload["language"] = "de"

    finish = in_thread(change)
    assert changing.wait(WAIT)
    go_on.set()
    assert config.active_code() == "de"
    was_read.set()
    finish()
    assert not stuck
    assert gc.isenabled()


@pytest.mark.parametrize("window_first", [False, True])
def test_one_lock_does_not_end_the_pause_of_the_other(settings, window_first):
    """The window holds the store lock while the worker holds the settings lock."""
    entered, left = threading.Event(), threading.Event()
    paused = []

    def worker():
        with config.edit_settings():
            entered.set()
            assert left.wait(WAIT)
            paused.append(not gc.isenabled())

    if window_first:
        with account_prefs._store_access():
            finish = in_thread(worker)
            assert entered.wait(WAIT)
    else:
        finish = in_thread(worker)
        assert entered.wait(WAIT)
        with account_prefs._store_access():
            pass
    left.set()
    finish()
    assert paused == [True]
    assert gc.isenabled()


def test_many_changes_from_two_threads(settings):
    """The Windows stress run: no write error, no lost change, no half-read file."""

    def voices():
        for number in range(150):
            voice_prefs.set_selected_voice_name("nl", f"voice {number}")
            assert voice_prefs.selected_voice_name("nl") == f"voice {number}"

    def activities():
        for number in range(150):
            config.set_activity_enabled("listening", number % 2 == 0)
            assert config.activity_enabled("listening") is (number % 2 == 0)
            assert config.account_user_id() == 1

    for finish in [in_thread(voices), in_thread(activities)]:
        finish()
    data = read(settings)
    assert data["device_voices"] == {"nl": "voice 149"}
    assert data["activities"] == {"listening": False}
    assert settings.read_bytes().endswith(b"\n")  # rollback detection needs it


def test_learner_and_sync_do_not_block_each_other(settings, tmp_path, monkeypatch):
    """The sync worker holds the store lock when it changes the settings."""
    monkeypatch.undo()
    monkeypatch.setattr(config, "SETTINGS_FILE", str(settings))
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "READING_LEVEL", "A2")
    store = AccountLocalStore(1, data_root=str(tmp_path))
    monkeypatch.setattr("study_data.is_signed_in", lambda: True)
    monkeypatch.setattr("study_data.active_account_store", lambda: store)

    class Server:
        values, revision = {}, 0

        def get_preferences(self):
            return {"values": dict(self.values), "revision": self.revision}

        def put_preferences(self, *, values, expected_revision):
            self.values, self.revision = {**self.values, **values}, expected_revision + 1
            return self.get_preferences()

    server = Server()

    def sync():
        for _ in range(40):
            account_prefs.sync_preferences_once(store, server)

    def learner():
        for number in range(40):
            config.set_native("en" if number % 2 else "vi")
            config.set_activity_enabled("listening", bool(number % 2))

    try:
        for finish in [in_thread(sync), in_thread(learner)]:
            finish()
        account_prefs.sync_preferences_once(store, server)
        assert server.values["native"] == read(settings)["native"] == "en"
        assert server.values["activities"]["listening"] is True
        assert read(settings)["activities"]["listening"] is True
    finally:
        store.close()
