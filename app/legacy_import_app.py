"""Explicit guest → account legacy import (Phase 18C.2 / ADR-022).

Never auto-imports on login. Never rewrites guest JSON/JSONL files.
Requires account-specific consent before copying vocabulary into the account store.
"""

from __future__ import annotations

import json
import os
import tkinter as tk
from tkinter import messagebox

import brand
import config
import ui_common
import ui_foundation


def preview_guest_vocabulary(language_code: str, data_root: str = None) -> dict:
    """Read-only preview of guest vocab.json for one language."""
    from account_local_store import guest_language_dir

    code = str(language_code or config.active_code()).strip().lower()
    folder = guest_language_dir(code, data_root=data_root)
    vocab_path = os.path.join(folder, "vocab.json")
    attempts_path = os.path.join(folder, "attempts.jsonl")
    entries = []
    if os.path.isfile(vocab_path):
        try:
            raw = json.loads(open(vocab_path, encoding="utf-8").read())
            if isinstance(raw, list):
                entries = [e for e in raw if isinstance(e, dict)]
        except (OSError, json.JSONDecodeError):
            entries = []
    attempt_lines = 0
    if os.path.isfile(attempts_path):
        try:
            with open(attempts_path, encoding="utf-8") as handle:
                attempt_lines = sum(1 for line in handle if line.strip())
        except OSError:
            attempt_lines = 0
    return {
        "language_code": code,
        "vocab_path": vocab_path,
        "attempts_path": attempts_path,
        "entry_count": len(entries),
        "entries": entries,
        "attempt_line_count": attempt_lines,
        "vocab_exists": os.path.isfile(vocab_path),
    }


class LegacyImportApp:
    def __init__(self, window: tk.Misc, language_code: str = None, on_done=None):
        self.window = window
        self.language_code = str(language_code or config.active_code() or "").strip().lower()
        self.on_done = on_done
        self.consent_var = tk.BooleanVar(value=False)
        from study_data import is_signed_in

        # Consent is bound to the account + language approved when this dialog opened.
        self._bound_user_id = int(config.account_user_id() or 0) if is_signed_in() else 0
        self._bound_signed_in = bool(is_signed_in())
        self._bound_language = self.language_code
        self._invalidated = False
        self.window.title(
            f"{brand.NAME} — " + config.ui(
                "Chuyển từ đã lưu vào tài khoản",
                "Move saved words into your account",
            )
        )
        ctk = ui_foundation.init_ctk()
        ui_foundation.paint_root(window)
        try:
            self.window.geometry("600x540")
            self.window.minsize(500, 440)
            self.window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        self.root = ui_foundation.ctk_shell(window, padx=20, pady=18)
        ui_foundation.ctk_label(
            self.root,
            config.ui("Chuyển từ đã lưu vào tài khoản", "Move saved words into your account"),
            size=20,
            weight="bold",
        ).pack(anchor="w", pady=(0, 10))

        scroll = ui_foundation.ctk_scrollable(self.root)
        scroll.pack(fill=tk.BOTH, expand=True)

        self.preview = preview_guest_vocabulary(self.language_code)
        language = config.language_name(self.language_code)

        # Card 1: Guest vocabulary preview + consent
        vocab_outer = ui_foundation.ctk_card(scroll, corner_radius=14)
        vocab_outer.pack(fill=tk.X, pady=(0, 12), padx=(0, 6))
        vocab_card = ctk.CTkFrame(vocab_outer, fg_color="transparent", corner_radius=0)
        vocab_card.pack(fill=tk.X, padx=16, pady=14)
        ui_foundation.ctk_label(
            vocab_card, config.ui("Từ vựng", "Words"), size=14, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            vocab_card,
            config.ui(
                "Đây là những từ bạn lưu trên máy này trước khi đăng nhập. Bạn có thể "
                "chép chúng vào tài khoản. Bản trên máy vẫn được giữ nguyên.",
                "You saved these words on this PC before signing in. You can copy them "
                "into your account. The copy on this PC stays as it is.",
            ),
            size=12,
            muted=True,
            wraplength=490,
        ).pack(anchor="w", pady=(0, 8))
        ui_foundation.ctk_label(
            vocab_card,
            config.ui(
                f"{language}: {self.preview['entry_count']} từ, "
                f"{self.preview['attempt_line_count']} câu trả lời cũ",
                f"{language}: {self.preview['entry_count']} words, "
                f"{self.preview['attempt_line_count']} past answers",
            ),
            size=12,
            weight="bold",
            wraplength=490,
        ).pack(anchor="w", pady=(0, 4))
        words = [str(entry.get("word") or "") for entry in self.preview["entries"][:8]]
        ui_foundation.ctk_label(
            vocab_card,
            config.ui("Ví dụ: ", "For example: ") + (", ".join(w for w in words if w) or "—"),
            size=11,
            muted=True,
            wraplength=490,
        ).pack(anchor="w", pady=(0, 10))
        ui_foundation.ctk_checkbox(
            vocab_card,
            config.ui(
                "Tôi muốn chép các từ này vào tài khoản",
                "I want to copy these words into my account",
            ),
            variable=self.consent_var,
        ).pack(anchor="w")

        # Card 2: Attempt history separate consent
        att_outer = ui_foundation.ctk_card(scroll, corner_radius=14)
        att_outer.pack(fill=tk.X, pady=(0, 8), padx=(0, 6))
        att_card = ctk.CTkFrame(att_outer, fg_color="transparent", corner_radius=0)
        att_card.pack(fill=tk.X, padx=16, pady=14)
        ui_foundation.ctk_label(
            att_card, config.ui("Kết quả học trước đây", "Past answers"), size=14, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            att_card,
            config.ui(
                "Bạn có thể chép thêm các câu trả lời cũ để app nhớ bạn đã học đến đâu. "
                "Các câu trả lời được chép nguyên văn, kể cả câu sai, rồi đồng bộ với tài "
                "khoản. Phần này được chọn riêng.",
                "You can also copy your past answers, so the app knows how far you got. "
                "They are copied exactly as you typed them, wrong ones too, and then sync to "
                "your account. This is a separate choice.",
            ),
            size=12,
            muted=True,
            wraplength=490,
        ).pack(anchor="w", pady=(0, 10))
        self.attempt_consent_var = tk.BooleanVar(value=False)
        ui_foundation.ctk_checkbox(
            att_card,
            config.ui(
                "Tôi muốn chép kết quả học cũ vào tài khoản",
                "I want to copy my past answers into my account",
            ),
            variable=self.attempt_consent_var,
        ).pack(anchor="w")

        buttons = ctk.CTkFrame(self.root, fg_color="transparent", corner_radius=0)
        buttons.pack(fill=tk.X, pady=(12, 0))
        ui_foundation.ctk_quiet_button(
            buttons,
            config.ui("Hủy", "Cancel"),
            self.window.destroy,
            height=36,
            width=84,
        ).pack(side=tk.RIGHT)
        ui_foundation.ctk_secondary_button(
            buttons,
            config.ui("Chép kết quả cũ", "Copy past answers"),
            self._import_attempts,
            height=36,
            corner_radius=10,
        ).pack(side=tk.RIGHT, padx=(0, 8))
        ui_foundation.ctk_primary_button(
            buttons,
            config.ui("Chép từ vựng", "Copy words"),
            self._import,
            height=36,
        ).pack(side=tk.RIGHT, padx=(0, 8))

    def invalidate(self, reason: str = ""):
        """Close after account/language change — consent no longer applies."""
        self._invalidated = True
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass

    def _destination_still_valid(self) -> bool:
        from study_data import is_signed_in

        if self._invalidated:
            return False
        if not self._bound_signed_in or not is_signed_in():
            return False
        if int(config.account_user_id() or 0) != int(self._bound_user_id):
            return False
        if str(self.language_code or "").strip().lower() != self._bound_language:
            return False
        return True

    def _reject_stale_destination(self) -> bool:
        if self._destination_still_valid():
            return False
        messagebox.showerror(
            brand.NAME,
            config.ui(
                "Bạn vừa đổi tài khoản hoặc ngôn ngữ. Hãy mở lại cửa sổ này.",
                "Your account or language changed. Please open this window again.",
            ),
            parent=self.window,
        )
        self.invalidate()
        return True

    def _import(self):
        if not self.consent_var.get():
            messagebox.showwarning(
                brand.NAME,
                config.ui(
                    "Hãy đánh dấu vào ô phía trên trước nhé.",
                    "Please tick the box above first.",
                ),
                parent=self.window,
            )
            return
        if self._reject_stale_destination():
            return
        from study_data import active_account_store, is_signed_in

        if not is_signed_in():
            messagebox.showerror(
                brand.NAME,
                config.ui("Hãy đăng nhập trước nhé.", "Please sign in first."),
                parent=self.window,
            )
            return
        store = active_account_store()
        if store is None:
            messagebox.showerror(
                brand.NAME,
                config.ui(
                    "Chưa mở được dữ liệu tài khoản. Hãy đăng nhập lại.",
                    "Your account data could not be opened. Please sign in again.",
                ),
                parent=self.window,
            )
            return
        if self._reject_stale_destination():
            return
        store.grant_legacy_consent(
            self.language_code,
            "guest",
            note="explicit-gui-consent",
        )
        if self._reject_stale_destination():
            return
        result = store.import_guest_vocabulary(
            self.language_code,
            self.preview["entries"],
            require_consent=True,
        )
        try:
            from account_sync_engine import notify_local_change

            notify_local_change()
        except Exception:
            pass
        messagebox.showinfo(
            brand.NAME,
            config.ui(
                f"Đã chép {result['imported']} từ, bỏ qua {result['skipped']} từ.",
                f"Copied {result['imported']} words, skipped {result['skipped']}.",
            ),
            parent=self.window,
        )
        if callable(self.on_done):
            self.on_done(result)
        self.window.destroy()

    def _import_attempts(self):
        if not self.attempt_consent_var.get():
            messagebox.showwarning(
                brand.NAME,
                config.ui(
                    "Hãy đánh dấu vào ô ở phần kết quả học trước đây.",
                    "Please tick the box under Past answers first.",
                ),
                parent=self.window,
            )
            return
        if self._reject_stale_destination():
            return
        from study_data import active_account_store, is_signed_in

        if not is_signed_in():
            messagebox.showerror(
                brand.NAME,
                config.ui("Hãy đăng nhập trước nhé.", "Please sign in first."),
                parent=self.window,
            )
            return
        store = active_account_store()
        if store is None:
            messagebox.showerror(
                brand.NAME,
                config.ui(
                    "Chưa mở được dữ liệu tài khoản. Hãy đăng nhập lại.",
                    "Your account data could not be opened. Please sign in again.",
                ),
                parent=self.window,
            )
            return
        if self._reject_stale_destination():
            return
        path = self.preview["attempts_path"]
        if not os.path.isfile(path):
            messagebox.showinfo(
                brand.NAME,
                config.ui(
                    "Máy này không có kết quả học cũ nào.",
                    "There are no past answers on this PC.",
                ),
                parent=self.window,
            )
            return
        from legacy_attempt_import import (
            LegacySourceIdentityError,
            import_guest_attempts,
            read_windows_file_identity,
        )

        try:
            identity = read_windows_file_identity(path)
        except LegacySourceIdentityError:
            store.note_legacy_attempt_conflict(
                f"identity_unavailable {self.language_code}"
            )
            messagebox.showwarning(
                brand.NAME,
                config.ui(
                    "Chưa đọc được kết quả học cũ, nên chưa chép gì cả.",
                    "Your past answers could not be read, so nothing was copied.",
                ),
                parent=self.window,
            )
            return
        store.grant_attempt_import_consent(
            self.language_code,
            identity,
            note="explicit-attempt-consent",
        )
        result = import_guest_attempts(
            store,
            language_code=self.language_code,
            path=path,
        )
        if result["status"] == "overlap":
            choice = _prompt_overlap_choice(self.window)
            if choice is None:
                messagebox.showwarning(
                    brand.NAME,
                    config.ui(
                        "Bạn chưa chọn, nên app chưa chép thêm gì.",
                        "You did not choose, so nothing more was copied.",
                    ),
                    parent=self.window,
                )
                return
            resolutions = {offset: choice for offset in result["overlap_offsets"]}
            result = import_guest_attempts(
                store,
                language_code=self.language_code,
                path=path,
                resolutions=resolutions,
            )
        if result["status"] in {"conflict", "identity_unavailable", "replacement_consent_required"}:
            messagebox.showwarning(
                brand.NAME,
                config.ui(
                    "Chưa chép được kết quả cũ. Dữ liệu trong tài khoản vẫn còn nguyên.",
                    "Past answers could not be copied. Your account data is unchanged.",
                ),
                parent=self.window,
            )
            return
        messagebox.showinfo(
            brand.NAME,
            config.ui(
                f"Đã chép {result['imported']} câu trả lời vào tài khoản.",
                f"Copied {result['imported']} answers into your account.",
            ),
            parent=self.window,
        )


def _prompt_overlap_choice(parent: tk.Misc):
    """Return skip, distinct, or None. Skip is the default action."""
    dialog = tk.Toplevel(parent)
    dialog.title(brand.NAME)
    dialog.transient(parent)
    dialog.grab_set()
    choice = {"value": None}
    frame = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(
        frame,
        config.ui(
            "Một số câu trả lời này đã có trong tài khoản. Bạn muốn làm gì?",
            "Some of these answers are already in your account. What should we do?",
        ),
        size=14,
        wraplength=400,
    ).pack(anchor="w")

    def _choose(value):
        choice["value"] = value
        dialog.destroy()

    ui_foundation.ctk_dialog_buttons(
        frame,
        config.ui("Bỏ qua câu trùng", "Skip duplicates"),
        lambda: _choose("skip"),
        config.ui("Vẫn thêm vào", "Add them anyway"),
        lambda: _choose("distinct"),
    )
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
    parent.wait_window(dialog)
    return choice["value"]


def open_legacy_import(parent: tk.Misc, language_code: str = None, on_done=None):
    window = tk.Toplevel(parent)
    ui_common.own_toplevel(window, parent)
    app = LegacyImportApp(window, language_code=language_code, on_done=on_done)
    window._legacy_import_app = app  # noqa: SLF001 — ownership hook for FreeHome
    return window
