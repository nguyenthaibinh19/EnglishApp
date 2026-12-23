"""The learner's own language: asked first, changed at any time, never reverted by sync."""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

import pytest

import config
import dictionary
import language_setup
import ui_common
import ui_foundation
from account_local_store import AccountLocalStore
from account_prefs import preferences_conflict, preferences_dirty, sync_preferences_once

VIETNAMESE = re.compile("[ăâđêôơưàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]", re.I)


@pytest.fixture
def root():
    window = tk.Tk()
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass


@pytest.fixture
def settings(tmp_path, monkeypatch):
    (tmp_path / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(config, "SETTINGS_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    config.reload()
    return tmp_path


class FakeServer:
    """One account's preferences with the server's revision rule."""

    def __init__(self, values, revision):
        self.values, self.revision = dict(values), revision

    def get_preferences(self):
        return {"values": dict(self.values), "revision": self.revision}

    def put_preferences(self, *, values, expected_revision):
        assert expected_revision == self.revision
        self.values, self.revision = {**self.values, **values}, self.revision + 1
        return self.get_preferences()


REMOTE = {
    "study_languages": ["nl", "de"],
    "native": "vi",
    "reading_level": "B1",
    "activities": {"reading": True, "listening": True},
}


def texts(widget):
    for child in widget.winfo_children():
        try:
            value = child.cget("text")
        except (tk.TclError, ValueError, AttributeError):
            value = ""
        if isinstance(value, str) and value.strip():
            yield value
        yield from texts(child)


def test_first_sync_keeps_the_language_picked_at_setup(settings):
    config.save_account("alice", "tok", user_id=1)
    config.save_language_choices("en", ["nl"])
    store = AccountLocalStore(1, data_root=str(settings))
    server = FakeServer(REMOTE, revision=7)

    sync_preferences_once(store, server)

    assert config.native_code() == "en"
    assert server.values["native"] == "en"
    # Everything else the account had is kept.
    assert server.values["study_languages"] == ["nl", "de"]
    assert config.study_codes() == ["nl", "de"]
    assert not preferences_dirty(store)
    assert not preferences_conflict(store)

    # Only the first sync is special: later the account leads again.
    server.values["native"], server.revision = "vi", server.revision + 1
    sync_preferences_once(store, server)
    assert config.native_code() == "vi"
    store.close()


def test_setup_choice_of_one_account_does_not_reach_another(settings):
    config.save_account("alice", "tok", user_id=1)
    config.save_language_choices("en", ["nl"])
    config.save_account("bob", "tok", user_id=2)
    store = AccountLocalStore(2, data_root=str(settings))
    server = FakeServer(REMOTE, revision=3)
    sync_preferences_once(store, server)
    assert (server.values["native"], server.revision) == ("vi", 3)
    assert config.native_code() == "vi"
    store.close()


def test_changing_the_language_is_sent_and_not_reverted(settings, monkeypatch):
    import study_data

    config.save_account("alice", "tok", user_id=1)
    store = AccountLocalStore(1, data_root=str(settings))
    server = FakeServer(REMOTE, revision=3)
    sync_preferences_once(store, server)
    monkeypatch.setattr(study_data, "is_signed_in", lambda: True)
    monkeypatch.setattr(study_data, "active_account_store", lambda: store)

    config.set_native("en")
    sync_preferences_once(store, server)
    sync_preferences_once(store, server)

    assert config.native_code() == "en"
    assert server.values["native"] == "en"
    assert not preferences_conflict(store)
    store.close()


@pytest.mark.parametrize("by", ["settings", "sync"])
def test_home_changes_completely(root, settings, by):
    from home_app import FreeHome

    config.save_language_choices("vi", ["nl", "de"])
    home = FreeHome(root)
    home._open_settings()
    home._open_bank("nl")
    assert any(VIETNAMESE.search(text) for text in texts(root))
    if by == "settings":
        pick = next(
            w
            for w in walk(home._settings_dialog)
            if type(w).__name__ == "CTkOptionMenu" and w.get() == "Tiếng Việt"
        )
        pick._command("English")
        assert home.bank_window.winfo_exists()
    else:
        config.set_native("en")
        home._close_bank()  # a list opened earlier keeps its language until reopened
        home._apply_sync_status("Synced", "")
    root.update()

    data = {"Tiếng Việt"} | word_texts()
    left = [t for t in texts(root) if VIETNAMESE.search(t) and t not in data]
    assert not left, "\n".join(left)
    assert home.settings_button.cget("text") == "Settings"
    assert home.language_label.cget("text") == "Dutch"
    assert home._settings_dialog.winfo_exists()

    config.set_native("vi")
    home.refresh()
    assert home.settings_button.cget("text") == "Cài đặt"
    assert home.add_word_button.cget("text") == "Thêm từ"


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def word_texts() -> set:
    from study_data import open_study_data

    return {str(entry.get("meaning")) for entry in open_study_data("nl").vocab.vocab}


def test_study_page_changes_completely(root, settings, monkeypatch):
    from main import StudyMasterApp

    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    config.save_language_choices("vi", ["nl"])
    app = StudyMasterApp(root)
    app.native_var.set("English")
    app._on_native_selected()
    left = [t for t in texts(app._shell) if VIETNAMESE.search(t)]
    assert left == []

    # The same page follows a change that came from another device.
    config.set_native("vi")
    app._refresh_sync_status()
    assert app.native_var.get() == "Tiếng Việt"
    assert "Bạn muốn học gì?" in list(texts(app._shell))


def test_setup_asks_for_the_learners_language_first(root, settings, monkeypatch):
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    seen = {}

    def button(text):
        return next(
            w
            for w in walk(root)
            if type(w).__name__ == "CTkButton" and w.cget("text") == text
        )

    def drive():
        try:
            box = next(w for w in walk(root) if isinstance(w, ttk.Combobox))
            seen["study first"] = box.winfo_ismapped()
            button("English").invoke()
            root.update()
            seen["study second"] = box.winfo_ismapped()
            seen["names"] = list(box.cget("values"))
            box.set("Dutch")
            box.event_generate("<<ComboboxSelected>>")
            root.update()
            # Going back and changing it keeps the study language.
            button("Change your language").invoke()
            button("Tiếng Việt").invoke()
            root.update()
            seen["chosen"] = "Tiếng Hà Lan" in list(texts(root))
            button("Bắt đầu").invoke()
        except Exception as error:  # noqa: BLE001 - leave the main loop first
            seen["error"] = error
            root.quit()

    root.after(200, drive)
    assert language_setup.run(root) is True, seen.get("error")
    assert seen["study first"] == 0
    assert seen["study second"] == 1
    assert "Dutch" in seen["names"] and "Tiếng Hà Lan" not in seen["names"]
    assert seen["chosen"]
    assert config.native_code() == "vi"
    assert config.study_codes() == ["nl"]


def test_wheel_never_changes_a_combobox_answer(root):
    ui_common.apply_theme(root)
    assert not root.bind_class("TCombobox", "<MouseWheel>")


def test_one_wheel_notch_moves_a_page_clearly_on_windows(root, monkeypatch):
    root.geometry("400x300+0+0")
    monkeypatch.setattr("sys.platform", "win32")
    page = ui_foundation.ctk_scrollable(root)
    page.pack(fill=tk.BOTH, expand=True)
    inside = tk.Frame(page, height=2000, width=100)
    inside.pack()
    for _ in range(5):
        root.update()
    event = tk.Event()
    event.widget, event.delta = inside, -120
    page._mouse_wheel_all(event)
    assert page._parent_canvas.canvasy(0) >= 60


def test_reading_defaults_follow_the_learners_language(settings):
    import reading_schema
    from reading_app import _in_own_language

    defaults = [*reading_schema._TITLES.values(), "Câu hỏi"]
    defaults += [option["text"] for option in reading_schema.TRUE_FALSE_OPTIONS]
    config.set_native("en")
    assert [text for text in map(_in_own_language, defaults) if VIETNAMESE.search(text)] == []
    assert _in_own_language("De fiets van Anna") == "De fiets van Anna"
    config.set_native("vi")
    assert [_in_own_language(text) for text in defaults] == defaults


def sign_in(root, monkeypatch, picks):
    """Drive the first-run sign-in window: pick buttons, then sign in."""
    import account_client
    import account_sync_bootstrap
    import setup_wizard

    monkeypatch.setattr(account_client, "login_session", lambda _u, _p: ("tok", 1))
    monkeypatch.setattr(account_sync_bootstrap, "maybe_start_account_sync", lambda: None)
    monkeypatch.setattr(
        ui_common, "run_async", lambda _w, work, on_ok, _on_err: on_ok(work())
    )
    seen = {"screens": []}

    def press(text):
        next(
            w
            for w in walk(root)
            if type(w).__name__ == "CTkButton" and w.cget("text") == text
        ).invoke()
        root.update()

    def drive():
        try:
            seen["screens"].append(list(texts(root)))
            for pick in picks:
                press(pick)
                seen["screens"].append(list(texts(root)))
            for box in [w for w in walk(root) if type(w).__name__ == "CTkEntry"]:
                box.insert(0, "alice")
            press("Sign in" if config.native_code() == "en" else "Đăng nhập")
        except Exception as error:  # noqa: BLE001 - leave the main loop first
            seen["error"] = error
            root.quit()

    root.after(200, drive)
    assert setup_wizard.run(root) is True, seen.get("error")
    return seen["screens"]


def test_own_language_is_asked_before_signing_in(root, settings, monkeypatch):
    asked, form = sign_in(root, monkeypatch, ["English"])
    assert "What is your language?" in asked and "Bạn dùng tiếng nào?" in asked
    assert "Sign in" not in asked and "Đăng nhập" not in asked
    assert "Welcome back." in form
    assert {t for t in form if VIETNAMESE.search(t)} == {"Tiếng Việt"}

    # The sync that starts with the sign-in must not bring the old language back.
    store = AccountLocalStore(1, data_root=str(settings))
    server = FakeServer(REMOTE, revision=7)
    sync_preferences_once(store, server)
    assert config.native_code() == "en"
    assert server.values["native"] == "en"
    assert config.study_codes() == ["nl", "de"]
    store.close()


def test_sign_in_window_can_switch_language_and_asks_only_once(root, settings, monkeypatch):
    config.choose_native_before_login("vi")
    first, second = sign_in(root, monkeypatch, ["English"])
    assert "Chào mừng quay lại." in first
    assert "Welcome back." in second
    assert config.native_code() == "en"


def test_sign_in_problems_follow_the_learners_language(settings):
    from setup_wizard import _login_problem

    wrong, other = "Sai tên tài khoản hoặc mật khẩu.", "Lỗi máy chủ tạm thời."
    config.choose_native_before_login("en")
    assert _login_problem(wrong) == "Wrong username or password."
    assert not VIETNAMESE.search(_login_problem(other))
    assert _login_problem("Could not connect.") == "Could not connect."
    config.choose_native_before_login("vi")
    assert (_login_problem(wrong), _login_problem(other)) == (wrong, other)
