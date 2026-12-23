"""PR #57 Tech Lead findings F1-F3: the learner's own language and the account document.

Real temporary SQLite on both sides: ``AccountLocalStore`` and ``sync_store``.
Synthetic accounts only.
"""

from __future__ import annotations

import gc
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

import account_prefs
import config
import study_data
import sync_store
from account_local_store import AccountLocalStore
from account_prefs import (
    preferences_conflict,
    preferences_dirty,
    resolve_preferences_conflict,
    sync_preferences_once,
)
from account_sync_client import SyncConflictClientError, SyncOfflineError

FULL = {
    "study_languages": ["de"],
    "reading_level": "B1",
    "native": "vi",
    "activities": {"reading": True, "listening": True, "future_feature": True},
}


class Server:
    """``sync_store`` for one account, with network failures on request."""

    def __init__(self, folder, user_id, values=None):
        self.db = sync_store.connect(str(folder / "server" / "study_sync.db"))
        self.user_id = user_id
        self.puts = []
        self.fail_get = self.fail_put = self.lose_reply = False
        self.during_put = None
        if values is not None:
            self.edit(values)

    def edit(self, values):
        """Another device changes the account."""
        current = sync_store.get_user_preferences(self.db, self.user_id)
        sync_store.put_user_preferences(
            self.db,
            user_id=self.user_id,
            values=values,
            expected_revision=current["revision"],
        )

    @property
    def values(self):
        return sync_store.get_user_preferences(self.db, self.user_id)["values"]

    @property
    def revision(self):
        return sync_store.get_user_preferences(self.db, self.user_id)["revision"]

    def get_preferences(self):
        if self.fail_get:
            raise SyncOfflineError("offline")
        return sync_store.get_user_preferences(self.db, self.user_id)

    def put_preferences(self, *, values, expected_revision):
        if self.fail_put:
            raise SyncOfflineError("offline")
        self.puts.append(json.loads(json.dumps(values)))
        if self.during_put is not None:
            hook, self.during_put = self.during_put, None
            hook()
        try:
            body = sync_store.put_user_preferences(
                self.db,
                user_id=self.user_id,
                values=values,
                expected_revision=expected_revision,
            )
        except sync_store.SyncConflictError as error:
            raise SyncConflictClientError(
                "conflict", status=409, body={"current": error.current}
            ) from error
        if self.lose_reply:
            raise SyncOfflineError("reply lost")
        return body


@pytest.fixture
def pc(tmp_path, monkeypatch):
    (tmp_path / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(config, "SETTINGS_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "READING_LEVEL", "A2")
    config.reload()
    stores = {}

    def open_store(user_id):
        if user_id not in stores:
            stores[user_id] = AccountLocalStore(user_id, data_root=str(tmp_path))
        return stores[user_id]

    monkeypatch.setattr(
        study_data, "active_account_store", lambda: open_store(config.account_user_id())
    )

    class PC:
        folder = tmp_path
        store = staticmethod(open_store)

        @staticmethod
        def restart():
            for store in stores.values():
                store.close()
            stores.clear()
            config.reload()

    yield PC
    PC.restart()


def sign_in(name, user_id):
    config.save_account(name, f"synthetic-{name}", user_id=user_id)


def pending():
    return config._read_settings().get("native_pending")


# --- F1: the choice belongs to the first account that signs in -----------------


def test_f1_choice_does_not_reach_the_next_account_after_logout(pc):
    config.choose_native_before_login("en")
    sign_in("alice", 1)
    config.clear_account()  # before Alice's first preference sync
    sign_in("bob", 2)
    bob = Server(pc.folder, 2, FULL)
    sync_preferences_once(pc.store(2), bob)
    assert (bob.values, bob.revision, bob.puts) == (FULL, 1, [])
    assert config.native_code() == "vi"

    # Alice still gets what she picked.
    config.clear_account()
    sign_in("alice", 1)
    alice = Server(pc.folder, 1, FULL)
    sync_preferences_once(pc.store(1), alice)
    assert alice.values == {**FULL, "native": "en"}
    assert pending() is None


def test_f1_direct_switch_keeps_each_choice_with_its_account(pc):
    config.choose_native_before_login("en")
    sign_in("alice", 1)
    sign_in("bob", 2)  # as account_session.commit_session does
    bob, alice = Server(pc.folder, 2, FULL), Server(pc.folder, 1, FULL)
    config.set_native("vi")
    sync_preferences_once(pc.store(2), bob)
    assert (bob.values, bob.revision) == (FULL, 1)
    sign_in("alice", 1)
    sync_preferences_once(pc.store(1), alice)
    assert alice.values["native"] == "en"


def test_f1_failed_login_keeps_the_choice_for_the_first_success(pc):
    config.choose_native_before_login("en")
    pc.restart()  # wrong password, app closed: nobody signed in
    assert pending() == {"next": "en"}
    sign_in("alice", 1)
    assert pending() == {"1": "en"}


def test_f1_same_account_signs_in_again_before_the_first_sync(pc):
    config.choose_native_before_login("en")
    sign_in("alice", 1)
    config.clear_account()
    config.save_account("alice", "new-token", user_id=1)
    server = Server(pc.folder, 1, FULL)
    sync_preferences_once(pc.store(1), server)
    assert server.values["native"] == "en"


def test_f1_unknown_user_id_is_bound_to_the_session_not_to_the_next_person(pc):
    config.choose_native_before_login("en")
    config.save_account("alice", "synthetic-alice")  # the server gave no id
    assert config.pending_native(0) == ""
    assert "alice" not in json.dumps(pending())

    config.clear_account()
    sign_in("bob", 2)
    assert config.pending_native(2) == ""

    config.clear_account()
    sign_in("alice", 1)
    assert config.pending_native(1) == "en"


def test_f1_id_found_later_for_the_same_token(pc):
    config.choose_native_before_login("en")
    config.save_account("alice@example.test", "same-token")
    config.save_account("alice", "same-token", user_id=1)
    assert pending() == {"1": "en"}


def test_f1_new_name_without_id_does_not_inherit_the_old_id(pc):
    sign_in("alice", 1)
    config.save_account("bob", "synthetic-bob")
    assert config.account_user_id() == 0


# The published v1.6.1 commit. Its own code signs in and out in these tests.
V161 = "5b55dc6bc99fde58c0fb36ebd0f594d54a881fac"
V161_STEP = """
import sys
root, settings, *args = sys.argv[1:]
sys.path.insert(0, root + "/app")
import config
assert not hasattr(config, "pending_native")  # really the old code
config.SETTINGS_FILE = settings
config.reload()
for name, *values in (arg.split(",") for arg in args):
    if name == "sign_in":
        config.save_account(values[0], values[1], user_id=int(values[2]))
    elif name == "log_out":
        config.clear_account()
"""


@pytest.fixture(scope="session")
def v161(tmp_path_factory):
    repo = Path(__file__).resolve().parents[1]
    folder = tmp_path_factory.mktemp("v161")
    archive = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", V161, "app"], capture_output=True
    )
    if archive.returncode:
        pytest.skip("The v1.6.1 commit is not in this clone (git fetch --tags).")
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(folder, filter="data")

    def run(*steps):
        subprocess.run(
            [sys.executable, "-c", V161_STEP, str(folder), config.SETTINGS_FILE, *steps],
            check=True,
            cwd=folder,
            timeout=60,
        )
        config.reload()

    return run


def assert_bob_gets_nothing(pc):
    sign_in("bob", 2)
    assert config.pending_native(2) == ""
    bob = Server(pc.folder, 2, FULL)
    sync_preferences_once(pc.store(2), bob)
    assert (bob.values, bob.revision, bob.puts) == (FULL, 1, [])
    assert config.native_code() == "vi"


def test_f1_rollback_alice_signs_in_and_out_with_v161(pc, v161):
    config.choose_native_before_login("en")
    v161("sign_in,alice,synthetic,1", "log_out")
    assert_bob_gets_nothing(pc)


def test_f1_rollback_and_the_new_version_changes_a_setting_before_bob(pc, v161):
    config.choose_native_before_login("en")
    v161("sign_in,alice,synthetic,1", "log_out")
    config.set_activity_enabled("listening", True)
    config.set_native("en")  # a guest's own choice stays on this PC
    assert_bob_gets_nothing(pc)


@pytest.mark.parametrize("logout", [True, False])
def test_f1_rollback_alice_is_still_signed_in_after_the_upgrade(pc, v161, logout):
    config.choose_native_before_login("en")
    v161("sign_in,alice,synthetic,1")
    if logout:
        config.clear_account()
    assert_bob_gets_nothing(pc)


def test_f1_rollback_keeps_a_choice_that_already_has_an_owner(pc, v161):
    config.choose_native_before_login("en")
    sign_in("alice", 1)
    v161("log_out", "sign_in,bob,synthetic,2", "log_out")
    assert_bob_gets_nothing(pc)
    config.clear_account()
    sign_in("alice", 1)
    alice = Server(pc.folder, 1, FULL)
    sync_preferences_once(pc.store(1), alice)
    assert alice.values == {**FULL, "native": "en"}


def test_f1_any_rewrite_by_an_older_version_drops_an_unowned_choice(pc):
    config.choose_native_before_login("en")
    path = pc.folder / "settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    assert settings["native_pending"] == {"next": "en"}
    with open(path, "w", encoding="utf-8") as file:  # as v1.6.1 writes it
        json.dump(settings, file, ensure_ascii=False, indent=2)
    assert_bob_gets_nothing(pc)


def test_f1_a_choice_made_after_the_rollback_counts(pc, v161):
    config.choose_native_before_login("en")
    v161("sign_in,alice,synthetic,1", "log_out")
    config.choose_native_before_login("en")
    sign_in("bob", 2)
    assert pending() == {"2": "en"}


# --- Several accounts whose id the server has not given yet ------------------


def test_unknown_ids_keep_one_choice_per_account(pc):
    people = {"alice": ("en", 1), "bob": ("vi", 2), "carol": ("en", 3)}
    for name, (language, _) in people.items():
        config.choose_native_before_login(language)
        config.save_account(name, f"first-{name}")
        config.clear_account()
    pc.restart()
    for name in people:
        assert name not in json.dumps(pending())
    for name, (language, user_id) in people.items():
        config.save_account(name, f"second-{name}", user_id=user_id)
        assert config.pending_native(user_id) == language
        config.clear_account()
    assert pending() == {"1": "en", "2": "vi", "3": "en"}


def test_unknown_ids_reach_each_account_on_the_server(pc):
    for name, language in (("alice", "en"), ("bob", "vi")):
        config.choose_native_before_login(language)
        config.save_account(name, f"first-{name}")
        config.clear_account()
    english = {**FULL, "native": "en"}
    for name, user_id, before, after in (("alice", 1, FULL, english), ("bob", 2, english, FULL)):
        sign_in(name, user_id)
        server = Server(pc.folder, user_id, before)
        sync_preferences_once(pc.store(user_id), server)
        assert (server.values, server.revision) == (after, 2)
        config.clear_account()
    assert pending() is None


def test_unknown_id_newer_choice_replaces_only_the_same_account(pc):
    for name, language in (("alice", "en"), ("bob", "en"), ("alice", "vi")):
        config.choose_native_before_login(language)
        config.save_account(name, f"synthetic-{name}")
        config.clear_account()
    sign_in("bob", 2)
    config.clear_account()
    sign_in("alice", 1)
    assert pending() == {"2": "en", "1": "vi"}


def test_unknown_id_stranger_gets_none_of_the_waiting_choices(pc):
    for name in ("alice", "bob"):
        config.choose_native_before_login("en")
        config.save_account(name, f"synthetic-{name}")
        config.clear_account()
    sign_in("carol", 3)
    assert config.pending_native(3) == ""


def test_guest_choice_stays_on_this_pc(pc):
    config.save_language_choices("en", ["nl"])
    config.set_native("en")
    sign_in("alice", 1)
    server = Server(pc.folder, 1, FULL)
    sync_preferences_once(pc.store(1), server)
    assert (server.values, server.revision) == (FULL, 1)


# --- F2: a pending choice and edits that are already waiting --------------------


def dirty_then_pick_english(pc, server):
    """Alice edits offline, signs out, picks English, and signs in again."""
    sign_in("alice", 1)
    sync_preferences_once(pc.store(1), server)
    config.set_study_codes(["de", "fr"])
    assert preferences_dirty(pc.store(1))
    config.clear_account()
    config.choose_native_before_login("en")
    sign_in("alice", 1)


def test_f2_choice_joins_waiting_edits(pc):
    server = Server(pc.folder, 1, FULL)
    dirty_then_pick_english(pc, server)
    sync_preferences_once(pc.store(1), server)
    sync_preferences_once(pc.store(1), server)
    assert config.native_code() == "en"
    assert server.values == {**FULL, "native": "en", "study_languages": ["de", "fr"]}
    assert server.revision == 2  # one upload, on the original base
    assert not preferences_dirty(pc.store(1))


def test_f2_divergent_account_becomes_a_conflict_with_the_choice_in_it(pc):
    server = Server(pc.folder, 1, FULL)
    dirty_then_pick_english(pc, server)
    server.edit({"study_languages": ["it"]})
    before = server.values
    for _ in range(3):
        sync_preferences_once(pc.store(1), server)
    store = pc.store(1)
    prefs = store.get_preferences()
    assert preferences_conflict(store)
    assert (server.values, server.revision, server.puts) == (before, 2, [])
    assert prefs["_prefs_base_revision"] == 1
    assert (prefs["native"], prefs["study_languages"]) == ("en", ["de", "fr"])

    resolve_preferences_conflict(store, server, keep="local")
    assert server.values == {**FULL, "native": "en", "study_languages": ["de", "fr"]}
    assert not preferences_conflict(store)


def test_f2_keep_server_wins_over_a_choice_shown_in_the_conflict(pc):
    server = Server(pc.folder, 1, FULL)
    dirty_then_pick_english(pc, server)
    server.edit({"study_languages": ["it"]})
    sync_preferences_once(pc.store(1), server)
    resolve_preferences_conflict(pc.store(1), server, keep="server")
    sync_preferences_once(pc.store(1), server)
    assert (server.revision, server.puts) == (2, [])
    assert config.native_code() == "vi"
    assert not preferences_dirty(pc.store(1))


def test_f2_choice_made_during_a_conflict_does_not_bypass_it(pc):
    server = Server(pc.folder, 1, FULL)
    sign_in("alice", 1)
    sync_preferences_once(pc.store(1), server)
    config.set_study_codes(["fr"])
    server.edit({"study_languages": ["it"]})
    sync_preferences_once(pc.store(1), server)
    assert preferences_conflict(pc.store(1))
    config.clear_account()
    config.choose_native_before_login("en")
    sign_in("alice", 1)
    sync_preferences_once(pc.store(1), server)
    assert preferences_conflict(pc.store(1))
    assert server.puts == []
    assert pc.store(1).get_preferences()["native"] == "en"


@pytest.mark.parametrize("waiting_edits", [True, False])
@pytest.mark.parametrize("failure", ["fail_get", "fail_put", "lose_reply"])
def test_f2_choice_survives_a_failed_sync_and_a_restart(pc, waiting_edits, failure):
    server = Server(pc.folder, 1, FULL)
    if waiting_edits:
        dirty_then_pick_english(pc, server)
    else:
        config.choose_native_before_login("en")
        sign_in("alice", 1)
    setattr(server, failure, True)
    for _ in range(2):
        with pytest.raises(SyncOfflineError):
            sync_preferences_once(pc.store(1), server)
        # Held in at least one safe place, for this account only.
        assert config.pending_native(1) == "en" or (
            preferences_dirty(pc.store(1))
            and pc.store(1).get_preferences()["native"] == "en"
        )
        pc.restart()
        if failure == "lose_reply":
            break
    setattr(server, failure, False)
    sync_preferences_once(pc.store(1), server)
    expected = {**FULL, "native": "en"}
    if waiting_edits:
        expected["study_languages"] = ["de", "fr"]
    assert (server.values, server.revision) == (expected, 2)
    assert config.native_code() == "en"
    assert not preferences_dirty(pc.store(1))
    assert not preferences_conflict(pc.store(1))
    assert pending() is None


def test_f2_interrupted_while_saving_the_choice(pc, monkeypatch):
    server = Server(pc.folder, 1, FULL)
    dirty_then_pick_english(pc, server)
    store = pc.store(1)
    write = store.set_preference

    def stop_at_native(key, value):
        if key == "native":
            raise OSError("disk full")
        write(key, value)

    monkeypatch.setattr(store, "set_preference", stop_at_native)
    with pytest.raises(OSError):
        sync_preferences_once(store, server)
    assert config.pending_native(1) == "en"
    pc.restart()
    sync_preferences_once(pc.store(1), server)
    assert server.values == {**FULL, "native": "en", "study_languages": ["de", "fr"]}


def test_other_device_wins_the_race_after_our_get(pc):
    server = Server(pc.folder, 1, FULL)
    config.choose_native_before_login("en")
    sign_in("alice", 1)
    server.during_put = lambda: server.edit({"reading_level": "C1"})
    sync_preferences_once(pc.store(1), server)
    assert preferences_conflict(pc.store(1))
    assert server.values == {**FULL, "reading_level": "C1"}
    assert pc.store(1).get_preferences()["native"] == "en"


def test_change_made_during_an_upload_is_not_lost(pc):
    server = Server(pc.folder, 1, FULL)
    sign_in("alice", 1)
    sync_preferences_once(pc.store(1), server)
    config.set_native("en")
    server.during_put = lambda: config.set_activity_enabled("listening", False)
    sync_preferences_once(pc.store(1), server)
    assert preferences_dirty(pc.store(1))
    sync_preferences_once(pc.store(1), server)
    assert server.puts[-1] == {"activities": {**FULL["activities"], "listening": False}}
    assert server.values["native"] == "en"
    assert not config.activity_enabled("listening")


# --- F3: only what was edited is sent ------------------------------------------


@pytest.mark.parametrize(
    "document",
    [
        {"native": "vi"},
        {"study_languages": ["de"]},
        {"activities": {"future_feature": False}},
        FULL,
    ],
)
@pytest.mark.parametrize("how", ["settings", "sign-in"])
def test_f3_native_edit_leaves_the_rest_of_the_document_alone(pc, document, how):
    # Leftovers of a guest or another account on this PC.
    config.save_language_choices("vi", ["es", "it"])
    config.set_activity_enabled("listening", True)
    server = Server(pc.folder, 1, document)
    if how == "sign-in":
        config.choose_native_before_login("en")
        sign_in("alice", 1)
    else:
        sign_in("alice", 1)
        sync_preferences_once(pc.store(1), server)
        config.set_native("en")
    sync_preferences_once(pc.store(1), server)
    assert server.puts == [{"native": "en"}]
    assert server.values == {**document, "native": "en"}


def test_f3_settings_change_before_the_first_sync_is_not_a_conflict(pc):
    server = Server(pc.folder, 1, FULL)
    sign_in("alice", 1)
    config.set_native("en")
    sync_preferences_once(pc.store(1), server)
    assert server.values == {**FULL, "native": "en"}
    assert not preferences_conflict(pc.store(1))


def test_f3_new_account_gets_neutral_defaults_and_the_choice(pc):
    config.save_language_choices("vi", ["es", "it"])
    config.choose_native_before_login("en")
    sign_in("alice", 1)
    server = Server(pc.folder, 1)
    server.fail_put = True
    with pytest.raises(SyncOfflineError):
        sync_preferences_once(pc.store(1), server)
    server.fail_put = False
    sync_preferences_once(pc.store(1), server)
    assert server.revision == 1
    assert server.values == {
        "study_languages": ["nl"],
        "reading_level": "A2",
        "native": "en",
        "activities": {"reading": True, "listening": False},
    }


@pytest.mark.parametrize(
    "edit, sent",
    [
        (lambda: config.set_study_codes(["de", "nl"]), {"study_languages": ["de", "nl"]}),
        (
            lambda: config.set_activity_enabled("reading", False),
            {"activities": {**FULL["activities"], "reading": False}},
        ),
    ],
)
def test_f3_other_edits_are_still_sent_alone(pc, edit, sent):
    server = Server(pc.folder, 1, FULL)
    sign_in("alice", 1)
    sync_preferences_once(pc.store(1), server)
    edit()
    sync_preferences_once(pc.store(1), server)
    assert server.puts == [sent]
    assert server.values == {**FULL, **sent}


def test_nothing_is_uploaded_when_nothing_differs(pc):
    server = Server(pc.folder, 1, FULL)
    config.choose_native_before_login("vi")
    sign_in("alice", 1)
    for _ in range(3):
        sync_preferences_once(pc.store(1), server)
    config.set_native("en")
    config.set_native("vi")
    sync_preferences_once(pc.store(1), server)
    assert (server.revision, server.puts) == (1, [])
    assert not preferences_dirty(pc.store(1))
    assert pending() is None


# --- Stores written by v1.6.1 ---------------------------------------------------


def test_edits_from_an_older_version_are_all_sent(pc):
    """v1.6.1 writes whole values and no list of edits, or leaves a stale list."""
    server = Server(pc.folder, 1, FULL)
    sign_in("alice", 1)
    store = pc.store(1)
    sync_preferences_once(store, server)
    config.set_native("en")  # this version: the list says "native"
    store.set_preference("study_languages", ["fr"])  # v1.6.1 on the same base
    sync_preferences_once(store, server)
    assert server.values == {**FULL, "native": "en", "study_languages": ["fr"]}

    store.set_preference(account_prefs._EDITS_KEY, {"base": 1, "edits": {}, "values": {}})
    store.set_preference("reading_level", "B2")
    store.set_preference("_prefs_dirty", True)
    sync_preferences_once(store, server)
    assert server.values["reading_level"] == "B2"
    assert server.values["activities"] == FULL["activities"]


# --- The window and the sync worker share a lock -----------------------------

FREEZE = """
import gc, sys, threading, time
import tkinter as tk
from tkinter import font

try:
    root = tk.Tk()
except tk.TclError:
    sys.exit(77)
folder, app = sys.argv[1:]
sys.path.insert(0, app)
import account_prefs, config, study_data
from account_local_store import AccountLocalStore

config.SETTINGS_FILE = folder + "/settings.json"
config.data_dir = lambda: folder
config.reload()
config.save_account("alice", "synthetic", user_id=1)
store = AccountLocalStore(1, data_root=folder)
study_data.active_account_store = lambda: store

class Client:
    def get_preferences(self):
        return {"values": {"native": "vi"}, "revision": 1}
    def put_preferences(self, *, values, expected_revision):
        return {"values": values, "revision": 2}

account_prefs.sync_preferences_once(store, Client())
holding, done = threading.Event(), threading.Event()
read = store.get_preferences

def slow_read():
    if threading.current_thread() is worker and not holding.is_set():
        holding.set()
        time.sleep(0.5)  # the window thread starts waiting for the lock
        gc.set_threshold(1, 1, 1)  # a collection is due now
        [[] for _ in range(50)]
    return read()

def work():
    account_prefs.sync_preferences_once(store, Client())
    done.set()

def click():
    closed = [font.Font(root=root, size=9)]  # left by a closed window
    closed.append(closed)
    del closed
    worker.start()
    holding.wait()
    config.set_native("en")
    finish()

def finish():
    root.destroy() if done.is_set() else root.after(20, finish)

store.get_preferences = slow_read
worker = threading.Thread(target=work, daemon=True)
gc.collect()
gc.set_threshold(1000000)
root.after(10, click)
root.mainloop()
assert read()["native"] == "en"
"""


def test_language_change_during_sync_does_not_freeze_the_window(tmp_path):
    app = Path(__file__).resolve().parents[1] / "app"
    # Without the pause this never ends, so the timeout is the failure.
    result = subprocess.run(
        [sys.executable, "-c", FREEZE, str(tmp_path), str(app)], cwd=tmp_path, timeout=30
    )
    if result.returncode == 77:
        pytest.skip("No display for Tk.")
    assert result.returncode == 0


def test_garbage_collection_resumes_after_the_lock(pc):
    assert gc.isenabled()
    with pytest.raises(ValueError):
        with account_prefs._store_access():
            with account_prefs._store_access():
                assert not gc.isenabled()
            assert not gc.isenabled()
            raise ValueError
    assert gc.isenabled()
