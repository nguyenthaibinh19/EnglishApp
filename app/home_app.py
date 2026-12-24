"""Home Dashboard v1 — FreeHome learning dashboard.

Uses DailyStudyPlan (Phase 9) and launches StudyMaster/StudySession (Phase 10).
No ScreenGuard. No learning-algorithm logic in the UI.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import ai_notice
import customtkinter as ctk
import brand
import config
import distribution
import fox_companion
import fox_reminder
import street_scene
import ui_common
import ui_foundation
from ctk_keyboard import bind_activation

# Home-only. CTk's DPI path expects a CTk root (it calls
# block_update_dimensions_event). This window stays tk.Tk, so automatic
# scaling stays off and the 560×600 client is not sized twice.
ctk.deactivate_automatic_dpi_awareness()
ctk.set_appearance_mode("light")
from daily_study import plan_for_language
from home_viewmodel import HomeViewModel, build_home_view_model


class _ShortcutCard(ctk.CTkFrame):
    """Two-line destination. Title and subtitle use different type sizes."""

    def __init__(self, parent, title: tuple, subtitle: tuple, command):
        super().__init__(
            parent,
            fg_color=ui_foundation.COLOR_CARD,
            corner_radius=16,
            border_width=0,
        )
        self._command = command
        self._title = ctk.CTkLabel(
            self,
            text="",
            font=ui_foundation.ctk_font(15, "bold"),
            text_color=ui_foundation.COLOR_TEXT,
            fg_color=ui_foundation.COLOR_CARD,
            anchor="w",
        )
        self._title.pack(anchor="w", padx=16, pady=(12, 0))
        self._subtitle = ctk.CTkLabel(
            self,
            text="",
            font=ui_foundation.ctk_font(12),
            text_color=ui_foundation.COLOR_MUTED,
            fg_color=ui_foundation.COLOR_CARD,
            anchor="w",
        )
        self._subtitle.pack(anchor="w", padx=16, pady=(0, 12))
        ui_foundation.bilingual(self._title, *title)
        ui_foundation.bilingual(self._subtitle, *subtitle)
        for widget in (self, self._title, self._subtitle):
            widget.bind("<Button-1>", self._on_click, add="+")

        def fire(_event=None):
            self.invoke()
            return "break"

        for widget in (self._title, self._subtitle):
            widget.bind("<Return>", fire, add="+")
            widget.bind("<space>", fire, add="+")
        bind_activation(self)

    def _on_click(self, _event=None):
        if self._command is not None:
            self._command()

    def invoke(self):
        self._on_click()

    def cget(self, attribute_name: str):
        if attribute_name == "text":
            return self._title.cget("text")
        return super().cget(attribute_name)

    def configure(self, **kwargs):
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if kwargs:
            super().configure(**kwargs)


class FreeHome:
    """Manual-launch dashboard: plan preview + start study + quick actions."""

    _shown_native = ""  # the language the static texts were drawn in

    def __init__(self, root: tk.Tk):
        ui_common.reset_window(root)
        self.root = root
        root._free_home = self  # a later --lock start turns this page into the locked one
        self.bank_window = None
        self.mistake_window = None
        self.progress_window = None
        self._owned_callbacks = True
        self._refresh_after_id = None
        self._plan = None
        self._view: HomeViewModel | None = None

        self.root.title(brand.NAME)
        brand.set_window_icon(root)
        ui_foundation.size_window(self.root, 560, 690)
        self.root.minsize(500, 600)
        self.root.resizable(True, True)
        ui_foundation.paint_root(root)
        ui_common.apply_theme(root)
        self.root.protocol(
            "WM_DELETE_WINDOW", lambda: fox_companion.close_window(self.root)
        )
        self._settings_dialog = None
        self._settings_account_panel = None
        self._reading_var = None
        self._listening_var = None
        self._settings_vocab_conflict_btn = None
        self._settings_prefs_conflict_btn = None
        self._settings_guest_import_btn = None
        self._vocab_conflict_window = None
        self._prefs_conflict_window = None
        self._guest_import_window = None
        self._refreshing_visible_account = False
        self._in_plan_refresh = False
        self._library_app = None
        self._progress_app = None

        shell = ctk.CTkFrame(root, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        shell.pack(fill=tk.BOTH, expand=True)

        # A white bar along the foot of the window, under the street.
        foot = ctk.CTkFrame(shell, fg_color=ui_foundation.COLOR_CARD, corner_radius=0)
        foot.pack(side=tk.BOTTOM, fill=tk.X)
        nav = ctk.CTkFrame(foot, fg_color=ui_foundation.COLOR_CARD, corner_radius=0, height=52)
        nav.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=(4, 12))
        self._shown_native = config.native_code()
        self.today_button = self._nav_button(
            nav, "", self.refresh, selected=True
        )
        self.words_nav_button = self._nav_button(
            nav, "", self._open_vocabulary
        )
        self.you_button = self._nav_button(
            nav, "", self._open_progress
        )
        self.settings_button = self._nav_button(
            nav, "", self._open_settings
        )
        for button in (
            self.today_button,
            self.words_nav_button,
            self.you_button,
            self.settings_button,
        ):
            button.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)

        meta = ctk.CTkFrame(foot, fg_color=ui_foundation.COLOR_CARD, corner_radius=0)
        meta.pack(side=tk.BOTTOM, fill=tk.X, padx=24, pady=(8, 2))

        content = ctk.CTkFrame(shell, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        content.pack(fill=tk.X, padx=24, pady=(16, 0))
        self.street = street_scene.add_street(shell)
        if self.street is not None:
            self.street.pack(fill=tk.BOTH, expand=True)

        header = ctk.CTkFrame(content, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        header.pack(fill=tk.X)
        ui_foundation.ctk_brand_mark(header).pack(side=tk.LEFT)
        self.environment_label = ui_foundation.ctk_badge(header, "")
        badge = ui_foundation.environment_badge(config.environment_identity())
        if badge:
            self.environment_label.configure(text=badge)
            self.environment_label.pack(side=tk.LEFT, padx=(10, 0))
        self.change_lang_button = ui_foundation.ctk_secondary_button(
            header,
            "",
            self._change_language,
            height=28,
            font_size=12,
            width=56,
            corner_radius=14,
        )
        self.change_lang_button.pack(side=tk.RIGHT)
        self.language_label = ui_foundation.ctk_label(header, "", muted=True)
        self.language_label.pack(side=tk.RIGHT, padx=(0, 10))

        # The fox sits on the edge of today's card, as it does on the website.
        hero = ctk.CTkFrame(content, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        hero.pack(fill=tk.X, pady=(18, 0))
        fox = brand.pixel_label(
            hero, "fox.png", scale=4, bg=ui_foundation.COLOR_BG
        )
        if fox is not None:
            fox.pack(side=tk.RIGHT, anchor="s", padx=(12, 20))
        self.greeting_label = ui_foundation.ctk_label(hero, "", size=30, weight="bold")
        self.greeting_label.pack(anchor="w", pady=(6, 0))
        self.tagline = ui_foundation.ctk_label(hero, "", size=14, muted=True)
        self.tagline.pack(anchor="w", pady=(0, 12))

        self.plan_card = ui_foundation.ctk_card(content, corner_radius=18)
        self.plan_card.pack(fill=tk.X)
        self.plan_headline = ui_foundation.ctk_label(
            self.plan_card, "", size=20, weight="bold", wraplength=440
        )
        self.plan_headline.pack(anchor="w", padx=24, pady=(20, 0))
        self.plan_support = ui_foundation.ctk_label(
            self.plan_card, "", size=13, muted=True, wraplength=440
        )
        self.plan_support.pack(anchor="w", padx=24, pady=(4, 14))
        self.start_button = ui_foundation.ctk_primary_button(
            self.plan_card,
            config.ui("Bắt đầu học", "Start learning"),
            self._start_study,
            height=48,
            font_size=15,
        )
        self.start_button.pack(fill=tk.X, padx=24, pady=(0, 22))
        # Owner decision: keep Legacy Quiz out of the main Today card.
        # Explicit fallback remains available inside StudyMaster and via
        # _start_legacy_study().
        self.adaptive_button = None
        self.legacy_quiz_button = None

        # Words and Progress are in the navigation, so only the two actions
        # that are not there get a card.
        shortcuts = ctk.CTkFrame(content, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        shortcuts.pack(fill=tk.X, pady=(14, 0))
        self.add_word_button = _ShortcutCard(
            shortcuts,
            ("Thêm từ", "Add word"),
            ("Ghi lại từ bạn vừa gặp", "Save a word you just met"),
            self._add_words,
        )
        self.mistake_button = _ShortcutCard(
            shortcuts,
            ("Từ hay sai", "Tricky words"),
            ("Luyện lại những từ khó", "Practice the hard ones again"),
            self._open_mistake_book,
        )
        self.add_word_button.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 7))
        self.mistake_button.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(7, 0))

        # Everything on Home follows a language change without reopening it.
        for widget, vi, en in (
            (self.today_button, "Hôm nay", "Today"),
            (self.words_nav_button, "Từ vựng", "Words"),
            (self.you_button, "Tiến độ", "Progress"),
            (self.settings_button, "Cài đặt", "Settings"),
            (self.change_lang_button, "Đổi", "Change"),
            (self.tagline, "Mỗi ngày một nhịp, vừa sức bạn.", "One session, at your pace."),
        ):
            ui_foundation.bilingual(widget, vi, en)

        self.account_chip = ui_foundation.ctk_label(meta, "", size=12, muted=True)
        self.account_chip.pack(side=tk.LEFT)
        self.sync_chip = ui_foundation.ctk_quiet_button(
            meta, "", self._open_settings, height=26, font_size=12, corner_radius=13
        )
        self.sync_chip.pack(side=tk.RIGHT)

        from account_panel import AccountPanel, AccountSyncStatusPoller

        self.account_panel = AccountPanel(
            self.root,
            on_session_changed=self._on_account_session_changed,
            allow_logout=True,
        )
        self.account_panel.on_refreshed = self._apply_sync_status
        self._sync_status_poller = AccountSyncStatusPoller(
            self.root, self.account_panel
        )
        self.refresh()
        self._apply_sync_status(*self._current_sync_text())
        self._sync_status_poller.start()
        # Bind cleanup to the FreeHome-owned AccountPanel frame — never accumulate
        # <Destroy> handlers on the long-lived Tk root across FreeHome recreations.
        # Use tk.Misc.bind so CTkFrame still returns a real Tk bind funcid.
        self._sync_panel_destroy_bind = tk.Misc.bind(
            self.account_panel.frame,
            "<Destroy>",
            self._on_account_panel_destroy_stop_sync_poller,
            add="+",
        )

    def _nav_button(self, parent, text: str, command, *, selected: bool = False):
        button = ctk.CTkButton(
            parent,
            text=text,
            command=command,
            width=100,
            height=36,
            corner_radius=18,
            fg_color=ui_foundation.COLOR_SOFT if selected else ui_foundation.COLOR_CARD,
            hover_color=ui_foundation.COLOR_SOFT,
            text_color=(
                ui_foundation.COLOR_PRIMARY if selected else ui_foundation.COLOR_MUTED
            ),
            font=ui_foundation.ctk_font(13, "bold" if selected else "normal"),
        )
        bind_activation(button)
        return button

    def _on_account_panel_destroy_stop_sync_poller(self, event) -> None:
        panel = getattr(self, "account_panel", None)
        if panel is None or event.widget is not panel.frame:
            return
        self._stop_sync_status_polling()

    def _stop_sync_status_polling(self) -> None:
        poller = getattr(self, "_sync_status_poller", None)
        if poller is not None:
            poller.stop()
        bind_id = getattr(self, "_sync_panel_destroy_bind", None)
        self._sync_panel_destroy_bind = None
        frame = getattr(getattr(self, "account_panel", None), "frame", None)
        if bind_id and frame is not None:
            try:
                tk.Misc.unbind(frame, "<Destroy>", bind_id)
            except tk.TclError:
                pass

    # ---------- plan / view ----------

    def _cancel_owned_refresh(self) -> None:
        job = self._refresh_after_id
        self._refresh_after_id = None
        if job is None:
            return
        try:
            self.root.after_cancel(job)
        except (tk.TclError, ValueError):
            pass

    def _schedule_owned_refresh(self) -> None:
        """Refresh after a child closes, unless this home is already leaving."""
        if not self._owned_callbacks:
            return
        self._cancel_owned_refresh()
        try:
            self._refresh_after_id = self.root.after(80, self._run_owned_refresh)
        except tk.TclError:
            self._refresh_after_id = None

    def _run_owned_refresh(self) -> None:
        self._refresh_after_id = None
        if not self._owned_callbacks:
            return
        self.refresh()

    def _invalidate_owned_callbacks(self) -> None:
        self._owned_callbacks = False
        self._cancel_owned_refresh()

    def refresh(self):
        """Recompute DailyStudyPlan for the active language and redraw."""
        if not self._owned_callbacks or self._in_plan_refresh:
            return
        self._in_plan_refresh = True
        try:
            self._refresh_plan()
        finally:
            self._in_plan_refresh = False

    def _refresh_plan(self):
        if not self._owned_callbacks:
            return
        fox_companion.drop_stale_visit(self.root)  # the study language may be another one
        label = getattr(self, "greeting_label", None)
        try:
            if label is None or not label.winfo_exists():
                return
        except tk.TclError:
            return
        self._follow_native_language()
        code = config.active_code()
        try:
            self._plan = plan_for_language(code)
        except Exception:
            self._plan = None
        if self._plan is None:
            self.greeting_label.configure(text=config.ui("Học hôm nay", "Today's Study"))
            self.language_label.configure(text=config.language_name(code))
            self.plan_headline.configure(
                text=config.ui("Sẵn sàng khi bạn muốn học.", "Ready when you are.")
            )
            self.plan_support.configure(text="")
            self.start_button.configure(text=config.ui("Bắt đầu học", "Start learning"))
            self._redraw_plan_card()
            self._sync_settings_controls()
            return

        self._view = build_home_view_model(
            self._plan,
            config.language_name(code),
            study_language_count=len(config.study_codes()),
        )
        self._apply_view(self._view)

    def _follow_native_language(self) -> None:
        """Another device or Settings may have changed the learner's language."""
        native = config.native_code()
        if self._shown_native in ("", native):
            return
        self._shown_native = native
        ui_foundation.respeak(self.root)
        self.account_panel.refresh(notify=False)
        self._paint_sync_chip(self._current_sync_text()[0])
        if self._settings_dialog is not None:
            # Built from many short texts: opening it again is the simple way.
            self._close_settings()
            self._open_settings()

    def _reopen_study_windows(self) -> None:
        """Word lists and progress are drawn in one language; draw them again."""
        for name, app_name, show in (
            ("bank_window", "_library_app", self._open_bank),
            ("mistake_window", "_mistake_app", self._show_mistake_book),
            ("progress_window", "_progress_app", self._show_progress),
        ):
            window = getattr(self, name, None)
            try:
                if window is None or not window.winfo_exists():
                    continue
                window.destroy()
            except tk.TclError:
                continue
            setattr(self, name, None)
            app = getattr(self, app_name, None)
            show(getattr(app, "language_code", None) or config.active_code())

    def _apply_view(self, view: HomeViewModel):
        self.greeting_label.configure(text=view.greeting)
        self.language_label.configure(text=view.language_label)
        if view.can_change_language:
            self.change_lang_button.configure(state="normal")
        else:
            self.change_lang_button.configure(state="disabled")
        self.plan_headline.configure(text=view.plan_headline)
        self.plan_support.configure(text=view.plan_support)
        self.start_button.configure(text=view.primary_action_label)
        self._refresh_account_chip()
        self._redraw_plan_card()
        self._sync_settings_controls()

    def _refresh_account_chip(self) -> None:
        import account_session

        if account_session.is_signed_in():
            text = account_session.account_display_name()
        else:
            text = config.ui("Chưa đăng nhập", "Not signed in")
        self.account_chip.configure(text=text)

    def _current_sync_text(self) -> tuple[str, str]:
        import account_session

        try:
            return account_session.describe_cloud_sync()
        except Exception:
            return "Unknown", ""

    def _apply_sync_status(self, label: str, detail: str) -> None:
        """Show the internal sync state in plain words. ``detail`` is for support."""
        if not self._paint_sync_chip(label):
            return
        self._refresh_visible_account_panel()
        self._sync_settings_controls()
        if self._owned_callbacks and not self._in_plan_refresh:
            self.refresh()

    def _paint_sync_chip(self, label: str) -> bool:
        import account_session

        kind = ui_foundation.sync_status_kind(label)
        bg, fg = ui_foundation.sync_status_colors(kind)
        try:
            self.sync_chip.configure(
                text=account_session.friendly_sync(label).short,
                fg_color=bg,
                hover_color=bg,
                text_color=fg,
            )
        except tk.TclError:
            return False
        return True

    def _refresh_visible_account_panel(self) -> None:
        """Copy the polled account/sync state onto the open Settings panel."""
        if self._refreshing_visible_account:
            return
        panel = getattr(self, "_settings_account_panel", None)
        if panel is None or panel is getattr(self, "account_panel", None):
            return
        frame = getattr(panel, "frame", None)
        try:
            if frame is None or not frame.winfo_exists():
                return
        except tk.TclError:
            return
        self._refreshing_visible_account = True
        try:
            panel.refresh(notify=False)
        except tk.TclError:
            pass
        finally:
            self._refreshing_visible_account = False

    def _redraw_plan_card(self) -> None:
        card = getattr(self, "plan_card", None)
        redraw = getattr(card, "redraw", None)
        if not callable(redraw):
            return
        try:
            redraw()
        except tk.TclError:
            pass

    def _open_conflict_counts(self) -> tuple[int, bool]:
        """Return (open vocab conflicts, prefs conflict present). Guest → (0, False)."""
        try:
            from study_data import active_account_store, is_signed_in

            if not is_signed_in():
                return 0, False
            store = active_account_store()
            if store is None:
                return 0, False
            vocab_n = len(store.list_open_vocab_conflicts() or [])
            prefs = store.get_preferences() or {}
            prefs_conflict = bool(prefs.get("_prefs_conflict_remote_values"))
            return vocab_n, prefs_conflict
        except Exception:
            return 0, False

    def _guest_import_eligible(self) -> bool:
        """True when signed in and guest vocab exists for the active language."""
        try:
            from study_data import is_signed_in
            from legacy_import_app import preview_guest_vocabulary

            if not is_signed_in():
                return False
            preview = preview_guest_vocabulary(config.active_code())
            return int(preview.get("entry_count") or 0) > 0
        except Exception:
            return False

    def _sync_settings_controls(self) -> None:
        dialog = getattr(self, "_settings_dialog", None)
        if dialog is None:
            return
        try:
            if not dialog.winfo_exists():
                return
        except tk.TclError:
            return
        reading = getattr(self, "_reading_var", None)
        listening = getattr(self, "_listening_var", None)
        if reading is not None:
            reading.set(bool(config.activity_enabled("reading")))
        if listening is not None:
            listening.set(bool(config.activity_enabled("listening")))
        vocab_n, prefs_conflict = self._open_conflict_counts()
        vocab_btn = getattr(self, "_settings_vocab_conflict_btn", None)
        prefs_btn = getattr(self, "_settings_prefs_conflict_btn", None)
        guest_btn = getattr(self, "_settings_guest_import_btn", None)
        if vocab_btn is not None:
            try:
                if vocab_n > 0:
                    vocab_btn.pack(anchor="w", pady=(4, 0))
                else:
                    vocab_btn.pack_forget()
            except tk.TclError:
                pass
        if prefs_btn is not None:
            try:
                if prefs_conflict:
                    prefs_btn.pack(anchor="w", pady=(4, 0))
                else:
                    prefs_btn.pack_forget()
            except tk.TclError:
                pass
        if guest_btn is not None:
            try:
                if self._guest_import_eligible():
                    guest_btn.pack(anchor="w", pady=(4, 0))
                else:
                    guest_btn.pack_forget()
            except tk.TclError:
                pass
    def _open_tracked_dialog(self, attr: str, opener):
        existing = getattr(self, attr, None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    return existing
            except tk.TclError:
                pass
        window = opener()
        setattr(self, attr, window)
        return window

    def _open_vocab_conflicts(self):
        from sync_conflict_app import open_sync_conflicts

        return self._open_tracked_dialog(
            "_vocab_conflict_window",
            lambda: open_sync_conflicts(self.root, on_resolved=self.refresh),
        )

    def _open_prefs_conflicts(self):
        from prefs_conflict_app import open_prefs_conflict

        return self._open_tracked_dialog(
            "_prefs_conflict_window",
            lambda: open_prefs_conflict(self.root, on_resolved=self.refresh),
        )

    # ---------- actions ----------

    def _close_account_bound_windows(self):
        """Dispose Vocabulary / Progress / Mistake Book / Settings before a new session."""
        import account_session

        settings = getattr(self, "_settings_dialog", None)
        guest_import = getattr(self, "_guest_import_window", None)
        account_session.close_account_bound_windows(
            self.bank_window,
            self.mistake_window,
            self.progress_window,
            self._vocab_conflict_window,
            self._prefs_conflict_window,
            settings,
            guest_import,
        )
        self.bank_window = None
        self.mistake_window = None
        self.progress_window = None
        self._vocab_conflict_window = None
        self._prefs_conflict_window = None
        self._settings_dialog = None
        self._settings_account_panel = None
        self._settings_vocab_conflict_btn = None
        self._settings_prefs_conflict_btn = None
        self._settings_guest_import_btn = None
        self._guest_import_window = None
        self._library_app = None
        self._progress_app = None

    def _on_account_session_changed(self):
        """Rebind dashboard after login/logout/switch — no Guest auto-import."""
        fox_companion.account_changed(self.root)
        self._close_account_bound_windows()
        self.refresh()
        try:
            self.account_panel.refresh()
        except Exception:
            pass
        # Keep the existing poller; do not start a second loop on account switch.

    def _start_study(self):
        """Primary Study: Adaptive when eligible; otherwise Legacy Quiz."""
        prefer = False
        try:
            from adaptive_study import adaptive_integration_enabled

            prefer = adaptive_integration_enabled()
        except Exception:
            prefer = False
        self._launch_study_master(prefer_adaptive=prefer)

    def _start_legacy_study(self):
        """Explicit Legacy Quiz fallback from Home when Adaptive is eligible."""
        self._launch_study_master(prefer_adaptive=False)

    def _start_adaptive_study(self):
        """Unlocked Adaptive Study entry for development / synthetic sessions."""
        self._launch_study_master(prefer_adaptive=True)

    def start_locked_study(self):
        """Another start asked for the screen lock. ScreenGuard locks the study page."""
        self._launch_study_master()

    def _launch_study_master(self, *, prefer_adaptive: bool = False):
        self.refresh()  # avoid stale plan before launch
        self._invalidate_owned_callbacks()
        self._stop_sync_status_polling()
        self._invalidate_guest_import()
        self._close_bank()
        self._close_mistake_book()
        progress = getattr(self, "progress_window", None)
        if progress is not None:
            try:
                if progress.winfo_exists():
                    progress.destroy()
            except tk.TclError:
                pass
            self.progress_window = None
            self._progress_app = None
        for child in list(self.root.winfo_children()):
            try:
                child.destroy()
            except tk.TclError:
                pass
        self.root.resizable(True, True)
        StudyMasterApp = self._study_master_class()
        StudyMasterApp(
            self.root,
            on_finished=self._on_study_finished,
            prefer_adaptive=prefer_adaptive,
        )

    @staticmethod
    def _study_master_class():
        """Resolve StudyMasterApp whether launched as main or __main__."""
        import sys

        for name in ("main", "__main__"):
            mod = sys.modules.get(name)
            if mod is not None and hasattr(mod, "StudyMasterApp"):
                return mod.StudyMasterApp
        from main import StudyMasterApp

        return StudyMasterApp

    def _on_study_finished(self):
        """Return from StudyMaster to dashboard and refresh plan."""
        FreeHome(self.root)

    def _change_language(self):
        codes = config.study_codes()
        if len(codes) <= 1:
            return
        self._choose_language(codes, mode="active")

    def _open_vocabulary(self):
        codes = config.study_codes()
        if len(codes) == 1:
            self._open_bank(codes[0], focus_add=False)
            return
        self._choose_language(codes, mode="vocabulary")

    def _add_words(self):
        codes = config.study_codes()
        if len(codes) == 1:
            self._open_bank(codes[0], focus_add=True)
            return
        self._choose_language(codes, mode="bank")

    def _open_mistake_book(self):
        codes = config.study_codes()
        if len(codes) == 1:
            self._show_mistake_book(codes[0])
            return
        self._choose_language(codes, mode="mistakes")

    def _open_progress(self):
        codes = config.study_codes()
        if len(codes) == 1:
            self._show_progress(codes[0])
            return
        self._choose_language(codes, mode="progress")

    def _open_voice_settings(self, parent):
        from voice_settings_app import open_voice_settings

        open_voice_settings(parent)

    def _open_settings(self):
        import emergency_credential
        import emergency_enroll

        existing = getattr(self, "_settings_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    return
            except tk.TclError:
                pass
        dialog = tk.Toplevel(self.root)
        self._settings_dialog = dialog
        dialog.title(config.ui("Cài đặt", "Settings"))
        dialog.transient(self.root)
        dialog.resizable(True, True)
        try:
            dialog.geometry("560x680")
            dialog.minsize(460, 540)
            dialog.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass

        shell = ui_foundation.ctk_shell(dialog, padx=20, pady=18)
        ui_foundation.ctk_label(
            shell,
            config.ui("Cài đặt", "Settings"),
            size=22,
            weight="bold",
        ).pack(anchor="w", pady=(0, 12))

        scroll = ui_foundation.ctk_scrollable(shell)
        scroll.pack(fill=tk.BOTH, expand=True)
        frame = scroll

        def section(title: str):
            card = ui_foundation.ctk_card(frame)
            card.pack(fill=tk.X, pady=(0, 12), padx=(0, 6))
            inner = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
            inner.pack(fill=tk.X, padx=18, pady=16)
            ui_foundation.ctk_label(
                inner, title, size=15, weight="bold"
            ).pack(anchor="w", pady=(0, 10))
            return inner

        # --- Study ---
        study = section(config.ui("Học", "Study"))
        ui_foundation.ctk_label(
            study,
            config.ui("Đang học", "Studying"),
            size=12,
            muted=True,
        ).pack(anchor="w")
        study_codes = config.study_codes()
        study_names = [config.language_name(c) for c in study_codes]
        study_var = tk.StringVar(value=config.language_name(config.active_code()))

        def on_study_change(selected_name=None):
            name = selected_name if selected_name is not None else study_var.get()
            for code, label in zip(study_codes, study_names):
                if label == name:
                    self._invalidate_guest_import()
                    config.set_language(code)
                    self.refresh()
                    break

        study_box = ui_foundation.ctk_option_menu(
            study,
            variable=study_var,
            values=study_names,
            command=on_study_change,
            width=260,
        )
        study_box.pack(anchor="w", pady=(4, 10))

        ui_foundation.ctk_label(
            study,
            config.ui("Tiếng của bạn (dịch nghĩa và chữ trong app)", "Your language (translations and menus)"),
            size=12,
            muted=True,
        ).pack(anchor="w")
        native_var = tk.StringVar(
            value="English" if config.native_code() == "en" else "Tiếng Việt"
        )

        def on_native_change(selected_name=None):
            value = selected_name if selected_name is not None else native_var.get()
            config.set_native("en" if value == "English" else "vi")
            self.refresh()  # also draws this window again in the new language
            self._reopen_study_windows()
            if self._settings_dialog is not None:
                self._settings_dialog.lift()

        native_box = ui_foundation.ctk_option_menu(
            study,
            variable=native_var,
            values=("Tiếng Việt", "English"),
            command=on_native_change,
            width=260,
        )
        native_box.pack(anchor="w", pady=(4, 12))

        reading_var = tk.BooleanVar(value=config.activity_enabled("reading"))
        listening_var = tk.BooleanVar(value=config.activity_enabled("listening"))
        self._reading_var = reading_var
        self._listening_var = listening_var

        def on_reading_toggle():
            config.set_activity_enabled("reading", bool(reading_var.get()))
            self.refresh()

        def on_listening_toggle():
            config.set_activity_enabled("listening", bool(listening_var.get()))
            self.refresh()

        ui_foundation.ctk_label(
            study,
            config.ui("Học thêm sau phần từ vựng", "Also study after vocabulary"),
            size=12,
            muted=True,
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_checkbox(
            study,
            config.ui("Bài đọc", "Reading"),
            variable=reading_var,
            command=on_reading_toggle,
        ).pack(anchor="w")
        ui_foundation.ctk_checkbox(
            study,
            config.ui("Bài nghe", "Listening"),
            variable=listening_var,
            command=on_listening_toggle,
        ).pack(anchor="w", pady=(8, 0))
        # --- Account and Cloud Sync ---
        account = section(config.ui("Tài khoản", "Account"))
        from account_panel import AccountPanel

        dialog_panel = AccountPanel(
            account,
            on_session_changed=self._on_account_session_changed,
            allow_logout=True,
            embedded=True,
        )
        self._settings_account_panel = dialog_panel
        dialog_panel.pack(fill=tk.X, pady=(0, 8))
        self._settings_vocab_conflict_btn = ui_foundation.ctk_quiet_button(
            account,
            config.ui("Chọn bản từ vựng muốn giữ", "Choose which words to keep"),
            self._open_vocab_conflicts,
        )
        self._settings_prefs_conflict_btn = ui_foundation.ctk_quiet_button(
            account,
            config.ui("Chọn cài đặt muốn giữ", "Choose which settings to keep"),
            self._open_prefs_conflicts,
        )
        self._settings_guest_import_btn = ui_foundation.ctk_quiet_button(
            account,
            config.ui("Chuyển từ đã lưu vào tài khoản", "Move saved words into this account"),
            self._open_guest_import,
        )
        self._sync_settings_controls()

        # --- Voice ---
        voice = section(config.ui("Giọng đọc", "Voice"))
        ui_foundation.ctk_label(
            voice,
            config.ui(
                "Chọn giọng đọc có sẵn trên Windows cho từng ngôn ngữ.",
                "Pick a Windows voice for each language.",
            ),
            size=11,
            muted=True,
            wraplength=420,
        ).pack(anchor="w", pady=(0, 10))
        ui_foundation.ctk_secondary_button(
            voice,
            config.ui("Chọn giọng đọc", "Choose a voice"),
            lambda: self._open_voice_settings(dialog),
            height=34,
            font_size=12,
            corner_radius=10,
        ).pack(anchor="w")

        # --- Start with Windows: the Store app only, the direct app has a shortcut ---
        if distribution.is_store():
            import store_startup_ui

            store_startup_ui.add_setting(
                section(config.ui("Mở cùng Windows", "Start with Windows"))
            )

        # --- Fox ---
        fox = section(config.ui("Cáo nhắc từ", "Fox reminders"))
        fox_now = fox_reminder.read_settings()
        fox_var = tk.BooleanVar(value=fox_now.enabled)
        rhythms = {
            config.ui("Ít, khoảng 60 phút một lần", "Few, about every 60 minutes"): fox_reminder.FEW,
            config.ui("Vừa, khoảng 30 phút một lần", "Medium, about every 30 minutes"): fox_reminder.MEDIUM,
            config.ui("Nhiều, khoảng 15 phút một lần", "Many, about every 15 minutes"): fox_reminder.MANY,
        }
        rhythm_var = tk.StringVar(
            value=next(name for name, value in rhythms.items() if value == fox_now.minutes)
        )

        def change_fox(change, value):
            """Save, then show what is really in force, also when saving failed."""
            try:
                change(value)
                fox_problem.configure(text="")
                fox_problem.pack_forget()
            except OSError:
                fox_problem.configure(text=fox_reminder.not_saved_text())
                fox_problem.pack(anchor="w", pady=(8, 0))
            now = fox_reminder.read_settings()
            fox_var.set(now.enabled)
            rhythm_var.set(next(name for name, value in rhythms.items() if value == now.minutes))
            fox_companion.settings_changed(self.root)

        def on_fox_toggle():
            change_fox(fox_reminder.set_enabled, bool(fox_var.get()))

        def on_rhythm_change(name=None):
            change_fox(fox_reminder.set_minutes, rhythms[name or rhythm_var.get()])

        ui_foundation.ctk_checkbox(
            fox,
            config.ui("Cho cáo mang từ ra màn hình", "Let the fox bring words to the screen"),
            variable=fox_var,
            command=on_fox_toggle,
        ).pack(anchor="w")
        ui_foundation.ctk_label(
            fox,
            config.ui(
                "Thỉnh thoảng cáo đạp xe ngang phía trên màn hình với một từ trong sổ của bạn. "
                "Khi bật, đóng cửa sổ thì app vẫn chạy ở biểu tượng cáo góc màn hình.",
                "Now and then the fox cycles along the top of the screen with a word from your "
                "list. While this is on, closing the window leaves the app running behind the "
                "fox icon in the corner of the screen.",
            ),
            size=11,
            muted=True,
            wraplength=420,
        ).pack(anchor="w", pady=(6, 10))
        ui_foundation.ctk_option_menu(
            fox,
            variable=rhythm_var,
            values=tuple(rhythms),
            command=on_rhythm_change,
            width=260,
        ).pack(anchor="w")
        fox_problem = ui_foundation.ctk_label(
            fox, "", size=12, color=ui_foundation.COLOR_ERROR_TEXT, wraplength=420
        )

        # --- Screen lock (visually separate) ---
        lock = section(config.ui("Khóa màn hình khi học", "Screen lock while studying"))
        # Without a usable code the app never locks, so the box shows that too.
        lock_var = tk.BooleanVar(
            value=config.screen_lock_on() and emergency_credential.lock_allowed()
        )
        lock_note = ui_foundation.ctk_label(
            lock, "", size=11, muted=True, wraplength=420
        )
        # The code only matters while the lock is on.
        code_part = ctk.CTkFrame(lock, fg_color="transparent", corner_radius=0)

        def show_lock_state():
            if lock_var.get():
                lock_note.configure(
                    text=config.ui(
                        "Khi học, màn hình khóa cho đến khi bạn học xong.",
                        "While you study, the screen stays locked until you finish.",
                    )
                    + emergency_enroll.exit_without_code_note()
                )
                code_part.pack(fill=tk.X, pady=(12, 0))
                return
            code_part.pack_forget()
            try:
                config.screen_lock_choice()
            except config.SettingsUnreadable:
                lock_note.configure(
                    text=config.ui(
                        "App chưa đọc được lựa chọn của bạn nên tạm thời không khóa màn hình.",
                        "The app cannot read your choice, so it does not lock the screen for now.",
                    )
                )
            else:
                lock_note.configure(
                    text=config.ui(
                        "App mở như cửa sổ bình thường. Bạn học hoặc đóng lúc nào cũng được.",
                        "The app opens as a normal window. Study or close it whenever you like.",
                    )
                )

        def on_lock_toggle():
            wanted = lock_var.get()
            try:
                if wanted:
                    turned_on = emergency_enroll.turn_on(dialog)
                    if not dialog.winfo_exists():
                        return  # a later start closed the app during the code question
                    lock_var.set(turned_on)
                else:
                    config.set_screen_lock(False)
            except OSError:
                lock_var.set(not wanted)
                emergency_enroll.show_not_saved(dialog)
            show_lock_state()

        ui_foundation.ctk_checkbox(
            lock,
            config.ui("Bật khóa màn hình", "Turn on the screen lock"),
            variable=lock_var,
            command=on_lock_toggle,
        ).pack(anchor="w")
        lock_note.pack(anchor="w", pady=(6, 0))
        show_lock_state()
        ui_foundation.ctk_label(
            code_part,
            config.ui(
                "Mã này giúp bạn thoát ra ngay khi màn hình đang khóa để học. "
                "Hãy ghi lại ở nơi dễ tìm.",
                "This code lets you out right away while the screen is locked for study. "
                "Keep it somewhere easy to find.",
            ),
            size=11,
            muted=True,
            wraplength=420,
        ).pack(anchor="w", pady=(0, 10))
        ui_foundation.ctk_secondary_button(
            code_part,
            config.ui("Mã thoát khẩn cấp", "Emergency code"),
            lambda: self._emergency_code(dialog),
            height=34,
            font_size=12,
        ).pack(anchor="w")

        # --- AI and privacy ---
        ai_notice.add_settings(
            section(config.ui("AI và quyền riêng tư", "AI and privacy"))
        )

        dialog.protocol("WM_DELETE_WINDOW", self._close_settings)
        footer = ctk.CTkFrame(shell, fg_color="transparent", corner_radius=0)
        footer.pack(fill=tk.X, pady=(12, 0))
        ui_foundation.ctk_quiet_button(
            footer, config.ui("Đóng", "Close"), self._close_settings, width=96
        ).pack(side=tk.RIGHT)
        version = str(getattr(config.environment_identity(), "version", "") or "")
        about = ui_foundation.ctk_text_button(
            footer,
            config.ui(f"Phiên bản {version}", f"Version {version}").strip(),
            lambda: self._open_support_info(dialog),
        )
        about.pack(side=tk.LEFT)

    def _close_settings(self) -> None:
        dialog = self._settings_dialog
        self._settings_dialog = None
        self._settings_account_panel = None
        self._reading_var = None
        self._listening_var = None
        self._settings_vocab_conflict_btn = None
        self._settings_prefs_conflict_btn = None
        self._settings_guest_import_btn = None
        try:
            if dialog is not None:
                dialog.destroy()
        except tk.TclError:
            pass

    def _open_support_info(self, parent):
        from support_info import show_support_info

        show_support_info(parent)

    def _invalidate_guest_import(self):
        window = getattr(self, "_guest_import_window", None)
        if window is None:
            return
        app = getattr(window, "_legacy_import_app", None)
        if app is not None and hasattr(app, "invalidate"):
            app.invalidate()
        else:
            try:
                if window.winfo_exists():
                    window.destroy()
            except tk.TclError:
                pass
        self._guest_import_window = None

    def _open_guest_import(self):
        from legacy_import_app import open_legacy_import

        existing = getattr(self, "_guest_import_window", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    return existing
            except tk.TclError:
                pass
        window = open_legacy_import(
            self.root,
            language_code=config.active_code(),
            on_done=lambda _result: self.refresh(),
        )
        self._guest_import_window = window

        def _clear(_event=None):
            if getattr(self, "_guest_import_window", None) is window:
                self._guest_import_window = None

        try:
            window.bind("<Destroy>", _clear, add="+")
        except tk.TclError:
            pass
        return window

    def _emergency_code(self, parent):
        import emergency_enroll

        emergency_enroll.recover(parent, lock_active=False)

    def _choose_language(self, codes, mode: str):
        dialog = tk.Toplevel(self.root)
        dialog.title(config.ui("Chọn ngôn ngữ", "Choose a language"))
        dialog.resizable(False, False)
        dialog.transient(self.root)
        try:
            dialog.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        shell = ui_foundation.ctk_shell(dialog, padx=16, pady=16)
        card = ui_foundation.ctk_card(shell)
        card.pack(fill=tk.BOTH, expand=True)
        frame = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        frame.pack(padx=18, pady=16)
        if mode == "mistakes":
            prompt = config.ui(
                "Xem từ hay sai của tiếng nào?", "Tricky words for which language?"
            )
        elif mode == "progress":
            prompt = config.ui(
                "Xem tiến độ tiếng nào?", "Progress for which language?"
            )
        elif mode == "active":
            prompt = config.ui(
                "Bạn muốn học tiếng nào?", "Which language do you want to study?"
            )
        elif mode == "vocabulary":
            prompt = config.ui(
                "Xem từ vựng tiếng nào?", "Vocabulary for which language?"
            )
        else:
            prompt = config.ui(
                "Thêm từ cho tiếng nào?", "Add words for which language?"
            )
        ui_foundation.ctk_label(frame, prompt, size=14, weight="bold").pack(
            anchor="w", pady=(0, 12)
        )
        for code in codes:
            if mode == "mistakes":
                action = lambda c=code, dialog=dialog: (
                    dialog.destroy(),
                    self._show_mistake_book(c),
                )
            elif mode == "progress":
                action = lambda c=code, dialog=dialog: (
                    dialog.destroy(),
                    self._show_progress(c),
                )
            elif mode == "active":
                action = lambda c=code, dialog=dialog: (
                    dialog.destroy(),
                    self._set_active_language(c),
                )
            elif mode == "vocabulary":
                action = lambda c=code, dialog=dialog: (
                    dialog.destroy(),
                    self._open_bank(c, focus_add=False),
                )
            else:
                action = lambda c=code, dialog=dialog: (
                    dialog.destroy(),
                    self._open_bank(c, focus_add=True),
                )
            ui_foundation.ctk_secondary_button(
                frame, config.language_name(code), action, width=220
            ).pack(fill=tk.X, pady=4)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.geometry("+%d+%d" % (self.root.winfo_rootx() + 40, self.root.winfo_rooty() + 40))

    def _set_active_language(self, code: str):
        config.set_language(code)
        self.refresh()

    def _show_mistake_book(self, code):
        from mistake_book_app import MistakeBookApp

        code = str(code or "").strip().lower()
        config.set_language(code)
        self.refresh()
        existing = self.mistake_window
        if existing is not None:
            try:
                if existing.winfo_exists():
                    bound = str(
                        getattr(getattr(self, "_mistake_app", None), "language_code", "")
                        or ""
                    ).strip().lower()
                    if bound == code and getattr(self, "_mistake_app", None) is not None:
                        existing.lift()
                        return
                    existing.destroy()
            except tk.TclError:
                pass
        self.mistake_window = tk.Toplevel(self.root)
        ui_common.own_toplevel(self.mistake_window, self.root)
        self._mistake_app = MistakeBookApp(self.mistake_window, language_code=code)
        self.mistake_window.bind(
            "<Destroy>", lambda _e: self._schedule_owned_refresh(), add="+"
        )

    def _show_progress(self, code):
        from progress_app import ProgressApp

        code = str(code or "").strip().lower()
        config.set_language(code)
        self.refresh()
        existing = self.progress_window
        app = getattr(self, "_progress_app", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    bound = str(getattr(app, "language_code", "") or "").strip().lower()
                    if bound and bound == code and app is not None:
                        existing.lift()
                        try:
                            app.refresh()
                        except Exception:
                            pass
                        return
                    existing.destroy()
            except tk.TclError:
                pass
        self.progress_window = tk.Toplevel(self.root)
        ui_common.own_toplevel(self.progress_window, self.root)
        self._progress_app = ProgressApp(self.progress_window, language_code=code)
        self.progress_window.bind(
            "<Destroy>", lambda _e: self._schedule_owned_refresh(), add="+"
        )

    def _open_bank(self, code, focus_add: bool = False):
        from vocabulary_app import VocabularyLibraryApp

        code = str(code or "").strip().lower()
        config.set_language(code)
        self.refresh()
        existing = self.bank_window
        app = getattr(self, "_library_app", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    bound = str(getattr(app, "language_code", "") or "").strip().lower()
                    if bound and bound == code and app is not None:
                        existing.lift()
                        if focus_add:
                            try:
                                app.open_add_dialog()
                            except tk.TclError:
                                pass
                        return
                    # Different study language — never lift or edit the previous library.
                    existing.destroy()
            except tk.TclError:
                pass
        self.bank_window = tk.Toplevel(self.root)
        ui_common.own_toplevel(self.bank_window, self.root)
        self._library_app = VocabularyLibraryApp(
            self.bank_window,
            language_code=code,
            focus_add=focus_add,
            on_saved=self.refresh,
        )
        self.bank_window.bind(
            "<Destroy>", lambda _e: self._schedule_owned_refresh(), add="+"
        )

    def _close_bank(self):
        bank = getattr(self, "bank_window", None)
        if bank is not None:
            try:
                if bank.winfo_exists():
                    bank.destroy()
            except tk.TclError:
                pass
            self.bank_window = None

    def _close_mistake_book(self):
        mistake = getattr(self, "mistake_window", None)
        if mistake is not None:
            try:
                if mistake.winfo_exists():
                    mistake.destroy()
            except tk.TclError:
                pass
            self.mistake_window = None
