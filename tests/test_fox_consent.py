"""The fox comes only after a clear yes that can be read. Everything else means no."""

from __future__ import annotations

import builtins
import json
import tkinter as tk
from types import SimpleNamespace

import pytest

import config
import dictionary
import emergency_credential
import fox_companion
import fox_reminder
import home_app
import main
import tray_icon
import updater
import windows_desktop


class Icon:
    removed = False

    def remove(self):
        self.removed = True

    def take_foreground(self):
        pass


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A PC with a usable emergency code, a notification area and v1.7.0 settings."""
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    monkeypatch.setattr(emergency_credential, "status", lambda: "acknowledged")
    monkeypatch.setattr(emergency_credential, "lock_allowed", lambda: True)
    monkeypatch.setattr(windows_desktop, "idle_seconds", lambda: 0.0)
    monkeypatch.setattr(windows_desktop, "may_interrupt", lambda: True)
    monkeypatch.setattr(fox_companion.FoxCompanion, "_in_app", lambda self: False)
    monkeypatch.setattr(main, "_closed_for_new_start", False)
    icons = []
    monkeypatch.setattr(tray_icon, "add", lambda *args: icons.append(Icon()) or icons[-1])
    config.save_language_choices("vi", ["nl"])
    return SimpleNamespace(icons=icons, path=config._settings_path(), monkeypatch=monkeypatch)


@pytest.fixture
def root(pc):
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    yield window
    if alive(window):
        window.destroy()


def alive(window):
    try:
        return bool(window.winfo_exists())
    except tk.TclError:
        return False


def close(window):
    window.tk.call(window.tk.call("wm", "protocol", window._w, "WM_DELETE_WINDOW"))


def open_app(root, *, locked=False):
    """The end of ``main._run_window``, with the question already due."""
    if locked:
        main.StudyMasterApp(root)
    else:
        home_app.FreeHome(root)
    fox_companion.start(root, lambda: main._close_window_for_new_start(root))
    companion = root._fox_companion
    if companion._question_job is not None:
        root.after_cancel(companion._question_job)
        companion._ask_on_home()
    return companion


def press(dialog, text):
    pending = [dialog]
    while pending:
        widget = pending.pop()
        pending.extend(widget.winfo_children())
        try:
            if widget.cget("text") == text and hasattr(widget, "invoke"):
                widget.invoke()
                return
        except (tk.TclError, ValueError, AttributeError):
            pass
    raise AssertionError(f"no button {text!r}")


def saved(pc):
    with open(pc.path, encoding="utf-8") as file:
        return json.load(file)


def deny_reading(pc):
    real = builtins.open

    def denied(file, *args, **kwargs):
        if str(file) == pc.path:
            raise PermissionError(13, "denied", str(file))
        return real(file, *args, **kwargs)

    pc.monkeypatch.setattr(builtins, "open", denied)
    return lambda: pc.monkeypatch.setattr(builtins, "open", real)


YES, LATER = "Bật cáo nhắc từ", "Để sau"


# ---------- the question ----------


def test_nothing_happens_before_an_answer(root, pc):
    companion = open_app(root)
    assert companion._question.winfo_exists()
    assert companion._timer is None and not pc.icons
    assert not companion.call()
    companion._due()
    assert companion._visit is None and companion._timer is None
    close(root)
    assert not alive(root)
    assert fox_reminder.SETTINGS_KEY not in saved(pc)


def test_yes_turns_it_on_every_30_minutes(root, pc):
    companion = open_app(root)
    press(companion._question, YES)
    root.update()
    assert saved(pc)[fox_reminder.SETTINGS_KEY]["enabled"] is True
    assert fox_reminder.read_settings().minutes == 30
    assert len(pc.icons) == 1 and companion._timer is not None
    assert root.state() == "normal"
    close(root)
    assert root.state() == "withdrawn"


def test_later_keeps_it_off_and_is_not_asked_again(root, pc):
    companion = open_app(root)
    press(companion._question, LATER)
    root.update()
    assert saved(pc)[fox_reminder.SETTINGS_KEY]["enabled"] is False
    assert companion._timer is None and not pc.icons
    root._fox_companion = None
    assert open_app(root)._question is None  # the next start
    close(root)
    assert not alive(root)


@pytest.mark.parametrize("how", ["close", "escape", "enter then close"])
def test_closing_the_question_enables_nothing(root, pc, how):
    companion = open_app(root)
    dialog = companion._question
    dialog.focus_force()
    root.update()
    if how == "enter then close":
        dialog.event_generate("<Return>")
        root.update()
        assert dialog.winfo_exists()  # no button is preselected
    if how == "escape":
        dialog.event_generate("<Escape>")
    if dialog.winfo_exists():
        dialog.destroy()
    root.update()
    assert fox_reminder.read_settings().unanswered
    assert companion._timer is None and not pc.icons and root.state() == "normal"


def test_the_answer_stays_on_this_pc(root, pc):
    import account_prefs

    fox_reminder.set_enabled(True)
    assert "fox" not in json.dumps(account_prefs.collect_local_account_preferences())
    config.save_account("anna", "token", user_id=5)
    config.clear_account()
    assert fox_reminder.read_settings().enabled


def test_an_answer_that_cannot_be_saved_is_not_pretended(root, pc):
    companion = open_app(root)
    dialog = companion._question
    allow = deny_reading(pc)
    press(dialog, YES)
    assert dialog.winfo_exists()
    allow()
    assert fox_reminder.read_settings().unanswered and not pc.icons
    press(dialog, YES)
    root.update()
    assert fox_reminder.read_settings().enabled


def test_it_speaks_english(root, pc):
    config.set_native("en")
    companion = open_app(root)
    press(companion._question, "Maybe later")
    assert not fox_reminder.read_settings().enabled


# ---------- all four combinations with the screen lock ----------


@pytest.mark.parametrize("fox", [True, False], ids=["fox on", "fox off"])
@pytest.mark.parametrize("lock", [True, False], ids=["lock on", "lock off"])
def test_lock_and_fox_are_independent(root, pc, lock, fox):
    config.set_screen_lock(lock)
    fox_reminder.set_enabled(fox)
    assert config.screen_lock_on() is lock
    open_app(root, locked=True)
    study = root._study_master
    assert updater.session_locked(root) is lock
    assert not root._fox_companion.call()  # never during study
    study.quit_all()
    assert alive(root) is fox
    if fox:
        assert root.state() == "withdrawn"


@pytest.mark.parametrize("fox", [True, False, None], ids=["fox on", "fox off", "not asked"])
@pytest.mark.parametrize("lock", [True, False], ids=["lock on", "lock off"])
def test_emergency_exit_always_ends_the_app(root, pc, lock, fox):
    config.set_screen_lock(lock)
    if fox is not None:
        fox_reminder.set_enabled(fox)
    companion = open_app(root, locked=True)
    root._study_master._force_emergency_terminate()
    assert not alive(root) and companion._question is None


def test_turning_the_fox_off_lets_the_window_close_again(root, pc):
    fox_reminder.set_enabled(True)
    open_app(root)
    fox_reminder.set_enabled(False)
    fox_companion.settings_changed(root)
    assert pc.icons[0].removed
    close(root)
    assert not alive(root)


@pytest.mark.parametrize("answer", [YES, LATER, None])
def test_after_a_locked_session_the_question_comes_when_the_screen_is_free(root, pc, answer):
    companion = open_app(root, locked=True)
    assert updater.session_locked(root) and companion._question is None
    root._study_master.quit_all()
    assert not updater.session_locked(root) and companion._question.winfo_exists()
    assert root.state() == "withdrawn"
    if answer:
        press(companion._question, answer)
    else:
        companion._question.destroy()
    for _ in range(3):
        if alive(root):
            root.update()
    assert alive(root) is (answer == YES)


# ---------- settings that cannot be trusted ----------


def test_a_valid_old_document_is_asked_and_stays_as_it_is(root, pc):
    before = open(pc.path, "rb").read()
    assert fox_reminder.read_settings().unanswered
    assert config.screen_lock_on()  # v1.7.0 always locked
    assert open(pc.path, "rb").read() == before


@pytest.mark.parametrize("content", ['{"fox_reminder": {"ena', "[]", "", "null"])
def test_a_damaged_file_means_no_and_is_kept(root, pc, content):
    fox_reminder.set_enabled(True)
    with open(pc.path, "w", encoding="utf-8") as file:
        file.write(content)
    now = fox_reminder.read_settings()
    assert not now.enabled and not now.unanswered and not now.readable
    for change in (
        lambda: fox_reminder.set_enabled(True),
        lambda: fox_reminder.set_minutes(15),
        fox_reminder.rest_today,
    ):
        with pytest.raises(OSError):
            change()
    companion = open_app(root)
    assert companion._question is None and not pc.icons and not companion.call()
    with open(pc.path, encoding="utf-8") as file:
        assert file.read() == content


@pytest.mark.parametrize("value", ["yes", 1, None, [], "true"])
def test_a_wrong_type_is_not_a_yes(pc, value):
    with config.edit_settings() as payload:
        payload[fox_reminder.SETTINGS_KEY] = {"enabled": value}
    now = fox_reminder.read_settings()
    assert not now.enabled and not now.unanswered


@pytest.mark.parametrize("value", ["on", 1, None, [True]])
def test_a_wrong_table_is_not_a_yes(pc, value):
    with config.edit_settings() as payload:
        payload[fox_reminder.SETTINGS_KEY] = value
    now = fox_reminder.read_settings()
    assert not now.enabled and not now.unanswered


def test_a_choice_lost_with_a_damaged_file_is_not_a_yes(pc):
    fox_reminder.set_enabled(False)
    with open(pc.path, "w", encoding="utf-8") as file:
        file.write("{")
    config.set_language("nl")  # an unrelated change replaces the damaged file
    now = fox_reminder.read_settings()
    assert now.readable and not now.enabled and not now.unanswered


def test_an_explicit_no_survives_a_read_failure(pc):
    fox_reminder.set_enabled(False)
    allow = deny_reading(pc)
    assert not fox_reminder.read_settings().enabled
    allow()
    now = fox_reminder.read_settings()
    assert now.readable and not now.enabled and not now.unanswered


def test_a_running_fox_stops_while_settings_cannot_be_read_and_recovers(root, pc):
    fox_reminder.set_enabled(True)
    companion = open_app(root)
    assert companion.call()
    allow = deny_reading(pc)
    root.after_cancel(companion._watch_job)
    companion._watch()
    assert companion._visit is None  # an open visit ends
    companion._due()  # an already scheduled callback
    assert companion._visit is None and not companion.call()
    assert companion._timer is not None  # looks again later
    allow()
    companion.apply_settings()
    companion._due()
    assert companion._visit is not None and len(pc.icons) == 1


def test_a_scheduled_visit_respects_a_later_no(root, pc):
    fox_reminder.set_enabled(True)
    companion = open_app(root)
    fox_reminder.set_enabled(False)  # without telling the companion
    companion._due()
    assert companion._visit is None and companion._timer is None


def test_settings_show_that_a_change_was_not_saved(root, pc):
    fox_reminder.set_enabled(False)
    open_app(root)
    home = root._free_home
    home._open_settings()
    allow = deny_reading(pc)
    box = _checkbox(home._settings_dialog, "Cho cáo mang từ ra màn hình")
    box.toggle()
    assert not box.get()
    assert _has_text(home._settings_dialog, fox_reminder.not_saved_text())
    allow()
    box.toggle()
    assert box.get() and fox_reminder.read_settings().enabled and len(pc.icons) == 1
    assert not _has_text(home._settings_dialog, fox_reminder.not_saved_text())


def _all(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _all(child)


def _checkbox(parent, text):
    from customtkinter import CTkCheckBox

    return next(w for w in _all(parent) if isinstance(w, CTkCheckBox) and w.cget("text") == text)


def _has_text(parent, text):
    from customtkinter import CTkLabel

    return any(isinstance(w, CTkLabel) and w.cget("text") == text for w in _all(parent))
