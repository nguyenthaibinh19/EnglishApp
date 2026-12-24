"""Consent in the Microsoft Store app: lock, exit and start with Windows (ADR-031)."""

from __future__ import annotations

import time
import tkinter as tk

import pytest

import config
import distribution
import emergency_credential
import emergency_enroll
import home_app
import store_startup
import store_startup_ui
import ui_common
from test_screen_lock_setting import code, root, with_text  # noqa: F401 - fixtures

WITHOUT = ("Thoát không cần mã", "Leave without the code")
OPEN_WITH_WINDOWS = ("Mở cùng Windows", "Open with Windows")
OPEN_MYSELF = ("Không, tôi tự mở", "No, I will open it myself")
BOX = ("Mở app khi đăng nhập Windows", "Open the app when you sign in to Windows")
WINDOWS_SETTINGS = ("Mở Cài đặt Windows", "Open Windows Settings")


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(distribution, "_current", distribution.STORE)


@pytest.fixture
def task(monkeypatch):
    """Windows, as far as the app can see it."""

    class Task:
        state = "DISABLED"
        asked: list = []

    task = Task()
    task.asked = []

    def set_enabled(wanted):
        task.asked.append(wanted)
        if wanted and task.state == "DISABLED":
            task.state = "ENABLED"
        elif not wanted and task.state == "ENABLED":
            task.state = "DISABLED"
        return task.state

    monkeypatch.setattr(store_startup, "state", lambda: task.state)
    monkeypatch.setattr(store_startup, "set_enabled", set_enabled)
    return task


def run_until(window, done):
    """Workers can only answer while the main loop runs."""
    end = time.monotonic() + 10

    def look():
        if done() or time.monotonic() > end:
            window.quit()
        else:
            window.after(20, look)

    window.after(0, look)
    window.mainloop()
    assert done()


def answer(window, labels):
    """Press a button in the next dialog."""

    def press():
        found = with_text(window, *labels)
        if found:
            found[0].invoke()
        else:
            window.after(20, press)

    window.after(20, press)


# --- Screen lock ----------------------------------------------------------------------


def test_store_app_does_not_lock_without_a_clear_yes(root, store):
    assert emergency_credential.lock_allowed()  # a usable code alone is not a yes
    assert not config.screen_lock_on()
    assert not emergency_credential.screen_lock_enabled(["x", "--lock"])
    config.set_screen_lock(True)
    assert emergency_credential.screen_lock_enabled(["x", "--lock"])


@pytest.mark.parametrize("choice, locks", [("on", True), ("off", False), ("", False)])
def test_store_app_asks_also_when_a_code_exists(root, store, monkeypatch, choice, locks):
    asked = []
    monkeypatch.setattr(emergency_enroll, "_choose_lock", lambda _p: asked.append(1) or choice)
    emergency_enroll.offer_at_start(root)
    assert asked == [1] and config.screen_lock_on() is locks


def test_the_lock_question_does_not_promise_a_start_with_windows(root, store, monkeypatch):
    seen = []
    monkeypatch.setattr(emergency_enroll, "choose", lambda *a: seen.append(a) or "")
    emergency_enroll._choose_lock(root)
    _parent, _title, intro, options = seen[0]
    assert "Windows" not in intro
    assert "without the code" in options[0][2] or "không nhớ mã" in options[0][2]


# --- Leaving --------------------------------------------------------------------------


@pytest.mark.parametrize("sure", [True, False])
def test_store_app_can_be_left_without_the_code(root, store, monkeypatch, sure):
    config.set_screen_lock(True)
    guard = ui_common.ScreenGuard(root, enabled=True)
    assert guard.locks_the_user()
    monkeypatch.setattr(ui_common.messagebox, "askyesno", lambda *_a, **_k: sure)
    answer(root, WITHOUT)
    assert guard.confirm_emergency_exit() is sure


def test_store_app_still_takes_the_code(root, store, monkeypatch):
    monkeypatch.setattr(ui_common, "prompt_password", lambda *_a, **_k: "typed")
    monkeypatch.setattr(emergency_credential, "validate_offline", lambda typed: typed == "typed")
    assert ui_common.confirm_developer_exit(root) is True


def test_direct_app_keeps_asking_for_the_code(root, monkeypatch):
    offered = []
    monkeypatch.setattr(
        ui_common, "prompt_password", lambda *_a, **k: offered.append(k["without_code"])
    )
    assert ui_common.confirm_developer_exit(root) is False
    assert offered == [""]


# --- Start with Windows ---------------------------------------------------------------


@pytest.mark.parametrize("by_windows, expected", [(True, ["x", "--lock"]), (False, ["x"])])
def test_a_start_by_windows_counts_as_lock(monkeypatch, by_windows, expected):
    argv = ["x"]
    monkeypatch.setattr(store_startup, "started_by_windows", lambda: by_windows)
    store_startup.mark_windows_start(argv)
    store_startup.mark_windows_start(argv)
    assert argv == expected


def test_an_unknown_start_is_an_ordinary_one(monkeypatch):
    def fail():
        raise OSError

    argv = ["x"]
    monkeypatch.setattr(store_startup, "started_by_windows", fail)
    store_startup.mark_windows_start(argv)
    assert argv == ["x"]


def test_yes_is_asked_once_and_told_to_windows(root, store, task):
    answer(root, OPEN_WITH_WINDOWS)
    store_startup_ui.offer_at_start(root)
    run_until(root, lambda: task.asked == [True])
    assert not store_startup.question_open()
    assert config.screen_lock_choice() is None  # another question


def test_no_changes_nothing_in_windows(root, store, task):
    answer(root, OPEN_MYSELF)
    store_startup_ui.offer_at_start(root)
    root.update()
    assert task.asked == [] and not store_startup.question_open()


def test_closing_the_question_decides_nothing(root, store, task, monkeypatch):
    monkeypatch.setattr(emergency_enroll, "choose", lambda *_a: "")
    store_startup_ui.offer_at_start(root)
    assert task.asked == [] and store_startup.question_open()


def test_setting_shows_what_windows_says(root, store, task):
    store_startup_ui.add_setting(root)
    box = with_text(root, *BOX)[0]
    run_until(root, lambda: box.cget("state") == "normal")
    assert not box.get()
    box.toggle()
    run_until(root, lambda: box.cget("state") == "normal" and task.state == "ENABLED")
    assert box.get()
    task.state = "DISABLED_BY_USER"  # the learner turned it off in Windows meanwhile
    box.toggle()
    box_button = with_text(root, *WINDOWS_SETTINGS)[0]
    run_until(root, lambda: bool(box_button.winfo_manager()))
    assert not box.get()


def test_only_the_store_app_has_the_setting(root, task, monkeypatch):
    home = home_app.FreeHome(root)
    home._open_settings()
    assert not with_text(root, *BOX)
    home._close_settings()
    monkeypatch.setattr(distribution, "_current", distribution.STORE)
    home._open_settings()
    assert with_text(root, *BOX)
    home._close_settings()
