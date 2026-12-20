"""Explicit guest → account legacy import (Phase 18C.2 / ADR-022).

Never auto-imports on login. Never rewrites guest JSON/JSONL files.
Requires account-specific consent before copying vocabulary into the account store.
"""

from __future__ import annotations

import json
import os
import tkinter as tk
from tkinter import messagebox, ttk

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
            config.APP_NAME + " — " + config.ui("Nhập dữ liệu khách", "Import guest data")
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
            config.ui("Nhập dữ liệu khách", "Import guest data"),
            size=20,
            weight="bold",
        ).pack(anchor="w", pady=(0, 10))

        scroll = ui_foundation.ctk_scrollable(self.root)
        scroll.pack(fill=tk.BOTH, expand=True)

        self.preview = preview_guest_vocabulary(self.language_code)

        # Card 1: Guest vocabulary preview + consent
        vocab_outer = ui_foundation.ctk_card(scroll, corner_radius=14)
        vocab_outer.pack(fill=tk.X, pady=(0, 12), padx=(0, 6))
        vocab_card = ctk.CTkFrame(vocab_outer, fg_color="transparent", corner_radius=0)
        vocab_card.pack(fill=tk.X, padx=16, pady=14)
        ui_foundation.ctk_label(
            vocab_card, config.ui("Từ vựng khách", "Guest vocabulary"), size=14, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            vocab_card,
            config.ui(
                "Nhập từ vựng guest vào tài khoản đang đăng nhập. "
                "Không tự động khi đăng nhập. File guest không bị ghi đè.",
                "Import guest vocabulary into the signed-in account. "
                "Never automatic on login. Guest files are not rewritten.",
            ),
            size=12,
            muted=True,
            wraplength=490,
        ).pack(anchor="w", pady=(0, 8))
        ui_foundation.ctk_label(
            vocab_card,
            config.ui(
                f"Ngôn ngữ: {self.preview['language_code']} · "
                f"{self.preview['entry_count']} từ · "
                f"{self.preview['attempt_line_count']} dòng lịch sử (xem trước).",
                f"Language: {self.preview['language_code']} · "
                f"{self.preview['entry_count']} words · "
                f"{self.preview['attempt_line_count']} history lines (preview).",
            ),
            size=12,
            weight="bold",
            wraplength=490,
        ).pack(anchor="w", pady=(0, 4))
        words = [str(entry.get("word") or "") for entry in self.preview["entries"][:8]]
        ui_foundation.ctk_label(
            vocab_card,
            config.ui("Mẫu: ", "Sample: ") + (", ".join(w for w in words if w) or "—"),
            size=11,
            muted=True,
            wraplength=490,
        ).pack(anchor="w", pady=(0, 10))
        ui_foundation.ctk_checkbox(
            vocab_card,
            config.ui(
                "Tôi đồng ý nhập từ vựng guest vào tài khoản này.",
                "I consent to import guest vocabulary into this account.",
            ),
            variable=self.consent_var,
        ).pack(anchor="w")

        # Card 2: Attempt history separate consent
        att_outer = ui_foundation.ctk_card(scroll, corner_radius=14)
        att_outer.pack(fill=tk.X, pady=(0, 8), padx=(0, 6))
        att_card = ctk.CTkFrame(att_outer, fg_color="transparent", corner_radius=0)
        att_card.pack(fill=tk.X, padx=16, pady=14)
        ui_foundation.ctk_label(
            att_card, config.ui("Lịch sử trả lời", "Attempt history"), size=14, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            att_card,
            config.ui(
                "Đồng ý từ vựng không nhập lịch sử trả lời. Lịch sử cần một lần "
                "đồng ý riêng cho đúng tài khoản và đúng file nguồn.",
                "Vocabulary consent does not import attempt history. History needs "
                "its own consent for this account and this source file.",
            ),
            size=12,
            muted=True,
            wraplength=490,
        ).pack(anchor="w", pady=(0, 10))
        self.attempt_consent_var = tk.BooleanVar(value=False)
        ui_foundation.ctk_checkbox(
            att_card,
            config.ui(
                "Tôi đồng ý nhập lịch sử trả lời guest vào tài khoản đang đăng nhập.",
                "I consent to import guest attempt history into the current account.",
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
            config.ui("Nhập lịch sử", "Import attempt history"),
            self._import_attempts,
            height=36,
            width=148,
            corner_radius=10,
        ).pack(side=tk.RIGHT, padx=(0, 8))
        ui_foundation.ctk_primary_button(
            buttons,
            config.ui("Nhập từ vựng", "Import vocabulary"),
            self._import,
            height=36,
            width=138,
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
            config.APP_NAME,
            config.ui(
                "Tài khoản hoặc ngôn ngữ đã đổi. Hãy mở lại nhập dữ liệu khách.",
                "The account or language changed. Open guest import again.",
            ),
            parent=self.window,
        )
        self.invalidate()
        return True

    def _import(self):
        if not self.consent_var.get():
            messagebox.showwarning(
                config.APP_NAME,
                config.ui("Cần đánh dấu đồng ý trước.", "Consent is required first."),
                parent=self.window,
            )
            return
        if self._reject_stale_destination():
            return
        from study_data import active_account_store, is_signed_in

        if not is_signed_in():
            messagebox.showerror(
                config.APP_NAME,
                config.ui("Cần đăng nhập.", "Sign in required."),
                parent=self.window,
            )
            return
        store = active_account_store()
        if store is None:
            messagebox.showerror(config.APP_NAME, "No account store.", parent=self.window)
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
            config.APP_NAME,
            config.ui(
                f"Đã nhập {result['imported']} từ, bỏ qua {result['skipped']}.",
                f"Imported {result['imported']} words, skipped {result['skipped']}.",
            ),
            parent=self.window,
        )
        if callable(self.on_done):
            self.on_done(result)
        self.window.destroy()

    def _import_attempts(self):
        if not self.attempt_consent_var.get():
            messagebox.showwarning(
                config.APP_NAME,
                config.ui(
                    "Cần đồng ý riêng cho lịch sử trả lời.",
                    "Attempt history needs its own consent.",
                ),
                parent=self.window,
            )
            return
        if self._reject_stale_destination():
            return
        from study_data import active_account_store, is_signed_in

        if not is_signed_in():
            messagebox.showerror(
                config.APP_NAME,
                config.ui("Cần đăng nhập.", "Sign in required."),
                parent=self.window,
            )
            return
        store = active_account_store()
        if store is None:
            messagebox.showerror(config.APP_NAME, "No account store.", parent=self.window)
            return
        if self._reject_stale_destination():
            return
        path = self.preview["attempts_path"]
        if not os.path.isfile(path):
            messagebox.showinfo(
                config.APP_NAME,
                config.ui("Không có file lịch sử guest.", "No guest attempt file."),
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
                config.APP_NAME,
                config.ui(
                    "Không xác định được file nguồn. Lịch sử chưa được nhập.",
                    "The source file identity could not be verified. Nothing was imported.",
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
                    config.APP_NAME,
                    config.ui(
                        "Cần chọn cách xử lý dòng trùng. Chưa nhập thêm.",
                        "Choose how to handle overlapping lines. Nothing further was imported.",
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
                config.APP_NAME,
                config.ui(
                    "Nhập lịch sử bị chặn. Dữ liệu đã nhận không bị xóa.",
                    "Attempt import is blocked. Accepted history was not deleted.",
                ),
                parent=self.window,
            )
            return
        messagebox.showinfo(
            config.APP_NAME,
            config.ui(
                f"Đã nhập {result['imported']} lần trả lời vào tài khoản này.",
                f"Imported {result['imported']} attempts into this account.",
            ),
            parent=self.window,
        )


def _prompt_overlap_choice(parent: tk.Misc):
    """Return skip, distinct, or None. Skip is the default action."""
    dialog = tk.Toplevel(parent)
    dialog.title(config.APP_NAME)
    dialog.transient(parent)
    dialog.grab_set()
    choice = {"value": None}
    frame = ttk.Frame(dialog, padding=12)
    frame.pack(fill=tk.BOTH, expand=True)
    ttk.Label(
        frame,
        text=config.ui(
            "Một số dòng đã có trong tài khoản. Bỏ qua là mặc định. "
            "Nhập thành lần trả lời riêng chỉ khi bạn chọn rõ.",
            "Some lines were already imported. Skip is the default. "
            "Import them as distinct attempts only if you choose that explicitly.",
        ),
        wraplength=420,
    ).pack(anchor="w", pady=(0, 8))

    def _choose(value):
        choice["value"] = value
        dialog.destroy()

    buttons = ttk.Frame(frame)
    buttons.pack(anchor="e")
    ttk.Button(
        buttons,
        text=config.ui("Bỏ qua", "Skip"),
        command=lambda: _choose("skip"),
    ).pack(side=tk.RIGHT)
    ttk.Button(
        buttons,
        text=config.ui("Nhập riêng", "Import as distinct"),
        command=lambda: _choose("distinct"),
    ).pack(side=tk.RIGHT, padx=(0, 8))
    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
    parent.wait_window(dialog)
    return choice["value"]


def open_legacy_import(parent: tk.Misc, language_code: str = None, on_done=None):
    window = tk.Toplevel(parent)
    ui_common.own_toplevel(window, parent)
    app = LegacyImportApp(window, language_code=language_code, on_done=on_done)
    window._legacy_import_app = app  # noqa: SLF001 — ownership hook for FreeHome
    return window
