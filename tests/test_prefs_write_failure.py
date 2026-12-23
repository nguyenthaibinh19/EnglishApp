"""Account preferences when settings.json cannot be written for a moment (F1).

Real temporary SQLite on both sides, as in ``test_native_language_sync``.
"""

from __future__ import annotations

import errno

import pytest
from test_native_language_sync import FULL, Server, pc, sign_in  # noqa: F401 (pc: fixture)

import account_prefs
import config
from account_prefs import (
    preferences_conflict,
    preferences_dirty,
    resolve_preferences_conflict,
    sync_preferences_once,
)

ONE = {**FULL, "study_languages": ["nl"]}
TWO = ["nl", "de"]


@pytest.fixture
def files(monkeypatch):
    """``files.fail_from = n``: the n-th next write of settings.json and all later ones fail."""

    class Files:
        fail_from = None

    replace = config.os.replace

    def failing(source, target):
        if str(target).endswith("settings.json") and Files.fail_from is not None:
            Files.fail_from -= 1
            if Files.fail_from <= 0:
                raise PermissionError(errno.EACCES, "Access is denied", target)
        return replace(source, target)

    monkeypatch.setattr(config.os, "replace", failing)
    return Files


def signed_in_with(pc, values):  # noqa: F811
    server = Server(pc.folder, 1, values)
    sign_in("alice", 1)
    sync_preferences_once(pc.store(1), server)
    return server


def failed_sync(pc, server, files, fail_from=1):  # noqa: F811
    files.fail_from = fail_from
    with pytest.raises(PermissionError):
        sync_preferences_once(pc.store(1), server)
    files.fail_from = None


def base(pc):  # noqa: F811
    prefs = pc.store(1).get_preferences()
    return prefs.get("_prefs_server_revision"), prefs.get("_prefs_base_revision")


# --- Applying a download fails ----------------------------------------------------


@pytest.mark.parametrize("restart", [False, True])
def test_language_added_before_the_retry_does_not_remove_the_other_devices_one(
    pc, files, restart  # noqa: F811
):
    server = signed_in_with(pc, ONE)
    server.edit({"study_languages": TWO})
    failed_sync(pc, server, files)
    assert config.study_codes() == ["nl"]
    assert base(pc) == (1, 1)  # revision 2 is not on this PC yet
    if restart:
        pc.restart()

    config.add_study_code("fr")
    for _ in range(3):
        sync_preferences_once(pc.store(1), server)

    assert (server.values["study_languages"], server.revision, server.puts) == (TWO, 2, [])
    assert preferences_conflict(pc.store(1))
    assert config.study_codes() == ["nl", "fr"]
    assert pc.store(1).get_preferences()["study_languages"] == ["nl", "fr"]
    resolve_preferences_conflict(pc.store(1), server, keep="server")
    assert config.study_codes() == TWO


@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize("fail_from", [1, 2, 3])
def test_retry_without_an_edit_applies_the_download(pc, files, restart, fail_from):  # noqa: F811
    server = signed_in_with(pc, ONE)
    changed = {"study_languages": TWO, "native": "en", "activities": {"reading": False}}
    server.edit(changed)
    failed_sync(pc, server, files, fail_from)
    assert base(pc) == (1, 1)
    if restart:
        pc.restart()
    sync_preferences_once(pc.store(1), server)
    assert config.study_codes() == TWO
    assert config.native_code() == "en"
    assert not config.activity_enabled("reading")
    assert base(pc) == (2, 2)
    assert (server.puts, preferences_dirty(pc.store(1))) == ([], False)


def test_edit_of_another_setting_before_the_retry_is_not_silent(pc, files):  # noqa: F811
    server = signed_in_with(pc, ONE)
    server.edit({"native": "en"})
    failed_sync(pc, server, files)
    config.add_study_code("fr")
    sync_preferences_once(pc.store(1), server)
    assert (server.values["native"], server.puts) == ("en", [])
    assert preferences_conflict(pc.store(1))


def test_first_sync_on_a_new_pc(pc, files):  # noqa: F811
    config.save_language_choices("vi", ["es"])
    server = Server(pc.folder, 1, {**FULL, "study_languages": TWO})
    sign_in("alice", 1)
    failed_sync(pc, server, files)
    config.add_study_code("fr")
    sync_preferences_once(pc.store(1), server)
    assert (server.values["study_languages"], server.puts) == (TWO, [])
    assert preferences_conflict(pc.store(1))


def test_keep_the_account_settings_fails(pc, files):  # noqa: F811
    server = signed_in_with(pc, ONE)
    config.add_study_code("fr")
    server.edit({"study_languages": TWO})
    sync_preferences_once(pc.store(1), server)
    files.fail_from = 1
    with pytest.raises(PermissionError):
        resolve_preferences_conflict(pc.store(1), server, keep="server")
    files.fail_from = None
    # The question stays open, and nothing was sent.
    pc.restart()
    config.add_study_code("it")
    sync_preferences_once(pc.store(1), server)
    assert preferences_conflict(pc.store(1))
    assert (server.values["study_languages"], server.puts) == (TWO, [])
    resolve_preferences_conflict(pc.store(1), server, keep="server")
    assert config.study_codes() == TWO
    assert not preferences_conflict(pc.store(1))


def test_download_between_saving_a_language_and_noting_it(pc, monkeypatch):  # noqa: F811
    """The worker applies revision 2 right after the learner's own settings write."""
    server = signed_in_with(pc, ONE)
    server.edit({"study_languages": TWO})
    note = account_prefs.mark_preferences_dirty

    def sync_first(**edit):
        monkeypatch.setattr(account_prefs, "mark_preferences_dirty", note)
        sync_preferences_once(pc.store(1), server)
        return note(**edit)

    monkeypatch.setattr(account_prefs, "mark_preferences_dirty", sync_first)
    config.add_study_code("fr")
    sync_preferences_once(pc.store(1), server)
    assert (server.values["study_languages"], server.puts) == (TWO, [])
    assert preferences_conflict(pc.store(1))
    assert pc.store(1).get_preferences()["study_languages"] == ["nl", "fr"]


# --- The file fails after an upload was accepted -----------------------------------


@pytest.mark.parametrize("restart", [False, True])
def test_file_fails_after_the_upload(pc, files, restart):  # noqa: F811
    """The PC already shows what it sent, so there is nothing to write or to retry."""
    server = signed_in_with(pc, ONE)
    config.add_study_code("fr")
    server.during_put = lambda: setattr(files, "fail_from", 1)
    sync_preferences_once(pc.store(1), server)
    files.fail_from = None
    assert base(pc) == (2, 2)
    if restart:
        pc.restart()
    config.add_study_code("it")
    sync_preferences_once(pc.store(1), server)
    assert server.values["study_languages"] == ["nl", "fr", "it"]
    assert server.revision == 3
    assert not preferences_conflict(pc.store(1))


@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize("edit", [False, True])
def test_upload_whose_answer_could_not_be_applied(pc, files, restart, edit):  # noqa: F811
    """A new account is filled with defaults, which this PC then has to show."""
    config.save_language_choices("vi", ["es"])
    server = Server(pc.folder, 1)
    sign_in("alice", 1)
    failed_sync(pc, server, files)
    uploaded = server.values
    assert (uploaded["study_languages"], server.revision) == (["nl"], 1)
    assert preferences_dirty(pc.store(1))
    if restart:
        pc.restart()
    if edit:
        config.add_study_code("fr")
    sync_preferences_once(pc.store(1), server)
    assert (server.values, server.revision) == (uploaded, 1)
    assert preferences_conflict(pc.store(1)) is edit
    assert config.study_codes() == (["es", "fr"] if edit else ["nl"])


def test_another_device_changes_the_account_after_the_upload(pc, files):  # noqa: F811
    server = signed_in_with(pc, ONE)
    config.add_study_code("fr")
    server.during_put = lambda: setattr(files, "fail_from", 1)
    sync_preferences_once(pc.store(1), server)
    server.edit({"study_languages": ["nl", "fr", "de"]})
    failed_sync(pc, server, files)
    config.add_study_code("it")
    sync_preferences_once(pc.store(1), server)
    assert server.values["study_languages"] == ["nl", "fr", "de"]
    assert preferences_conflict(pc.store(1))
