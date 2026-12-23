"""No update question, download window or restart while a study session is locked."""

from __future__ import annotations

import threading
import time
import tkinter as tk
from types import SimpleNamespace

import pytest

import main
import tk_lifetime
import ui_common
import updater

FOUND = ("v9.0.0", "https://example.invalid/app.zip", 1, "zip")
WAIT = 10


class Guard:
    def __init__(self, locked=False):
        self.enabled = locked

    def locks_the_user(self):
        return self.enabled


@pytest.fixture
def root():
    # As in main(): the workers here must not end the window.
    with tk_lifetime.window_collection() as collector:
        try:
            window = tk.Tk()
        except tk.TclError:
            pytest.skip("No display for Tk.")
        collector.attach(window)
        window._screen_guard = Guard()
        yield window
        try:
            window.destroy()
        except tk.TclError:
            pass


@pytest.fixture
def world(monkeypatch):
    """Everything outside the app. ``.answer`` and ``.download`` can be replaced."""
    state = SimpleNamespace(
        questions=0, errors=0, downloads=0, installs=0, answer=lambda: True, download=lambda: None
    )

    def ask(*_args, **_kwargs):
        state.questions += 1
        return state.answer()

    def show(*_args, **_kwargs):
        state.errors += 1

    def download(*_args):
        state.downloads += 1
        state.download()
        return "new.exe"

    def install(_path):
        state.installs += 1

    monkeypatch.setattr(updater, "_deferred", None)
    monkeypatch.setattr(updater, "updates_allowed", lambda: True)
    monkeypatch.setattr(
        updater,
        "_latest_release",
        lambda: {
            "tag_name": FOUND[0],
            "assets": [{"name": "app.zip", "browser_download_url": FOUND[1], "size": 1}],
        },
    )
    monkeypatch.setattr(updater.messagebox, "askyesno", ask)
    monkeypatch.setattr(updater.messagebox, "showerror", show)
    monkeypatch.setattr(updater, "_download_release", download)
    monkeypatch.setattr(updater, "_swap_and_restart", install)
    return state


def alive(window):
    try:
        return bool(window.winfo_exists())
    except tk.TclError:
        return False


def pump(window, condition, seconds=WAIT):
    """Run the real event loop until ``condition`` holds or the window is gone."""
    deadline = time.monotonic() + seconds

    def check():
        if condition() or time.monotonic() > deadline:
            window.quit()
        else:
            window.after(10, check)

    if alive(window):
        window.after(0, check)
        window.mainloop()
    return condition()


def settle(window):
    pump(window, lambda: False, seconds=0.3)


def dialogs(window):
    return [child for child in window.winfo_children() if isinstance(child, tk.Toplevel)]


def test_unlocked_app_updates_as_before(root, world):
    updater.prompt_if_needed(root)
    assert pump(root, lambda: world.installs == 1)
    assert (world.questions, world.downloads) == (1, 1)
    assert pump(root, lambda: not alive(root))


def test_locked_app_is_not_asked(root, world):
    root._screen_guard = Guard(locked=True)
    updater.prompt_if_needed(root)
    assert pump(root, lambda: updater._deferred is not None)
    settle(root)
    assert (world.questions, world.downloads, world.installs) == (0, 0, 0)
    assert dialogs(root) == []
    assert updater.offer_deferred(root) is False  # a delayed call cannot get past the lock
    assert world.questions == 0


def test_reply_that_arrives_after_the_lock_waits_for_the_end(root, world, monkeypatch):
    reply = threading.Event()
    release = updater._latest_release()
    monkeypatch.setattr(updater, "_latest_release", lambda: reply.wait(WAIT) and release)
    updater.prompt_if_needed(root)
    root._screen_guard = Guard(locked=True)
    reply.set()
    assert pump(root, lambda: updater._deferred is not None)
    assert world.questions == 0
    root._screen_guard.enabled = False
    assert updater.offer_deferred(root) is True
    assert pump(root, lambda: world.installs == 1)
    assert world.questions == 1


def test_lock_while_the_question_is_open(root, world):
    def answer():
        root._screen_guard = Guard(locked=True)
        return True

    world.answer = answer
    updater._offer(root, *FOUND)
    settle(root)
    assert (world.downloads, world.installs) == (0, 0)
    assert updater._deferred == FOUND


@pytest.mark.parametrize("cleared", [False, True], ids=["window kept", "window cleared"])
def test_lock_during_the_download_stops_the_restart(root, world, cleared):
    finish = threading.Event()
    world.download = lambda: finish.wait(WAIT)
    updater._offer(root, *FOUND)
    assert pump(root, lambda: world.downloads == 1)
    if cleared:
        ui_common.reset_window(root)  # what opening the study page does
    root._screen_guard = Guard(locked=True)
    finish.set()
    assert pump(root, lambda: updater._deferred == FOUND)
    settle(root)
    assert world.installs == 0
    assert alive(root) and dialogs(root) == []


def test_failed_download_during_the_lock_shows_nothing(root, world):
    finish = threading.Event()

    def download():
        finish.wait(WAIT)
        raise OSError("no connection")

    world.download = download
    updater._offer(root, *FOUND)
    assert pump(root, lambda: world.downloads == 1)
    root._screen_guard = Guard(locked=True)
    finish.set()
    assert pump(root, lambda: updater._deferred == FOUND)
    assert world.errors == 0


def test_cancelled_download_does_not_install(root, world):
    finish = threading.Event()
    world.download = lambda: finish.wait(WAIT)
    closed = []
    updater._offer(root, *FOUND, on_closed=lambda: closed.append(True))
    assert pump(root, lambda: world.downloads == 1)
    dialog = dialogs(root)[0]
    root.tk.call(root.tk.call("wm", "protocol", dialog._w, "WM_DELETE_WINDOW"))
    assert closed == [True] and dialogs(root) == []
    finish.set()
    settle(root)
    assert world.installs == 0 and updater._deferred is None


@pytest.mark.parametrize("step", ["declined", "download failed", "install failed"])
def test_app_closes_after_an_update_that_did_not_happen(root, world, monkeypatch, step):
    def fail(*_args):
        raise OSError("failed")

    if step == "declined":
        world.answer = lambda: False
    elif step == "download failed":
        world.download = fail
    else:
        monkeypatch.setattr(updater, "_swap_and_restart", fail)
    updater._defer(FOUND)
    closed = []
    assert updater.offer_deferred(root, lambda: closed.append(True)) is True
    assert pump(root, lambda: closed == [True])
    assert world.errors == (0 if step == "declined" else 1)
    assert alive(root)


# --- The end of a session -------------------------------------------------------


@pytest.fixture
def session(root):
    root._screen_guard = Guard(locked=True)
    app = object.__new__(main.StudyMasterApp)
    app.root = root
    app.guard = root._screen_guard
    app.on_finished = None
    app._force_exit = False
    app.progress = SimpleNamespace(save=lambda: None)
    app.vocab_window = app.reading_window = app.listening_window = app.sentence_window = None
    app._sentence_after_vocab = app._resume_after_sentence = None
    updater._defer(FOUND)
    return app


def test_finished_session_offers_the_update_then_closes(world, session):
    order = []

    def answer():
        order.append(session.guard.enabled)
        return False

    world.answer = answer
    session.quit_all()
    assert order == [False]  # asked once, with the lock off
    assert not alive(session.root)


def test_finished_session_installs_after_consent(world, session):
    session.quit_all()
    assert pump(session.root, lambda: world.installs == 1)
    assert pump(session.root, lambda: not alive(session.root))


def test_back_on_home_the_update_is_offered(world, session):
    home = []
    session.on_finished = lambda: home.append(True)
    world.answer = lambda: False
    session.quit_all()
    assert home == [True] and world.questions == 0
    assert pump(session.root, lambda: world.questions == 1)
    assert alive(session.root)


def test_emergency_exit_asks_nothing(world, session):
    session.guard.confirm_emergency_exit = lambda: True
    session.emergency_exit_all()
    assert not alive(session.root)
    assert (world.questions, world.downloads, world.installs) == (0, 0, 0)


def test_finished_session_without_update_just_closes(world, session, monkeypatch):
    monkeypatch.setattr(updater, "_deferred", None)
    session.quit_all()
    assert not alive(session.root) and world.questions == 0


def test_rc_build_never_offers(world, root, monkeypatch):
    updater._defer(FOUND)
    monkeypatch.setattr(updater, "updates_allowed", lambda: False)
    assert updater.offer_deferred(root) is False
    updater.prompt_if_needed(root)
    settle(root)
    assert world.questions == 0


def test_an_old_screen_does_not_count_as_locked(root):
    root._screen_guard = Guard(locked=True)  # language setup, before Home opens
    ui_common.reset_window(root)
    assert updater.session_locked(root) is False
