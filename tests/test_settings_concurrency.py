"""settings.json is changed by the window and by the sync worker at the same time.

A change that one thread makes must never erase a change from another thread.
"""

from __future__ import annotations

import ast
import gc
import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace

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


@pytest.fixture
def gc_state():
    before = gc.isenabled()
    yield lambda enabled: gc.enable() if enabled else gc.disable()
    gc.enable() if before else gc.disable()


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
@pytest.mark.parametrize("enabled", [True, False])
def test_one_lock_does_not_end_the_pause_of_the_other(settings, gc_state, enabled, window_first):
    """The window holds the store lock while the worker holds the settings lock."""
    gc_state(enabled)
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
    assert gc.isenabled() is enabled


@pytest.mark.parametrize("enabled", [True, False])
def test_pause_restores_the_earlier_state(settings, gc_state, enabled):
    gc_state(enabled)
    config.study_codes()
    assert gc.isenabled() is enabled
    with account_prefs._store_access():
        with config.edit_settings() as payload:
            payload["language"] = "de"
            assert not gc.isenabled()
        config.study_codes()
        assert not gc.isenabled()
    assert gc.isenabled() is enabled


@pytest.mark.parametrize("enabled", [True, False])
def test_pause_restores_the_earlier_state_after_an_error(settings, gc_state, enabled):
    gc_state(enabled)
    with pytest.raises(ZeroDivisionError):
        with account_prefs._store_access():
            with pytest.raises(ValueError):
                with config.edit_settings():
                    raise ValueError
            assert not gc.isenabled()
            1 / 0
    assert gc.isenabled() is enabled


@pytest.mark.parametrize("enabled", [True, False])
def test_many_overlapping_pauses_restore_the_earlier_state(settings, gc_state, enabled):
    gc_state(enabled)
    wrong = []

    def work():
        for _ in range(500):
            with config.pause_collection():
                if gc.isenabled():
                    wrong.append(True)

    for finish in [in_thread(work) for _ in range(4)]:
        finish()
    assert not wrong
    assert gc.isenabled() is enabled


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
    # The threads below can load the saved token. The next test must not see it.
    monkeypatch.setattr(config, "ACCOUNT_TOKEN", "")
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


# --- Removing a study language ------------------------------------------------


@pytest.fixture
def study_page(settings, monkeypatch):
    """The study page without a window. Files and sessions are synthetic."""
    pytest.importorskip("tkinter")
    import dictionary
    import main

    page = object.__new__(main.StudyMasterApp)
    page.sessions = {"nl": "session nl", "de": "session de"}
    page.shown, page.deleted, page.messages, page.downloads = [], [], [], []
    page.guard = SimpleNamespace(show_info=lambda title, text: page.messages.append(title))
    page._build_language_rows = lambda: page.shown.append(config.study_codes())
    page._refresh_status = lambda: None
    page._ensure_dictionary = lambda pairs: page.downloads.extend(pairs) or True
    monkeypatch.setattr(main, "plan_for_language", lambda code: code)
    monkeypatch.setattr(main, "build_study_session", lambda plan: f"new session {plan}")

    def delete(code, _asked_by):
        assert not settings_lock_is_held()
        page.deleted.append(code)

    monkeypatch.setattr(dictionary, "remove_language", delete)
    return page


def settings_lock_is_held():
    """Whether another thread would have to wait for the settings."""
    free = []

    def probe():
        if config._settings_lock.acquire(blocking=False):
            config._settings_lock.release()
            free.append(True)

    in_thread(probe)()
    return not free


def sync_before(monkeypatch, name, languages_from_account):
    """Let the sync worker finish a change just before ``config.<name>`` starts."""
    original = getattr(config, name)

    def after_sync(*args):
        monkeypatch.setattr(config, name, original)
        in_thread(lambda: remote({"study_languages": languages_from_account}))()
        return original(*args)

    monkeypatch.setattr(config, name, after_sync)


def test_remove_language(study_page, settings):
    study_page._remove_language("nl")
    assert read(settings)["study_languages"] == ["de"]
    assert study_page.deleted == ["nl"]
    assert study_page.sessions == {"de": "session de"}
    assert study_page.shown == [["de"]]


def test_last_language_is_kept_when_sync_removes_the_other(study_page, settings, monkeypatch):
    """Tech Lead finding F1."""
    sync_before(monkeypatch, "remove_study_code", ["nl"])
    study_page._remove_language("nl")
    assert read(settings)["study_languages"] == ["nl"]
    assert study_page.deleted == []
    assert study_page.sessions == {"nl": "session nl"}
    assert study_page.shown == [["nl"]]
    assert len(study_page.messages) == 1


def test_language_already_removed_by_sync(study_page, settings, monkeypatch):
    sync_before(monkeypatch, "remove_study_code", ["de", "es"])
    study_page._remove_language("nl")
    assert read(settings)["study_languages"] == ["de", "es"]
    assert study_page.deleted == []
    assert study_page.sessions == {"de": "session de", "es": "new session es"}
    assert study_page.shown == [["de", "es"]]
    assert study_page.messages == []


def test_language_added_again_before_its_files_are_deleted(study_page, settings, monkeypatch):
    remove = config.remove_study_code

    def then_sync(code):
        result = remove(code)
        in_thread(lambda: remote({"study_languages": ["nl", "de"]}))()
        return result

    monkeypatch.setattr(config, "remove_study_code", then_sync)
    study_page._remove_language("nl")
    assert study_page.deleted == []
    assert set(study_page.sessions) == {"nl", "de"}
    assert study_page.shown == [["nl", "de"]]


def test_language_added_again_while_its_files_are_deleted(study_page, settings, monkeypatch):
    import dictionary

    def delete(code, _asked_by):
        study_page.deleted.append(code)
        in_thread(lambda: remote({"study_languages": ["nl", "de"]}))()

    monkeypatch.setattr(dictionary, "remove_language", delete)
    study_page._remove_language("nl")
    assert study_page.downloads == [("nl", "vi")]
    assert set(study_page.sessions) == {"nl", "de"}
    assert study_page.shown == [["nl", "de"]]


def test_window_and_sync_remove_different_languages_at_once(study_page, settings, monkeypatch):
    """Whichever commits first, one language stays and only unused files go."""
    run_overlapping(
        monkeypatch,
        lambda: remote({"study_languages": ["nl"]}),
        lambda: study_page._remove_language("nl"),
    )
    assert read(settings)["study_languages"] == ["nl"]
    assert study_page.deleted == []


def test_real_study_page_shows_what_was_saved(settings, tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import dictionary
    from main import StudyMasterApp

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("No display for Tk.")
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    pack = tmp_path / "dicts" / "nl-en.sqlite3"
    pack.parent.mkdir()
    pack.write_bytes(b"synthetic")
    try:
        page = StudyMasterApp(root)
        page.guard.show_info = lambda *_args: None
        assert set(page.row_buttons) == set(page.sessions) == {"nl", "de"}
        sync_before(monkeypatch, "remove_study_code", ["nl"])
        page._remove_language("nl")
        assert set(page.row_buttons) == set(page.sessions) == {"nl"}
        assert pack.exists()
        config.add_study_code("de")
        page._remove_language("nl")
        assert set(page.row_buttons) == set(page.sessions) == {"de"}
        assert not pack.exists()
    finally:
        root.destroy()


def test_removal_result_says_what_happened(settings):
    assert config.remove_study_code("es") == config.LANGUAGE_NOT_SELECTED
    assert config.remove_study_code(" NL ") == config.LANGUAGE_REMOVED
    before = read(settings)
    assert config.remove_study_code("de") == config.LANGUAGE_IS_LAST
    assert config.remove_study_code("nl") == config.LANGUAGE_NOT_SELECTED
    assert read(settings) == before
    assert config.study_codes() == ["de"]


def test_refused_removal_is_not_sent_to_the_account(settings, monkeypatch):
    sent = []
    monkeypatch.setattr(
        account_prefs, "mark_preferences_dirty", lambda edits: sent.append(edits)
    )
    config.remove_study_code("nl")
    config.remove_study_code("de")
    config.remove_study_code("es")
    assert sent == [{"study_languages": ["de"]}]


# --- Only edit_settings() writes the file ---------------------------------------


def direct_writes(source, owner=False):
    """Lines that use config's ``_write_settings``, also under another name.

    ``owner`` marks config.py, where the function itself and edit_settings() may.
    """
    tree = ast.parse(source)
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    allowed = set()
    if owner:
        for function in functions:
            if function.name == "edit_settings":
                allowed.update(ast.walk(function))
    elif any(function.name == "_write_settings" for function in functions):
        # The module's own function of that name, as in upgrade_v150_v160.py.
        allowed.update(node for node in ast.walk(tree) if isinstance(node, ast.Name))
    return [
        node.lineno
        for node in ast.walk(tree)
        if node not in allowed
        and (
            (isinstance(node, ast.Name) and node.id == "_write_settings")
            or (isinstance(node, ast.Attribute) and node.attr == "_write_settings")
            or (isinstance(node, ast.Constant) and node.value == "_write_settings")
            or (
                isinstance(node, ast.ImportFrom)
                and any(name.name == "_write_settings" for name in node.names)
            )
        )
    ]


def test_app_code_writes_settings_only_through_edit_settings():
    root = Path(__file__).resolve().parents[1]
    files = [root / "main.py", *sorted((root / "app").rglob("*.py"))]
    config_file = root / "app" / "config.py"
    assert config_file in files
    found = {
        str(path.relative_to(root)): lines
        for path in files
        if (lines := direct_writes(path.read_text(encoding="utf-8-sig"), path == config_file))
    }
    assert found == {}


@pytest.mark.parametrize(
    "source",
    [
        "import config\nconfig._write_settings({})",
        "import config as c\ndef save():\n    c._write_settings({})",
        "from config import _write_settings\n_write_settings({})",
        "from config import _write_settings as save\nsave({})",
        "import config\nsave = config._write_settings",
        "import config\ngetattr(config, '_write_settings')({})",
    ],
)
def test_direct_write_is_found(source):
    assert direct_writes(source)


def test_direct_write_in_config_is_found():
    allowed = "def _write_settings(p): ...\ndef edit_settings():\n    _write_settings({})\n"
    assert direct_writes(allowed, owner=True) == []
    assert direct_writes(allowed + "def save():\n    _write_settings({})", owner=True) == [5]
