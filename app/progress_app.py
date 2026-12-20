"""Progress / You dashboard — read-only learning analytics UI (Phase 19.6).

Uses LearningProgressSnapshot + ProgressViewModel. No learning-algorithm logic.
Optional device-local SentenceSkillRecord summary when Adaptive Study env permits.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import config
import ui_common
import ui_foundation
from learning_progress import load_learning_progress
from progress_viewmodel import ProgressViewModel, build_progress_view_model


class ProgressApp:
    """Learner-facing You / Progress screen for one study language."""

    def __init__(self, window: tk.Misc, language_code: str = None):
        self.window = window
        self.language_code = str(language_code or config.active_code() or "").strip().lower()
        config.set_language(self.language_code)
        self._view: ProgressViewModel | None = None
        self.practice_window = None
        self.mistake_book_window = None
        self._practice_entries: list = []
        self._bound_language = self.language_code
        try:
            from study_data import is_signed_in

            self._bound_account = (
                f"account:{int(config.account_user_id() or 0)}"
                if is_signed_in()
                else "guest"
            )
        except Exception:
            self._bound_account = "guest"

        ctk = ui_foundation.init_ctk()
        ui_foundation.paint_root(window)
        try:
            window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        window.title(
            f"{config.APP_NAME} — {config.ui('Bạn', 'You')}"
        )
        window.geometry("600x720")
        window.minsize(500, 540)

        self.shell = ui_foundation.ctk_shell(window, padx=22, pady=18)

        header = ctk.CTkFrame(self.shell, fg_color="transparent", corner_radius=0)
        header.pack(fill=tk.X)
        ui_foundation.ctk_label(
            header, config.ui("Bạn", "You"), size=22, weight="bold"
        ).pack(side=tk.LEFT)
        ui_foundation.ctk_quiet_button(
            header,
            config.ui("Làm mới", "Refresh"),
            self.refresh,
            height=34,
            width=92,
        ).pack(side=tk.RIGHT)

        lang_row = ctk.CTkFrame(self.shell, fg_color="transparent", corner_radius=0)
        lang_row.pack(fill=tk.X, pady=(12, 12))
        self.language_label = ui_foundation.ctk_label(
            lang_row, "", size=16, weight="bold"
        )
        self.language_label.pack(side=tk.LEFT)
        self.change_lang_button = ui_foundation.ctk_secondary_button(
            lang_row,
            config.ui("Đổi", "Change"),
            self._change_language,
            height=32,
            font_size=12,
            width=68,
            corner_radius=10,
        )
        self.change_lang_button.pack(side=tk.RIGHT)

        self.scroll = ui_foundation.ctk_scrollable(self.shell)
        self.scroll.pack(fill=tk.BOTH, expand=True)
        self.body = self.scroll

        footer = ctk.CTkFrame(self.shell, fg_color="transparent", corner_radius=0)
        footer.pack(fill=tk.X, pady=(12, 0))
        ui_foundation.ctk_quiet_button(
            footer,
            config.ui("Đóng", "Close"),
            self.window.destroy,
            height=36,
            width=88,
        ).pack(side=tk.RIGHT)

        self.refresh()

    def refresh(self):
        snapshot = load_learning_progress(self.language_code)
        self._view = build_progress_view_model(
            snapshot,
            config.language_name(self.language_code),
            study_language_count=len(config.study_codes()),
        )
        self._render(self._view)

    def _clear_body(self):
        for child in self.body.winfo_children():
            child.destroy()

    def _section(self, title: str):
        ctk = ui_foundation.init_ctk()
        card = ui_foundation.ctk_card(self.body, corner_radius=14)
        card.pack(fill=tk.X, pady=(0, 12), padx=(0, 6))
        inner = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        inner.pack(fill=tk.X, padx=18, pady=14)
        ui_foundation.ctk_label(inner, title, size=15, weight="bold").pack(
            anchor="w", pady=(0, 8)
        )
        return inner

    def _render(self, view: ProgressViewModel):
        ctk = ui_foundation.init_ctk()
        self._clear_body()
        self.language_label.configure(text=view.language_label)
        ui_foundation.set_widget_enabled(
            self.change_lang_button, bool(view.can_change_language)
        )

        # 1. Vocabulary headline — practiced + new (hide dense technical stats)
        headline = self._section(config.ui("Từ vựng", "Vocabulary"))
        ui_foundation.ctk_label(
            headline, view.practiced_label, size=20, weight="bold"
        ).pack(anchor="w")
        ui_foundation.ctk_label(
            headline, view.new_label, size=12, muted=True
        ).pack(anchor="w", pady=(4, 0))
        if view.overview_hint:
            ui_foundation.ctk_label(
                headline,
                view.overview_hint,
                size=12,
                muted=True,
                wraplength=460,
            ).pack(anchor="w", pady=(8, 0))
        elif view.empty_vocab:
            ui_foundation.ctk_label(
                headline,
                config.ui(
                    "Chưa có từ trong kho. Thêm từ ở mục Từ để bắt đầu.",
                    "No words in your library yet. Add words under Words to begin.",
                ),
                size=12,
                muted=True,
                wraplength=460,
            ).pack(anchor="w", pady=(8, 0))

        # 2. Seven-day activity strip
        recent = self._section(view.recent_days_title)
        if view.no_attempts:
            ui_foundation.ctk_label(
                recent,
                config.ui(
                    "Chưa có hoạt động trong 7 ngày gần đây.",
                    "No activity in the last 7 days.",
                ),
                size=12,
                muted=True,
            ).pack(anchor="w")
        else:
            for row in view.recent_days:
                block = ctk.CTkFrame(recent, fg_color="transparent", corner_radius=0)
                block.pack(fill=tk.X, pady=3)
                date_lbl = ui_foundation.ctk_label(block, row.date_label, size=12)
                date_lbl.configure(width=96)
                date_lbl.pack(side=tk.LEFT)
                bar_width = max(4, int(130 * row.bar_ratio)) if row.attempt_count else 6
                canvas = tk.Canvas(
                    block,
                    width=134,
                    height=12,
                    highlightthickness=0,
                    bg=ui_foundation.COLOR_CARD,
                )
                canvas.pack(side=tk.LEFT, padx=(6, 10))
                fill = (
                    ui_foundation.COLOR_PRIMARY
                    if row.attempt_count
                    else ui_foundation.COLOR_BORDER
                )
                canvas.create_rectangle(0, 2, bar_width, 10, fill=fill, width=0)
                ui_foundation.ctk_label(
                    block, row.summary_label, size=11, muted=True
                ).pack(side=tk.LEFT)

        # 3. Words to practice (Mistake Book attention — not due reviews)
        practice = self._section(config.ui("Từ cần luyện", "Words to practice"))
        self._render_practice_block(practice, view)

        # 4. Recent independent vocabulary answers
        answers = self._section(view.recent_attempts_title)
        if not view.recent_attempts:
            ui_foundation.ctk_label(
                answers,
                config.ui("Chưa có câu trả lời gần đây.", "No recent answers."),
                size=12,
                muted=True,
            ).pack(anchor="w")
        else:
            for item in view.recent_attempts[:8]:
                block = ctk.CTkFrame(
                    answers, fg_color=ui_foundation.COLOR_BG, corner_radius=10
                )
                block.pack(fill=tk.X, anchor="w", pady=(0, 6))
                inner = ctk.CTkFrame(block, fg_color="transparent", corner_radius=0)
                inner.pack(fill=tk.X, padx=10, pady=8)
                ui_foundation.ctk_label(inner, item.word, size=12, weight="bold").pack(
                    anchor="w"
                )
                ui_foundation.ctk_label(
                    inner,
                    f"{item.when_label} · {item.result_label}",
                    size=11,
                    muted=True,
                ).pack(anchor="w")

        # 5. Optional read-only sentence-practice summary (env-gated)
        self._render_sentence_summary()

    def _render_practice_block(self, parent, view: ProgressViewModel):
        ctk = ui_foundation.init_ctk()
        from mistake_book import load_mistake_summaries, resolve_practice_entries
        from study_data import open_study_data

        summaries = load_mistake_summaries(language_code=self.language_code)
        self._practice_entries = []

        if view.no_attention or not summaries:
            ui_foundation.ctk_label(
                parent,
                config.ui(
                    "Không có từ nào cần chú ý lúc này.",
                    "No words need attention right now.",
                ),
                size=12,
                muted=True,
                wraplength=460,
            ).pack(anchor="w")
            return

        try:
            bundle = open_study_data(self.language_code)
            self._practice_entries = resolve_practice_entries(
                summaries, bundle.vocab.all()
            )
        except Exception:
            self._practice_entries = []

        ui_foundation.ctk_label(parent, view.attention_label, size=12, muted=True).pack(
            anchor="w", pady=(0, 4)
        )
        for summary in summaries[:6]:
            word = str(getattr(summary, "word", "") or "")
            prompt = str(getattr(summary, "prompt", "") or "").strip()
            count = int(getattr(summary, "attention_count", 0) or 0)
            if prompt and len(prompt) > 40:
                prompt = prompt[:37] + "…"
            detail = prompt or config.ui(
                f"{count} lần cần chú ý",
                f"{count} attention event(s)",
            )
            ui_foundation.ctk_label(
                parent, f"• {word} — {detail}", size=12, muted=True
            ).pack(anchor="w", pady=1)

        actions = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        actions.pack(fill=tk.X, pady=(12, 0))
        practice_btn = ui_foundation.ctk_primary_button(
            actions,
            config.ui("Luyện các từ này", "Practice these words"),
            self._start_practice,
            height=36,
            font_size=12,
            width=144,
        )
        practice_btn.pack(side=tk.LEFT)
        if not self._practice_entries:
            ui_foundation.set_widget_enabled(practice_btn, False)
        ui_foundation.ctk_secondary_button(
            actions,
            config.ui("Mở sổ lỗi", "Open Mistake Book"),
            self._open_mistake_book,
            height=36,
            font_size=12,
            width=120,
            corner_radius=10,
        ).pack(side=tk.LEFT, padx=(8, 0))

    def _render_sentence_summary(self):
        from sentence_skill_summary import load_sentence_practice_summary_for_language

        summary = load_sentence_practice_summary_for_language(
            self.language_code,
            allow_open=True,
        )
        if summary.status == "disabled":
            return

        box = self._section(summary.title)
        ui_foundation.ctk_label(
            box, summary.subtitle, size=12, muted=True, wraplength=460
        ).pack(anchor="w")
        if summary.status == "ok":
            for line in summary.detail_lines:
                ui_foundation.ctk_label(box, line, size=12, muted=True).pack(
                    anchor="w", pady=(4, 0)
                )
            if summary.suggestion:
                ui_foundation.ctk_label(
                    box,
                    summary.suggestion,
                    size=12,
                    muted=True,
                    wraplength=460,
                ).pack(anchor="w", pady=(6, 0))
        ui_foundation.ctk_label(
            box,
            summary.device_local_note,
            size=11,
            muted=True,
            wraplength=460,
        ).pack(anchor="w", pady=(8, 0))

    def _binding_still_current(self) -> bool:
        if str(self.language_code or "").strip().lower() != self._bound_language:
            return False
        try:
            from study_data import is_signed_in

            current = (
                f"account:{int(config.account_user_id() or 0)}"
                if is_signed_in()
                else "guest"
            )
        except Exception:
            current = "guest"
        return current == self._bound_account

    def _close_child_windows(self):
        for attr in ("practice_window", "mistake_book_window"):
            win = getattr(self, attr, None)
            if win is None:
                continue
            try:
                if win.winfo_exists():
                    win.destroy()
            except tk.TclError:
                pass
            setattr(self, attr, None)

    def _start_practice(self):
        """Reuse Mistake Book practice workflow (authorized VocabQuizApp path)."""
        if not self._binding_still_current():
            return
        if self.practice_window is not None:
            try:
                if self.practice_window.winfo_exists():
                    self.practice_window.lift()
                    return
            except tk.TclError:
                pass

        from mistake_book import load_mistake_summaries, practice_target, resolve_practice_entries
        from study_data import open_study_data

        if not self._binding_still_current():
            return
        bundle = open_study_data(self.language_code)
        summaries = load_mistake_summaries(language_code=self.language_code)
        entries = resolve_practice_entries(summaries, bundle.vocab.all())
        self._practice_entries = entries
        if not entries:
            return
        if not self._binding_still_current():
            return

        from quiz_app import VocabQuizApp

        opened_language = self._bound_language
        opened_account = self._bound_account
        self.practice_window = tk.Toplevel(self.window)
        ui_common.own_toplevel(self.practice_window, self.window)

        def on_closed():
            self.practice_window = None
            if (
                self._bound_language != opened_language
                or self._bound_account != opened_account
                or not self._binding_still_current()
            ):
                return
            try:
                if self.window.winfo_exists():
                    self.refresh()
            except tk.TclError:
                pass

        VocabQuizApp(
            self.practice_window,
            store=bundle.vocab,
            progress=bundle.progress,
            quiz_entries=entries,
            target=practice_target(len(entries)),
            language_code=self.language_code,
            required=False,
            locked=False,
            allow_manage=False,
            window_title=config.ui("Luyện từ lỗi", "Practice mistakes"),
            on_closed=on_closed,
        )

    def _open_mistake_book(self):
        from mistake_book_app import MistakeBookApp

        if not self._binding_still_current():
            return
        existing = self.mistake_book_window
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    return
            except tk.TclError:
                pass
        win = tk.Toplevel(self.window)
        ui_common.own_toplevel(win, self.window)
        self.mistake_book_window = win
        MistakeBookApp(win, language_code=self.language_code)

    def _change_language(self):
        codes = config.study_codes()
        if len(codes) <= 1:
            return
        ctk = ui_foundation.init_ctk()
        dialog = tk.Toplevel(self.window)
        dialog.title(config.ui("Chọn ngôn ngữ", "Choose language"))
        dialog.resizable(False, False)
        dialog.transient(self.window)
        try:
            dialog.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        shell = ui_foundation.ctk_shell(dialog, padx=16, pady=16)
        card = ui_foundation.ctk_card(shell, corner_radius=14)
        card.pack(fill=tk.BOTH, expand=True)
        frame = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
        frame.pack(padx=18, pady=16)
        ui_foundation.ctk_label(
            frame,
            config.ui(
                "Xem tiến độ ngôn ngữ nào?",
                "Progress for which language?",
            ),
            size=14,
            weight="bold",
        ).pack(anchor="w", pady=(0, 12))
        for code in codes:
            ui_foundation.ctk_secondary_button(
                frame,
                config.language_name(code),
                lambda c=code: self._select_language(c, dialog),
                width=210,
            ).pack(fill=tk.X, pady=4)

    def _select_language(self, code: str, dialog: tk.Toplevel):
        dialog.destroy()
        self._close_child_windows()
        self.language_code = str(code or "").strip().lower()
        self._bound_language = self.language_code
        config.set_language(code)
        self.refresh()
