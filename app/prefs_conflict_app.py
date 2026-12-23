"""Explicit Keep local / Keep server UI for account preference conflicts."""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import messagebox

import brand
import config
import languages
import ui_common
import ui_foundation


_LOGGER = logging.getLogger(__name__)


def _title() -> str:
    return config.ui("Bạn muốn giữ cài đặt nào?", "Which settings do you want to keep?")


def describe_preferences(values: dict) -> str:
    """One readable line per setting. Unknown keys are left out."""
    values = values or {}
    lines = []
    codes = [
        str(code) for code in values.get("study_languages") or [] if code in languages.codes()
    ]
    if codes:
        names = ", ".join(config.language_name(code) for code in codes)
        lines.append(config.ui(f"Đang học: {names}", f"Studying: {names}"))
    if values.get("native"):
        native = "English" if values["native"] == "en" else "Tiếng Việt"
        lines.append(config.ui(f"Tiếng của bạn: {native}", f"Your language: {native}"))
    if values.get("reading_level"):
        level = values["reading_level"]
        lines.append(config.ui(f"Trình độ bài đọc: {level}", f"Reading level: {level}"))
    activities = values.get("activities")
    if isinstance(activities, dict):
        on = [
            config.ui(item["vi"], item["en"])
            for item in config.OPTIONAL_ACTIVITIES
            if activities.get(item["id"])
        ]
        shown = ", ".join(on) or config.ui("không", "none")
        lines.append(config.ui(f"Phần học thêm: {shown}", f"Extra parts: {shown}"))
    return "\n".join(f"• {line}" for line in lines) or config.ui(
        "• Chưa có cài đặt nào", "• No settings yet"
    )


class PrefsConflictApp:
    def __init__(self, window: tk.Misc, on_resolved=None):
        self.window = window
        self.on_resolved = on_resolved
        self.window.title(
            f"{brand.NAME} — " + _title()
        )
        ctk = ui_foundation.init_ctk()
        ui_foundation.paint_root(window)
        try:
            self.window.geometry("560x420")
            self.window.minsize(460, 300)
            self.window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        root = ui_foundation.ctk_shell(window, padx=20, pady=18)
        ui_foundation.ctk_label(
            root, _title(), size=20, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            root,
            config.ui(
                "Cài đặt trên máy này khác với cài đặt trong tài khoản của bạn. Chọn bản "
                "bạn muốn dùng.",
                "The settings on this PC differ from the ones in your account. Pick the "
                "ones to use.",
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
        self.remote_label = ui_foundation.ctk_label(inner, "", size=12, wraplength=460)
        self.remote_label.pack(anchor="w", pady=(14, 0))
        self._shown_account_key = None
        buttons = ctk.CTkFrame(root, fg_color="transparent", corner_radius=0)
        buttons.pack(fill=tk.X, pady=(14, 0))
        ui_foundation.ctk_secondary_button(
            buttons,
            config.ui("Giữ bản trên máy này", "Keep this PC's settings"),
            lambda: self._resolve("local"),
            height=36,
            corner_radius=10,
        ).pack(side=tk.RIGHT)
        ui_foundation.ctk_primary_button(
            buttons,
            config.ui("Giữ bản trong tài khoản", "Keep the account settings"),
            lambda: self._resolve("server"),
            height=36,
        ).pack(side=tk.RIGHT, padx=(0, 8))
        self.refresh()

    def refresh(self):
        from study_data import active_account_store, is_signed_in

        self._shown_account_key = _account_key()
        if not is_signed_in():
            self.local_label.configure(text=config.ui(
                "Hãy đăng nhập trước nhé.",
                "Please sign in first.",
            ))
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
            text=config.ui("Trên máy này\n", "On this PC\n")
            + describe_preferences(local)
        )
        self.remote_label.configure(
            text=config.ui("Trong tài khoản\n", "In your account\n")
            + describe_preferences(remote)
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
            messagebox.showerror(
                brand.NAME,
                config.ui(
                    "Chưa kết nối được với tài khoản. Hãy kiểm tra mạng rồi thử lại.",
                    "Could not reach your account. Check your internet and try again.",
                ),
                parent=self.window,
            )
            return
        try:
            resolve_preferences_conflict(store, engine.client, keep=keep)
            notify_local_change()
        except Exception as error:
            _LOGGER.warning("Preference conflict was not resolved: %s", error)
            messagebox.showerror(
                brand.NAME,
                config.ui(
                    "Chưa lưu được lựa chọn. Hãy kiểm tra mạng rồi thử lại.",
                    "Your choice was not saved. Check your internet and try again.",
                ),
                parent=self.window,
            )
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
