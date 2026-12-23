"""Presentation tokens and Today corrections. No SRS writes."""

from __future__ import annotations

import tkinter as tk

import pytest

import ui_foundation


@pytest.fixture
def tk_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    try:
        root.destroy()
    except tk.TclError:
        pass


def test_today_nav_uses_real_plan(tk_root, monkeypatch):
    from daily_study import DailyStudyPlan
    from home_app import FreeHome

    plan = DailyStudyPlan(
        language_code="nl",
        vocab_total=4,
        due_review_count=1,
        new_word_count=3,
        future_review_count=0,
        attention_word_count=0,
        planned_vocab_count=4,
        reading_enabled=False,
        listening_enabled=False,
    )
    monkeypatch.setattr("home_app.plan_for_language", lambda _code: plan)
    monkeypatch.setattr("home_app.config.native_code", lambda: "en")
    monkeypatch.setattr(
        "home_app.config.environment_identity",
        lambda: type(
            "I",
            (),
            {
                "display_title": lambda self, name: name,
                "runtime_environment": "development",
                "rc_smoke": False,
            },
        )(),
    )
    home = FreeHome(tk_root)
    try:
        assert "4" in home.plan_headline.cget("text")
        assert "1" in home.plan_support.cget("text")
        assert "minute" not in home.plan_support.cget("text").lower()
        assert "streak" not in home.plan_support.cget("text").lower()
        assert home.environment_label.cget("text") == "DEVELOPMENT"
        assert home.environment_label.winfo_manager() == "pack"
        assert home.start_button.cget("text")
        assert "Settings" in home.settings_button.cget("text")
        assert "Add word" in home.add_word_button.cget("text")
        state = {"reading": False, "listening": False}
        monkeypatch.setattr("home_app.config.activity_enabled", lambda name: state[name])
        home._open_settings()
        assert home._settings_dialog is not None
        assert home.account_panel.frame.winfo_exists()
        assert home._settings_account_panel is not home.account_panel
        assert home._settings_account_panel.on_refreshed is None
        assert home._listening_var.get() is False
        state["listening"] = True
        home._sync_settings_controls()
        assert home._listening_var.get() is True
        seen = {"n": 0}

        def counting(_code):
            seen["n"] += 1
            return plan

        monkeypatch.setattr("home_app.plan_for_language", counting)

        def refuse_network(*_args, **_kwargs):
            raise AssertionError("plan refresh must not open a network request")

        monkeypatch.setattr("urllib.request.urlopen", refuse_network)
        home._apply_sync_status("Synced", "local catch-up")
        assert seen["n"] >= 1
        poller = home._sync_status_poller
        home._on_account_session_changed()
        assert home._sync_status_poller is poller
        home._invalidate_owned_callbacks()
        frozen = seen["n"]
        home._apply_sync_status("Synced", "after destroy")
        assert seen["n"] == frozen
        calls = []
        home._owned_callbacks = True
        home._open_vocabulary = lambda: calls.append("words")
        home._add_words = lambda: calls.append("add")
        home._open_progress = lambda: calls.append("you")
        home._open_mistake_book = lambda: calls.append("mistakes")
        home.words_nav_button.configure(command=home._open_vocabulary)
        home.add_word_button.configure(command=home._add_words)
        home.you_button.configure(command=home._open_progress)
        home.mistake_button.configure(command=home._open_mistake_book)
        home.words_nav_button.invoke()
        home.add_word_button.invoke()
        home.you_button.invoke()
        home.mistake_button.invoke()
        assert calls == ["words", "add", "you", "mistakes"]
    finally:
        home._stop_sync_status_polling()


def test_environment_badge_hides_production_and_marks_the_others():
    dev = type("I", (), {"runtime_environment": "development", "rc_smoke": False})()
    staging = type("I", (), {"runtime_environment": "staging", "rc_smoke": False})()
    production = type("I", (), {"runtime_environment": "production", "rc_smoke": False})()
    rc = type("I", (), {"runtime_environment": "production", "rc_smoke": True})()
    assert ui_foundation.environment_badge(dev) == "DEVELOPMENT"
    assert ui_foundation.environment_badge(staging) == "STAGING"
    assert ui_foundation.environment_badge(production) == ""
    assert ui_foundation.environment_badge(rc) == "RC TEST"
    broken = type(
        "I",
        (),
        {"runtime_environment": "production", "rc_smoke": False, "identity_error": "bad"},
    )()
    assert ui_foundation.environment_badge(broken) == "ENVIRONMENT ERROR"


def test_ctk_option_menu_cleanup_removes_only_destroyed_dropdown_callbacks(tk_root):
    from customtkinter.windows.widgets.scaling.scaling_tracker import ScalingTracker

    win_live = tk.Toplevel(tk_root)
    win_live.withdraw()
    var_live = tk.StringVar(value="a")
    live_menu = ui_foundation.ctk_option_menu(win_live, variable=var_live, values=("a", "b"))
    live_menu.pack()
    live_dropdown = live_menu._dropdown_menu
    live_cb = live_dropdown._set_scaling

    for _ in range(3):
        win_temp = tk.Toplevel(tk_root)
        win_temp.withdraw()
        var_temp = tk.StringVar(value="x")
        temp_menu = ui_foundation.ctk_option_menu(win_temp, variable=var_temp, values=("x", "y"))
        temp_menu.pack()
        temp_dropdown = temp_menu._dropdown_menu
        temp_cb = temp_dropdown._set_scaling
        tk_root.update()
        win_temp.destroy()
        tk_root.update()
        remaining = [
            cb
            for cbs in ScalingTracker.window_widgets_dict.values()
            for cb in cbs
        ]
        assert not any(
            cb == temp_cb and getattr(cb, "__self__", None) is temp_dropdown
            for cb in remaining
        )
        assert any(
            cb == live_cb and getattr(cb, "__self__", None) is live_dropdown
            for cb in remaining
        )

    # Scaling update must succeed with zero TclError after temp windows are destroyed.
    ScalingTracker.update_scaling_callbacks_all()
    win_live.destroy()


def test_sync_status_kinds_cover_required_states():
    assert ui_foundation.sync_status_kind("Offline") == "offline"
    assert ui_foundation.sync_status_kind("Pending") == "pending"
    assert ui_foundation.sync_status_kind("Conflict / Action required") == "conflict"
    assert ui_foundation.sync_status_kind("Server Sync unavailable") == "error"
    assert ui_foundation.sync_status_kind("Synced") == "synced"
    assert ui_foundation.sync_status_kind("Guest / Disabled") == "guest"


