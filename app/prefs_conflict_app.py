"""Explicit Keep local / Keep server UI for account preference conflicts."""

from __future__ import annotations

import json
import tkinter as tk
from tkinter import messagebox, ttk

import config
import ui_common
import ui_foundation


class PrefsConflictApp:
    def __init__(self, window: tk.Misc, on_resolved=None):
        self.window = window
        self.on_resolved = on_resolved
        self.window.title(
            config.APP_NAME + " — " + config.ui("Xung đột tùy chọn", "Preference conflict")
        )
        ctk = ui_foundation.init_ctk()
        ui_foundation.paint_root(window)
        try:
            self.window.geometry("540x360")
            self.window.minsize(460, 300)
            self.window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        root = ui_foundation.ctk_shell(window, padx=20, pady=18)
        ui_foundation.ctk_label(
            root, config.ui("Xung đột tùy chọn", "Preference conflict"), size=20, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            root,
            config.ui(
                "Thiết bị khác đã đổi tùy chọn học. Chọn giữ bản cục bộ hoặc bản máy chủ. "
                "Không ghi đè tự động.",
                "Another device changed learning preferences. Choose Keep local or Keep server. "
                "Nothing is overwritten automatically.",
            ),
            size=12,
            muted=True,
            wraplength=480,
        ).pack(anchor="w", pady=(0, 12))
        card = ui_foundation.ctk_card(root, corner_radius=14)
        card.pack(fill=tk.BOTH, expand=True)
        inner = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        inner.pack(fill=tk.BOTH, expand=True, padx=16, pady=14)
        self.local_label = ui_foundation.ctk_label(inner, "", size=12, wraplength=460)
        self.local_label.pack(anchor="w")
        self.remote_label = ui_foundation.ctk_label(
            inner, "", size=12, muted=True, wraplength=460
        )
        self.remote_label.pack(anchor="w", pady=(8, 0))
        self._shown_account_key = None
        buttons = ctk.CTkFrame(root, fg_color="transparent", corner_radius=0)
        buttons.pack(fill=tk.X, pady=(14, 0))
        ui_foundation.ctk_secondary_button(
            buttons,
            config.ui("Giữ cục bộ", "Keep local"),
            lambda: self._resolve("local"),
            height=36,
            width=120,
            corner_radius=10,
        ).pack(side=tk.RIGHT)
        ui_foundation.ctk_primary_button(
            buttons,
            config.ui("Giữ máy chủ", "Keep server"),
            lambda: self._resolve("server"),
            height=36,
            width=128,
        ).pack(side=tk.RIGHT, padx=(0, 8))
        self.refresh()

    def refresh(self):
        from study_data import active_account_store, is_signed_in

        self._shown_account_key = _account_key()
        if not is_signed_in():
            self.local_label.configure(text=config.ui("Cần đăng nhập.", "Sign in required."))
            self.remote_label.configure(text="")
            return
        store = active_account_store()
        if store is None:
            return
        prefs = store.get_preferences()
        local = {
            k: prefs.get(k)
            for k in ("study_languages", "reading_level", "native", "activities")
            if k in prefs
        }
        remote = prefs.get("_prefs_conflict_remote_values") or {}
        self.local_label.configure(
            text=config.ui("Cục bộ: ", "Local: ")
            + json.dumps(local, ensure_ascii=False)
        )
        self.remote_label.configure(
            text=config.ui("Máy chủ: ", "Server: ")
            + json.dumps(remote, ensure_ascii=False)
        )

    def _resolve(self, keep: str):
        from account_prefs import resolve_preferences_conflict
        from account_sync_engine import active_engine, notify_local_change
        from study_data import active_account_store

        if _account_key() != self._shown_account_key:
            self.refresh()
            return
        store = active_account_store()
        engine = active_engine()
        if store is None or engine is None:
            messagebox.showerror(config.APP_NAME, "No active sync session.", parent=self.window)
            return
        try:
            resolve_preferences_conflict(store, engine.client, keep=keep)
            notify_local_change()
        except Exception as error:
            messagebox.showerror(config.APP_NAME, str(error), parent=self.window)
            return
        if callable(self.on_resolved):
            self.on_resolved()
        self.window.destroy()


def _account_key():
    from study_data import is_signed_in

    if not is_signed_in():
        return None
    return config.account_user_id()


def open_prefs_conflict(parent: tk.Misc, on_resolved=None):
    window = tk.Toplevel(parent)
    ui_common.own_toplevel(window, parent)
    PrefsConflictApp(window, on_resolved=on_resolved)
    return window
