"""PR #57 Tech Lead findings F1-F3: the learner's own language and the account document.

Real temporary SQLite on both sides: ``AccountLocalStore`` and ``sync_store``.
Synthetic accounts only.
"""

from __future__ import annotations

import json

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


@pytest.mark.parametrize("logout", [True, False])
def test_f1_sign_in_by_an_older_version_leaves_nothing_for_the_next_account(pc, logout):
    config.choose_native_before_login("en")
    settings = config._read_settings()  # v1.6.1 signs Alice in without binding
    settings.update(account_username="alice", account_token="synthetic", account_user_id=1)
    config._write_settings(settings)
    if logout:
        config.clear_account()
    sign_in("bob", 2)
    assert pending() is None
    bob = Server(pc.folder, 2, FULL)
    sync_preferences_once(pc.store(2), bob)
    assert (bob.values, bob.revision) == (FULL, 1)


def test_f1_older_version_session_resolved_later_keeps_its_choice(pc):
    config.choose_native_before_login("en")
    settings = config._read_settings()  # v1.6.1 signed in by email, id not known
    settings.update(account_username="alice@example.test", account_token="synthetic")
    config._write_settings(settings)
    config.save_account("alice", "synthetic", user_id=1)
    assert pending() == {"1": "en"}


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
