"""A sync notice, a sign-in form and a sign-out question belong to one sign-in.

When the account changes while one of them is open, its answer changes nothing.
Invented accounts, a server on this computer.
"""

from __future__ import annotations

import copy
import io
import json
import urllib.error

import pytest

import account_client
import account_session
import account_sync_engine
import app_environment
import config
import setup_wizard
import sync_notice
import ui_common
from account_sync_bootstrap import maybe_start_account_sync
from test_account_ux_two_device import sync_lab  # noqa: F401 - fixture
from test_sync_notice import dialog_of, drive, lab, press, root, texts, walk  # noqa: F401 - fixtures


def seen():
    return copy.deepcopy(config._read_settings().get("sync_notice_seen"))


def signed_in_as():
    return config.account_token(), config.account_user_id()


def to_guest(lab):
    account_session.logout_session()


def to_bob(lab):
    lab.sign_in("bob", read=False)


def same_account_again(lab):
    account_session.logout_session()
    lab.sign_in("alice", read=False)


def bob_and_back(lab):
    lab.sign_in("bob", read=False)
    lab.sign_in("alice", read=False)


CHANGES = [to_guest, to_bob, same_account_again, bob_and_back]


# ---------- the notice ----------


@pytest.mark.parametrize("change", CHANGES)
@pytest.mark.parametrize("choice", ["Continue", "Sign out and use Guest"])
@pytest.mark.parametrize("window", ["start", "settings"])
def test_an_outdated_notice_changes_nothing(root, lab, monkeypatch, window, choice, change):
    lab.sign_in("alice", read=False)
    lab.answer("fiets", ["fitz"])
    asked, starts, after_change, again = [], [], {}, []
    monkeypatch.setattr(
        account_session, "confirm_leave_account", lambda _parent: asked.append(1) or True
    )

    def second():
        # Only the start window comes again, for the person who is signed in now.
        again.append(sync_notice.text() in texts(root))
        press(root, "Not now")

    def steps():
        change(lab)
        after_change.update(seen=seen(), who=signed_in_as())
        monkeypatch.setattr(account_session, "start_sync_engine", lambda: starts.append(1))
        root.after(200, second)
        press(root if window == "start" else dialog_of(root), choice)

    problem = drive(root, steps)
    if window == "start":
        sync_notice.show_at_start(root)
    else:
        sync_notice.open_dialog(root)
    assert not problem, problem
    assert seen() == after_change["seen"]
    assert signed_in_as() == after_change["who"]
    assert starts == [] and asked == [] and lab.sent == []
    assert account_sync_engine.active_engine() is None
    assert again == ([True] if window == "start" and change is not to_guest else [])


def test_an_account_change_during_the_sign_out_question_keeps_the_new_account(root, lab, monkeypatch):
    lab.sign_in("alice", read=False)

    def answer_yes(*_args, **_kwargs):
        to_bob(lab)
        return True

    monkeypatch.setattr("tkinter.messagebox.askyesno", answer_yes)
    problem = drive(root, lambda: press(dialog_of(root), "Sign out and use Guest"))
    sync_notice.open_dialog(root)
    assert not problem, problem
    assert signed_in_as() == (lab.tokens["bob"], lab.info["bob_id"])


def test_the_sign_out_question_is_for_the_account_that_was_asked(lab, monkeypatch):
    """The Log out and Switch account buttons use the same question."""
    for change in CHANGES:
        lab.sign_in("alice", read=False)
        monkeypatch.setattr(
            "tkinter.messagebox.askyesno", lambda *_a, **_k: change(lab) or True
        )
        assert account_session.confirm_leave_account(None) is False, change
    lab.sign_in("alice", read=False)
    monkeypatch.setattr("tkinter.messagebox.askyesno", lambda *_a, **_k: True)
    assert account_session.confirm_leave_account(None) is True


# ---------- signing in ----------


@pytest.mark.parametrize("change", [to_guest, to_bob, same_account_again, bob_and_back])
@pytest.mark.parametrize("window", ["ask", "authenticate"])
def test_a_sign_in_that_ends_after_an_account_change_is_not_used(root, lab, monkeypatch, window, change):
    config.choose_native_before_login("en")
    lab.sign_in("alice", read=False)
    after_change = {}

    def login(_username, _password):
        if not after_change:  # the account changes while the server answers
            change(lab)
            after_change.update(seen=seen(), who=signed_in_as())
        return "carol-token", 4242

    monkeypatch.setattr(account_client, "login_session", login)
    monkeypatch.setattr(ui_common, "run_async", lambda _w, work, ok, _failed: ok(work()))
    monkeypatch.setattr("account_sync_bootstrap.maybe_start_account_sync", lambda: None)

    def steps():
        dialog = dialog_of(root)
        for box in [w for w in walk(dialog) if type(w).__name__ == "CTkEntry"]:
            box.insert(0, "carol")
        press(dialog, "Sign in")
        assert signed_in_as() == after_change["who"]
        assert seen() == after_change["seen"]
        assert dialog.winfo_exists()
        assert any("account on this PC has changed" in text for text in texts(dialog))
        press(dialog, "Sign in")  # a new choice, made knowing that

    problem = drive(root, steps)
    result = getattr(setup_wizard, window)(root)
    assert not problem, problem
    assert result
    assert not sync_notice.due(4242)
    if window == "ask":
        assert signed_in_as() == ("carol-token", 4242)
    else:
        assert result == ("carol", "carol-token", 4242)
        assert signed_in_as() == after_change["who"]


def test_signing_in_with_a_damaged_settings_file_still_starts_the_sync(root, lab, monkeypatch):
    config.choose_native_before_login("en")
    monkeypatch.setattr(account_client, "login_session", lambda _u, _p: ("carol-token", 4242))
    monkeypatch.setattr(ui_common, "run_async", lambda _w, work, ok, _failed: ok(work()))
    due = []
    monkeypatch.setattr(
        "account_sync_bootstrap.maybe_start_account_sync", lambda: due.append(sync_notice.due())
    )

    def steps():
        dialog = dialog_of(root)
        for box in [w for w in walk(dialog) if type(w).__name__ == "CTkEntry"]:
            box.insert(0, "carol")
        with open(config._settings_path(), "w", encoding="utf-8") as handle:
            handle.write("{")
        press(dialog, "Sign in")

    problem = drive(root, steps)
    assert setup_wizard.ask(root)
    assert not problem, problem
    assert due == [False]


def test_an_old_session_that_the_server_refuses_does_not_sign_out_the_new_one(lab, monkeypatch):
    lab.sign_in("alice", read=False)

    def refuse(request, **_kwargs):
        to_bob(lab)
        body = io.BytesIO(json.dumps({"error": "expired"}).encode())
        raise urllib.error.HTTPError(request.full_url, 401, "", {}, body)

    monkeypatch.setattr(app_environment, "open_without_redirects", refuse)
    with pytest.raises(account_client.SessionExpired):
        account_client.session_user()
    assert signed_in_as() == (lab.tokens["bob"], lab.info["bob_id"])

    def refuse_current(request, **_kwargs):
        body = io.BytesIO(json.dumps({"error": "expired"}).encode())
        raise urllib.error.HTTPError(request.full_url, 401, "", {}, body)

    monkeypatch.setattr(app_environment, "open_without_redirects", refuse_current)
    with pytest.raises(account_client.SessionExpired):
        account_client.session_user()
    assert signed_in_as() == ("", 0)


def test_a_late_account_id_does_not_replace_the_new_session(lab, monkeypatch):
    """A session from an old version has no account id. The app asks the server for it."""
    lab.sign_in("alice", read=False)
    with config.edit_settings() as payload:
        payload.pop("account_user_id")
    config.reload()

    def answer():
        to_bob(lab)
        return {"user_id": lab.info["alice_id"], "username": "alice"}

    monkeypatch.setattr(account_client, "session_user", answer)
    assert maybe_start_account_sync() is None
    assert signed_in_as() == (lab.tokens["bob"], lab.info["bob_id"])


# ---------- the record of who has read it ----------


@pytest.mark.parametrize(
    "value, read",
    [
        (True, False), (False, False), (None, False), ("1", False), ("", False),
        (1.0, False), (2.5, False), (-1, False), (0, False), ([1], False), ({"v": 1}, False),
        (1, True), (2, True),
    ],
    ids=repr,
)
def test_only_a_whole_number_counts_as_read(lab, monkeypatch, value, read):
    alice = lab.sign_in("alice", read=False)
    with config.edit_settings() as payload:
        payload["sync_notice_seen"] = {str(alice): value, "77": 1}
    assert sync_notice.due(alice) is not read
    assert (maybe_start_account_sync() is not None) is read
    account_sync_engine.stop_active()

    # An earlier version is not enough for a newer text.
    monkeypatch.setattr(sync_notice, "VERSION", 3)
    assert sync_notice.due(alice)


@pytest.mark.parametrize("table", ["x", [1], True, 1, None, {}, {"77": 1}], ids=repr)
def test_a_damaged_or_missing_record_counts_as_not_read_and_can_be_read_again(lab, table):
    alice = lab.sign_in("alice", read=False)
    with config.edit_settings() as payload:
        payload["sync_notice_seen"] = table
    assert sync_notice.due(alice)
    assert seen() == table  # looking does not write
    sync_notice.mark_seen(alice)
    assert not sync_notice.due(alice)
    others = table if isinstance(table, dict) else {}
    assert seen() == {**others, str(alice): sync_notice.VERSION}


def test_reading_an_older_text_does_not_lower_the_record(lab):
    alice = lab.sign_in("alice", read=False)
    with config.edit_settings() as payload:
        payload["sync_notice_seen"] = {str(alice): sync_notice.VERSION + 1}
    sync_notice.mark_seen(alice)
    assert seen() == {str(alice): sync_notice.VERSION + 1}


def test_a_damaged_settings_file_is_left_alone(lab):
    alice = lab.sign_in("alice", read=False)
    path = config._settings_path()
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('{"account_username": "alice", ')
    assert sync_notice.due(alice)
    sync_notice.mark_seen(alice)
    assert sync_notice.due(alice)
    with open(path, encoding="utf-8") as handle:
        assert handle.read() == '{"account_username": "alice", '
