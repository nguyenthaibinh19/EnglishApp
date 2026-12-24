"""The learner can turn the screen lock off. Then the app is a normal window."""

from __future__ import annotations

import dataclasses
import tkinter as tk
from types import SimpleNamespace

import pytest
from customtkinter import CTkButton, CTkCheckBox

import config
import dictionary
import emergency_credential
import emergency_enroll
import home_app
import install
import language_setup
import listening_app
import main
import reading_app
import start_blocked_app
import ui_common

PASSAGE = {
    "title": "De fiets",
    "passage": "Anna heeft een fiets. De fiets is rood.",
    "translation": "Anna has a bike. The bike is red.",
    "groups": [],
}
EMERGENCY = ("Thoát khẩn cấp", "Emergency exit")


@pytest.fixture
def code(monkeypatch):
    """A usable emergency code, as on a PC where the lock already works."""
    state = SimpleNamespace(status="acknowledged")
    monkeypatch.setattr(emergency_credential, "status", lambda: state.status)
    monkeypatch.setattr(
        emergency_credential, "lock_allowed", lambda: state.status == "acknowledged"
    )
    return state


@pytest.fixture
def root(tmp_path, monkeypatch, code):
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    monkeypatch.setattr(main, "_lock_after_setup", False)
    monkeypatch.setattr(main, "_closed_for_new_start", False)
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("No display for Tk.")
    config.save_language_choices("en", ["nl"])
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def with_text(parent, *labels):
    found = []
    for widget in widgets(parent):
        try:
            if widget.cget("text") in labels and isinstance(widget, (CTkButton, CTkCheckBox)):
                found.append(widget)
        except (tk.TclError, ValueError, AttributeError):
            pass
    return found


def alive(window):
    try:
        return bool(window.winfo_exists())
    except tk.TclError:
        return False


def close(window):
    window.tk.call(window.tk.call("wm", "protocol", window._w, "WM_DELETE_WINDOW"))


# --- The setting ----------------------------------------------------------------------


def test_lock_stays_on_until_the_learner_turns_it_off(root):
    assert config.screen_lock_choice() is None and config.screen_lock_on()
    config.set_screen_lock(False)
    assert not config.screen_lock_on()
    config.save_account("anna", "token", user_id=5)  # signing in and out changes nothing
    config.clear_account()
    assert config.screen_lock_choice() is False
    config.set_screen_lock(True)
    assert config.screen_lock_on()


def test_a_session_keeps_the_lock_it_started_with(root):
    guard = ui_common.ScreenGuard(root)
    config.set_screen_lock(False)
    assert guard.locks_the_user() and not guard.allows_unlocked_leave()


@pytest.mark.parametrize("on", [True, False])
def test_start_with_windows_follows_the_setting(root, monkeypatch, on):
    opened = []

    def page(name):
        return lambda window: opened.append(name) or window.after(1, window.quit)

    monkeypatch.setattr(main, "StudyMasterApp", page("study"))
    monkeypatch.setattr(home_app, "FreeHome", page("home"))
    monkeypatch.setattr("sys.argv", ["x", "--lock"])
    config.set_screen_lock(on)
    main._run_window(root, guest_trial=True, allow_lock=True)
    assert opened == ["study" if on else "home"]


def test_start_with_windows_leaves_the_open_page_unlocked(root):
    config.set_screen_lock(False)
    home = home_app.FreeHome(root)
    root.update()
    assert main._lock_for_new_start(root, allow_lock=True) is True  # that start may end
    assert root._free_home is home and not root.attributes("-fullscreen")


def test_blocked_start_does_not_cover_the_screen(root, monkeypatch):
    asked = []
    monkeypatch.setattr(
        start_blocked_app, "resolve", lambda _instance, lock: asked.append(lock) or False
    )
    monkeypatch.setattr("sys.argv", ["x", "--lock"])
    main._resolve_blocked_start(object())
    config.set_screen_lock(False)
    main._resolve_blocked_start(object())
    assert asked == [True, False]


# --- Studying without the lock ----------------------------------------------------------


@pytest.mark.parametrize("way", ["button", "window"])
def test_unlocked_study_page_goes_back_home_at_any_time(root, way):
    config.set_screen_lock(False)
    home = []
    app = main.StudyMasterApp(root, on_finished=lambda: home.append(True))
    root.update()
    assert not root.attributes("-fullscreen") and not root.attributes("-topmost")
    assert app.emergency_button is None and with_text(root, *EMERGENCY) == []
    assert not app._all_done()
    if way == "button":
        with_text(root, "Back to home")[0].invoke()
    else:
        close(root)
    assert home == [True]


def test_locked_study_page_is_unchanged(root, monkeypatch):
    app = main.StudyMasterApp(root)
    root.update()
    warned = []
    monkeypatch.setattr(main.messagebox, "showwarning", lambda *_a, **_k: warned.append(True))
    close(root)
    assert warned == [True] and alive(root)
    assert app.guard.locks_the_user()
    assert with_text(root, *EMERGENCY) == [app.emergency_button]
    assert with_text(root, "Back to home", "Close") == []


def finish_ok(_window, work, on_done, _on_failed):
    on_done(work())


def finish_failed(_window, _work, _on_done, on_failed):
    on_failed(OSError("no connection"))


def open_reading(window):
    return reading_app.ReadingApp(window, locked=True, required=True, on_skip=lambda: None)


def open_listening(window):
    return listening_app.ListeningApp(
        window, language_code="nl", locked=True, required=True, on_skip=lambda: None
    )


@pytest.mark.parametrize(
    "opener, finish",
    [(open_reading, finish_ok), (open_reading, finish_failed), (open_listening, None)],
)
@pytest.mark.parametrize("on", [True, False])
def test_reading_and_listening_show_the_exit_only_while_locked(
    root, monkeypatch, opener, finish, on
):
    monkeypatch.setattr(reading_app.reading_source, "build_test", lambda *_a, **_k: PASSAGE)
    monkeypatch.setattr(ui_common, "run_async", finish)
    monkeypatch.setattr(listening_app.ListeningApp, "_start_content_load", lambda _self: None)
    config.set_screen_lock(on)
    window = tk.Toplevel(root)
    opener(window)
    root.update()
    assert bool(with_text(window, *EMERGENCY)) is on
    if not on:
        close(window)
        assert not alive(window)


@pytest.mark.parametrize("on", [True, False])
def test_vocabulary_can_be_left_only_without_the_lock(root, monkeypatch, on):
    config.set_screen_lock(on)
    app = main.StudyMasterApp(root)
    if on:
        monkeypatch.setattr(ui_common.ScreenGuard, "show_info", lambda *_args: None)
    app.open_vocab_section("nl")
    root.update()
    window = app.vocab_window
    mapped = [w for w in with_text(window, *EMERGENCY) if w.winfo_ismapped()]
    assert bool(mapped) is on
    close(window)
    assert alive(window) is on


def test_closing_the_language_setup_without_a_lock_ends_quietly(root, code):
    code.status = "missing"
    root.after(200, lambda: close(root))
    assert language_setup.run(root) is False
    assert alive(root)


# --- First start and Settings -------------------------------------------------------------


def answer(monkeypatch, value, enrolled=True):
    calls = SimpleNamespace(questions=0, codes=0, startup=0)

    def choose(_parent):
        calls.questions += 1
        return value

    def offer(_parent):
        calls.codes += 1
        return enrolled

    def register():
        calls.startup += 1

    monkeypatch.setattr(emergency_enroll, "_choose_lock", choose)
    monkeypatch.setattr(emergency_enroll, "offer", offer)
    monkeypatch.setattr(install, "register_startup_after_enrollment", register)
    return calls


def counts(calls):
    return calls.questions, calls.codes, calls.startup


def test_new_learner_without_the_lock_needs_no_code_and_is_asked_once(root, code, monkeypatch):
    code.status = "missing"
    calls = answer(monkeypatch, "off")
    emergency_enroll.offer_at_start(root)
    assert counts(calls) == (1, 0, 1)  # the app still opens with Windows
    assert config.screen_lock_choice() is False
    emergency_enroll.offer_at_start(root)
    assert counts(calls) == (1, 0, 1)


def test_new_learner_with_the_lock_sets_a_code(root, code, monkeypatch):
    code.status = "missing"
    calls = answer(monkeypatch, "on")
    emergency_enroll.offer_at_start(root)
    assert counts(calls) == (1, 1, 0) and config.screen_lock_on()


def test_closing_the_question_decides_nothing(root, code, monkeypatch):
    code.status = "missing"
    calls = answer(monkeypatch, "")
    emergency_enroll.offer_at_start(root)
    emergency_enroll.offer_at_start(root)
    assert counts(calls) == (2, 0, 0) and config.screen_lock_choice() is None


@pytest.mark.parametrize("status", ["acknowledged", "unreadable"])
def test_existing_learner_is_not_asked(root, code, monkeypatch, status):
    code.status = status
    calls = answer(monkeypatch, "off")
    emergency_enroll.offer_at_start(root)
    assert counts(calls) == (0, 1, 0) and config.screen_lock_on()


@pytest.mark.parametrize("label, value", [("Lock the screen", "on"), ("Do not lock", "off")])
def test_question_dialog_answers(root, label, value):
    root.after(200, lambda: with_text(root, label)[0].invoke())
    assert emergency_enroll._choose_lock(root) == value


@pytest.mark.parametrize("asked", [True, False])
def test_startup_shortcut_without_a_code_needs_the_choice(
    root, code, monkeypatch, tmp_path, asked
):
    code.status = "missing"
    created = []
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(install, "is_release_candidate_smoke", lambda: False)
    production = dataclasses.replace(
        config.environment_identity(), runtime_environment="production"
    )
    monkeypatch.setattr(install.config, "data_dir", lambda: str(tmp_path / "data"))
    monkeypatch.setattr(config, "environment_identity", lambda: production)
    monkeypatch.setattr(install, "_startup_link_exists", lambda: False)
    monkeypatch.setattr(config, "installed_exe", lambda: "app.exe")
    monkeypatch.setattr(install, "register_startup", created.append)
    if asked:
        config.set_screen_lock(False)
    assert install.register_startup_after_enrollment() is asked
    assert created == (["app.exe"] if asked else [])


def test_settings_turn_the_lock_off_and_on(root, code, monkeypatch):
    home = home_app.FreeHome(root)
    home._open_settings()
    dialog = home._settings_dialog
    box = with_text(dialog, "Turn on the screen lock")[0]
    code_button = with_text(dialog, "Emergency code")[0]
    assert box.get() and code_button.master.winfo_manager()

    box.toggle()
    assert config.screen_lock_choice() is False and not code_button.master.winfo_manager()

    # Without a code the lock cannot come back.
    code.status = "missing"
    monkeypatch.setattr(emergency_enroll, "offer", lambda _parent: False)
    box.toggle()
    assert not box.get() and config.screen_lock_choice() is False

    monkeypatch.setattr(emergency_enroll, "offer", lambda _parent: True)
    box.toggle()
    assert box.get() and config.screen_lock_choice() is True
    assert code_button.master.winfo_manager()
