"""The sync notice, online translation and saved translations, used in one app.

Each of these has its own test file. Here one learner meets all of them: a choice in one
must not count as a choice in another, and nothing may cross from one account to the next.
Invented accounts, a server on this computer and a provider that only writes down requests.
"""

from __future__ import annotations

import json
import time

import pytest

# Only for a checkout that does not have both features yet.
sync_notice = pytest.importorskip("sync_notice", reason="needs the sync notice")
online_translation = pytest.importorskip(
    "online_translation", reason="needs online translation by permission"
)
if not hasattr(pytest.importorskip("dictionary"), "clear_own_translations"):
    pytest.skip("needs saved translations per person", allow_module_level=True)

import account_local_store
import account_session
import account_sync_engine
import config
import dictionary
import online_translation_ui
import setup_wizard
import ui_common
import updater
from account_sync_bootstrap import maybe_start_account_sync
from test_sync_notice import (  # noqa: F401 - fixtures and helpers
    dialog_of,
    drive,
    lab,
    press,
    root,
    sync_lab,
    texts,
    walk,
)


@pytest.fixture
def provider(monkeypatch):
    """Every request that would go to the translation provider."""
    asked = []
    monkeypatch.setattr(
        dictionary, "_ask_mymemory", lambda *request: asked.append(request) or ["xe"]
    )
    return asked


@pytest.fixture
def pc(lab, provider, monkeypatch):  # noqa: F811
    config.save_language_choices("vi", ["nl"])
    monkeypatch.setattr(account_session, "confirm_leave_account", lambda _parent: True)
    monkeypatch.setattr(online_translation, "_withdrawn_unsaved", set())
    return lab


@pytest.fixture
def steps(monkeypatch):
    """Background lookups that run when the test says so, on the test's own thread."""
    waiting = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _widget, work, done, failed=None: waiting.append((work, done, failed)),
    )
    return waiting


def look_up(word="fiets"):
    return dictionary.lookup(word, "nl", "vi", permit=online_translation.permit())


def allow(yes=True):
    online_translation.decide(online_translation.owner(), yes)


def answer_sync_notice(root, vietnamese, english):  # noqa: F811
    """Open the notice as the account panel does and press one of its buttons."""
    problem = drive(root, lambda: press(dialog_of(root), config.ui(vietnamese, english)))
    sync_notice.open_dialog(root)
    assert not problem, problem


def read_on(root):  # noqa: F811
    answer_sync_notice(root, "Tiếp tục", "Continue")


def leave_for_guest(root):  # noqa: F811
    answer_sync_notice(root, "Đăng xuất và dùng chế độ Khách", "Sign out and use Guest")


def refused(word="fiets") -> bool:
    try:
        look_up(word)
    except dictionary.OnlineLookupNeedsPermission:
        return True
    return False


# ---------- one choice is not the other ----------


def test_reading_the_sync_notice_allows_no_translation(root, pc, provider):  # noqa: F811
    pc.sign_in("alice", read=False)
    read_on(root)
    assert not sync_notice.due()
    assert online_translation.permit() is None
    assert refused()
    assert provider == []


def test_allowing_translation_starts_no_sync(pc):
    pc.sign_in("alice", read=False)
    allow()
    assert sync_notice.due()
    assert maybe_start_account_sync() is None
    assert pc.sent == []


def test_taking_translation_back_leaves_sync_alone(pc):
    pc.sign_in("alice")
    allow()
    allow(False)
    assert not sync_notice.due()
    assert maybe_start_account_sync() is not None
    pc.settle()


def test_both_choices_are_kept_and_neither_is_uploaded(pc, provider):
    user_id = pc.sign_in("alice")
    allow()
    assert look_up() == ["xe"]
    pc.answer("huis", ["huiss"])
    pc.settle()

    kept = config.settings_document()
    assert kept["sync_notice_seen"] == {str(user_id): sync_notice.VERSION}
    assert kept["online_translation"][f"account:{user_id}"]["allowed"] is True
    uploaded = json.dumps([payload for _token, _path, payload in pc.sent])
    assert "huiss" in uploaded
    for private in ("online_translation", "sync_notice", "fiets"):
        assert private not in uploaded


# ---------- one person is not the other ----------


def test_saved_translations_stay_with_who_leaves_through_the_sync_notice(
    root, pc, provider  # noqa: F811
):
    pc.sign_in("alice", read=False)
    allow()
    assert look_up() == ["xe"]
    leave_for_guest(root)
    assert online_translation.owner() == online_translation.GUEST
    assert refused()
    pc.sign_in("bob")
    assert refused()

    pc.sign_in("alice")
    allow(False)
    assert look_up() == ["xe"]  # saved on this PC, so nothing is asked again
    assert len(provider) == 1


def test_leaving_through_the_sync_notice_ends_a_running_lookup(
    root, pc, provider, steps  # noqa: F811
):
    pc.sign_in("alice", read=False)
    allow()
    shown, errors = [], []
    online_translation_ui.run_lookup(
        root,
        lambda permit: dictionary.lookup("fiets", "nl", "vi", permit=permit),
        shown.append,
        errors.append,
    )
    work, done, _failed = steps.pop()
    result = work()
    assert result == ["xe"]
    leave_for_guest(root)
    done(result)
    assert shown == []
    assert [type(error) for error in errors] == [dictionary.OnlineLookupOutdated]
    assert pc.sent == []


def test_an_open_translation_notice_does_not_outlive_the_account(root, pc):  # noqa: F811
    pc.sign_in("alice", read=False)
    dialog = online_translation_ui.open_notice(root)
    account_session.logout_session()
    press(dialog, config.ui("Cho phép dịch trực tuyến", "Allow online translation"))
    assert "online_translation" not in config.settings_document()


def test_an_open_sync_notice_does_not_reach_the_next_account(root, pc, provider):  # noqa: F811
    """Neither its answer nor the first account's translation permission moves over."""
    pc.sign_in("alice", read=False)
    allow()

    def another_account_then_continue():
        dialog = dialog_of(root)
        pc.sign_in("bob", read=False)
        press(dialog, config.ui("Tiếp tục", "Continue"))
        if dialog.winfo_exists():
            dialog.destroy()

    problem = drive(root, another_account_then_continue)
    sync_notice.open_dialog(root)
    assert not problem, problem
    assert sync_notice.due(pc.info["alice_id"])
    assert sync_notice.due(pc.info["bob_id"])
    assert maybe_start_account_sync() is None
    assert pc.sent == []
    assert refused()
    assert provider == []


# ---------- deleting saved translations ----------


def test_deleting_translations_keeps_words_answers_and_sync(pc, provider):
    pc.offline = True
    pc.sign_in("alice")
    allow()
    assert look_up() == ["xe"]
    pc.answer("huis", ["huiss", "hius"])
    waiting = pc.waiting()
    assert waiting == 3

    dictionary.clear_own_translations(online_translation.context())
    assert pc.waiting() == waiting
    assert not sync_notice.due()
    assert online_translation.permit() is not None
    assert look_up() == ["xe"]
    assert len(provider) == 2  # it was really gone, and a new lookup works

    pc.offline = False
    pc.settle()
    assert pc.waiting() == 0
    assert pc.answers_here() == ["huiss", "hius"]


def test_deleting_translations_leaves_the_other_account(pc, provider):
    pc.sign_in("alice")
    allow()
    look_up()
    pc.sign_in("bob")
    allow()
    look_up()
    dictionary.clear_own_translations(online_translation.context())
    allow(False)
    assert refused()
    pc.sign_in("alice")
    allow(False)
    assert look_up() == ["xe"]
    assert len(provider) == 2


# ---------- an answer that is too long to sync ----------


@pytest.mark.skipif(
    not hasattr(account_local_store, "STATUS_PARTIAL"), reason="needs held answers"
)
def test_a_long_answer_waits_for_the_notice_and_then_only_it_stays_here(
    root, pc, provider  # noqa: F811
):
    long = "ế" * 501
    pc.sign_in("alice", read=False)
    allow()
    look_up()
    pc.answer("huis", [long, "huiss"])
    assert maybe_start_account_sync() is None
    assert pc.sent == []
    assert account_session.describe_cloud_sync()[0] == account_session.NOTICE_STATE

    read_on(root)
    engine = account_sync_engine.active_engine()
    until = time.monotonic() + 10
    while engine.status().status != account_local_store.STATUS_PARTIAL:
        assert time.monotonic() < until, engine.status()
        time.sleep(0.02)
    uploaded = json.dumps([payload for _t, _p, payload in pc.sent], ensure_ascii=False)
    assert "huiss" in uploaded
    assert long not in uploaded
    assert pc.answers_here() == [long, "huiss"]

    # Deleting translations does not touch it, and the next account hears nothing of it.
    dictionary.clear_own_translations(online_translation.context())
    assert len(engine.store.held_progress()) == 1
    pc.sign_in("bob")
    pc.settle()
    assert pc.answers_here() == []


# ---------- the screens ----------


def test_settings_show_sync_and_online_translation(root, pc):  # noqa: F811
    from home_app import FreeHome

    pc.sign_in("alice")
    home = FreeHome(root)
    home._open_settings()
    root.update()
    found = texts(root)
    assert config.ui("Dịch trực tuyến", "Online translation") in found
    assert config.ui("Dữ liệu nào được đồng bộ?", "What is synced?") in found


@pytest.mark.parametrize("locked", [False, True])
def test_the_sign_in_form_has_one_policy_link(root, pc, locked, monkeypatch):  # noqa: F811
    monkeypatch.setattr(updater, "session_locked", lambda _window: locked)
    setup_wizard._form(root, lambda: None)
    label = config.ui("Chính sách quyền riêng tư", "Privacy Policy")
    links = [
        item
        for item in walk(root)
        if type(item).__name__ == "CTkButton" and item.cget("text") == label
    ]
    assert len(links) == (0 if locked else 1)


def test_the_sync_notice_comes_before_the_locked_page(root, pc, monkeypatch):  # noqa: F811
    import emergency_credential
    import emergency_enroll
    import fox_companion
    import main

    pc.sign_in("alice", read=False)
    order = []
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "is_ready", lambda: True)
    monkeypatch.setattr(config, "language_setup_done", lambda: True)
    monkeypatch.setattr(emergency_enroll, "offer_at_start", lambda _w: order.append("lock offer"))
    monkeypatch.setattr(emergency_credential, "screen_lock_enabled", lambda: True)
    monkeypatch.setattr(sync_notice, "show_at_start", lambda _w: order.append("sync notice"))
    monkeypatch.setattr(main, "StudyMasterApp", lambda _w: order.append("locked page"))
    monkeypatch.setattr(fox_companion, "start", lambda *_args: None)
    monkeypatch.setattr(updater, "updates_allowed", lambda: False)
    monkeypatch.setattr(root, "mainloop", lambda: None)
    main._run_window(root, guest_trial=False, allow_lock=True)
    assert order == ["lock offer", "sync notice", "locked page"]
