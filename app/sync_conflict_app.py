"""Vocabulary sync conflict resolution UI (Phase 18C.2).

Shows locally preserved and server-accepted versions. The learner must choose
explicitly; nothing is overwritten silently and deletes are never resurrected
without choosing Keep server or Save local as new word.
"""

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
    return config.ui("Bạn muốn giữ bản nào?", "Which version do you want to keep?")


def _format_entry(entry) -> str:
    if entry is None:
        return config.ui("(đã xóa)", "(deleted)")
    if not isinstance(entry, dict):
        return str(entry)
    word = str(entry.get("word") or "")
    meaning = str(entry.get("meaning") or entry.get("vi") or "")
    return f"{word}: {meaning}" if word and meaning else word or meaning


class SyncConflictApp:
    def __init__(self, window: tk.Misc, on_resolved=None):
        self.window = window
        self.on_resolved = on_resolved
        self.window.title(f"{brand.NAME} — " + _title())
        ctk = ui_foundation.init_ctk()
        ui_foundation.paint_root(window)
        try:
            self.window.geometry("580x520")
            self.window.minsize(480, 380)
            self.window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        self.root = ui_foundation.ctk_shell(window, padx=20, pady=18)
        ui_foundation.ctk_label(
            self.root, _title(), size=20, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            self.root,
            config.ui(
                "Từ này đang khác nhau giữa máy này và tài khoản của bạn. Chọn bản bạn "
                "muốn dùng, app sẽ không tự ý ghi đè.",
                "These words differ between this PC and your account. Pick the one to "
                "use. Nothing changes until you choose.",
            ),
            size=12,
            muted=True,
            wraplength=520,
        ).pack(anchor="w", pady=(0, 12))
        self.list_frame = ui_foundation.ctk_scrollable(self.root)
        self.list_frame.pack(fill=tk.BOTH, expand=True)
        self.empty = ui_foundation.ctk_label(self.root, "", size=12, muted=True)
        self._shown_account_key = None
        ui_foundation.ctk_quiet_button(
            self.root,
            config.ui("Đóng", "Close"),
            self.window.destroy,
            height=36,
            width=88,
        ).pack(anchor="e", pady=(12, 0))
        self.refresh()

    def refresh(self):
        for child in self.list_frame.winfo_children():
            child.destroy()
        from study_data import active_account_store, is_signed_in

        self._shown_account_key = _account_key()
        if not is_signed_in():
            self.empty.configure(
                text=config.ui("Hãy đăng nhập trước nhé.", "Please sign in first.")
            )
            self.empty.pack(anchor="w", pady=(8, 0))
            return
        store = active_account_store()
        if store is None:
            self.empty.configure(text=config.ui(
                "Chưa mở được dữ liệu tài khoản. Hãy đăng nhập lại.",
                "Your account data could not be opened. Please sign in again.",
            ))
            self.empty.pack(anchor="w", pady=(8, 0))
            return
        conflicts = store.list_open_vocab_conflicts()
        if not conflicts:
            self.empty.configure(
                text=config.ui(
                    "Mọi thứ đều khớp, bạn không cần chọn gì.",
                    "Everything matches. There is nothing to choose.",
                )
            )
            self.empty.pack(anchor="w", pady=(8, 0))
            return
        self.empty.pack_forget()
        for item in conflicts:
            self._add_row(item)

    def _add_row(self, item: dict):
        ctk = ui_foundation.init_ctk()
        outer = ui_foundation.ctk_card(self.list_frame, corner_radius=14)
        outer.pack(fill=tk.X, pady=(0, 10), padx=(0, 6))
        frame = ctk.CTkFrame(outer, fg_color="transparent", corner_radius=0)
        frame.pack(fill=tk.X, padx=16, pady=12)
        ui_foundation.ctk_label(
            frame,
            _conflict_title(item),
            size=13,
            weight="bold",
        ).pack(anchor="w", pady=(0, 6))
        local_label = (
            config.ui("đã xóa", "deleted")
            if item.get("local_operation") == "delete"
            else _format_entry(item.get("local_entry"))
        )
        server_label = (
            config.ui("đã xóa", "deleted")
            if item.get("server_deleted")
            else _format_entry(item.get("server_entry"))
        )
        ui_foundation.ctk_label(
            frame,
            config.ui("Trên máy này: ", "On this PC: ") + local_label,
            size=12,
            wraplength=480,
        ).pack(anchor="w")
        ui_foundation.ctk_label(
            frame,
            config.ui("Trong tài khoản: ", "In your account: ") + server_label,
            size=12,
            muted=True,
            wraplength=480,
        ).pack(anchor="w", pady=(2, 10))
        buttons = ctk.CTkFrame(frame, fg_color="transparent", corner_radius=0)
        buttons.pack(anchor="w")
        ui_foundation.ctk_primary_button(
            buttons,
            config.ui("Giữ bản trong tài khoản", "Keep the account version"),
            lambda current=item: self._resolve(current, "server"),
            height=32,
            font_size=12,
            width=116,
            corner_radius=10,
        ).pack(side=tk.LEFT, padx=(0, 8))
        if item.get("server_deleted") and item.get("local_operation") == "put":
            ui_foundation.ctk_secondary_button(
                buttons,
                config.ui("Thêm lại thành từ mới", "Add it back as a new word"),
                lambda current=item: self._resolve(current, "local_as_new"),
                height=32,
                font_size=12,
                corner_radius=10,
            ).pack(side=tk.LEFT)
        elif not item.get("server_deleted"):
            ui_foundation.ctk_secondary_button(
                buttons,
                config.ui("Giữ bản trên máy này", "Keep this PC's version"),
                lambda current=item: self._resolve(current, "local"),
                height=32,
                font_size=12,
                width=108,
                corner_radius=10,
            ).pack(side=tk.LEFT)

    def _resolve(self, item: dict, keep: str):
        from study_data import active_account_store, is_signed_in

        if _account_key() != self._shown_account_key:
            self.refresh()
            return
        if not is_signed_in():
            self.refresh()
            return
        store = active_account_store()
        if store is None:
            self.refresh()
            return
        open_keys = {
            (row.get("language_code"), row.get("vocab_id"))
            for row in store.list_open_vocab_conflicts()
        }
        if (item.get("language_code"), item.get("vocab_id")) not in open_keys:
            self.refresh()
            return
        try:
            store.resolve_vocab_conflict(
                item["language_code"], item["vocab_id"], keep=keep
            )
        except Exception as error:
            _LOGGER.warning("Vocabulary conflict was not resolved: %s", error)
            messagebox.showerror(
                brand.NAME,
                config.ui(
                    "Chưa lưu được lựa chọn. Hãy thử lại.",
                    "Your choice was not saved. Please try again.",
                ),
                parent=self.window,
            )
            return
        try:
            from account_sync_engine import notify_local_change

            notify_local_change()
        except Exception:
            pass
        if callable(self.on_resolved):
            self.on_resolved()
        self.refresh()


def _conflict_title(item: dict) -> str:
    """The word itself, with its language. Ids stay out of sight."""
    word = ""
    for key in ("local_entry", "server_entry"):
        entry = item.get(key)
        if isinstance(entry, dict) and entry.get("word"):
            word = str(entry["word"])
            break
    code = str(item.get("language_code") or "")
    language = config.language_name(code) if code in languages.codes() else code
    return " · ".join(part for part in (word, language) if part)


def _account_key():
    """Identity of the store the conflict buttons may act on."""
    from study_data import is_signed_in

    if not is_signed_in():
        return None
    return config.account_user_id()


def open_sync_conflicts(parent: tk.Misc, on_resolved=None):
    window = tk.Toplevel(parent)
    ui_common.own_toplevel(window, parent)
    SyncConflictApp(window, on_resolved=on_resolved)
    return window
