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

        ui_common.apply_theme(window)
        ui_foundation.paint_root(window)
        try:
            window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        window.title(
            f"{config.APP_NAME} — {config.ui('Bạn', 'You')}"
        )
        window.geometry("560x680")
        window.minsize(480, 520)

        self.shell = ttk.Frame(window, padding=ui_common.PAD_PAGE)
        self.shell.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(self.shell)
        header.pack(fill=tk.X)
        ttk.Label(
            header, text=config.ui("Bạn", "You"), style="Page.TLabel"
        ).pack(side=tk.LEFT)
        ttk.Button(
            header,
            text=config.ui("Làm mới", "Refresh"),
            style="Small.TButton",
            command=self.refresh,
        ).pack(side=tk.RIGHT)

        lang_row = ttk.Frame(self.shell)
        lang_row.pack(fill=tk.X, pady=(ui_common.GAP_SECTION, ui_common.GAP_SECTION))
        self.language_label = ttk.Label(lang_row, text="", style="H2.TLabel")
        self.language_label.pack(side=tk.LEFT)
        self.change_lang_button = ttk.Button(
            lang_row,
            text=config.ui("Đổi", "Change"),
            style="Small.TButton",
            command=self._change_language,
        )
        self.change_lang_button.pack(side=tk.RIGHT)

        self.scroll = ui_common.ScrollableFrame(self.shell)
        self.scroll.pack(fill=tk.BOTH, expand=True)
        self.body = self.scroll.body

        footer = ttk.Frame(self.shell)
        footer.pack(fill=tk.X, pady=(ui_common.GAP_SECTION, 0))
        ttk.Button(
            footer,
            text=config.ui("Đóng", "Close"),
            command=self.window.destroy,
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

    def _section(self, title: str) -> ttk.Frame:
        box = ttk.LabelFrame(
            self.body,
            text=title,
            style="Card.TLabelframe",
            padding=ui_common.PAD_CARD,
        )
        box.pack(fill=tk.X, pady=(0, ui_common.GAP_SECTION))
        return box

    def _render(self, view: ProgressViewModel):
        self._clear_body()
        self.language_label.config(text=view.language_label)
        if view.can_change_language:
            self.change_lang_button.state(["!disabled"])
        else:
            self.change_lang_button.state(["disabled"])

        # 1. Vocabulary headline — practiced + new (hide dense technical stats)
        headline = self._section(config.ui("Từ vựng", "Vocabulary"))
        ttk.Label(headline, text=view.practiced_label, style="H2.TLabel").pack(anchor="w")
        ttk.Label(headline, text=view.new_label, style="Muted.TLabel").pack(
            anchor="w", pady=(4, 0)
        )
        if view.overview_hint:
            ttk.Label(
                headline,
                text=view.overview_hint,
                style="Muted.TLabel",
                wraplength=460,
            ).pack(anchor="w", pady=(8, 0))
        elif view.empty_vocab:
            ttk.Label(
                headline,
                text=config.ui(
                    "Chưa có từ trong kho. Thêm từ ở mục Từ để bắt đầu.",
                    "No words in your library yet. Add words under Words to begin.",
                ),
                style="Muted.TLabel",
                wraplength=460,
            ).pack(anchor="w", pady=(8, 0))

        # 2. Seven-day activity strip
        recent = self._section(view.recent_days_title)
        if view.no_attempts:
            ttk.Label(
                recent,
                text=config.ui(
                    "Chưa có hoạt động trong 7 ngày gần đây.",
                    "No activity in the last 7 days.",
                ),
                style="Muted.TLabel",
            ).pack(anchor="w")
        else:
            for row in view.recent_days:
                block = ttk.Frame(recent)
                block.pack(fill=tk.X, pady=2)
                ttk.Label(block, text=row.date_label, width=12).pack(side=tk.LEFT)
                bar_width = max(4, int(120 * row.bar_ratio)) if row.attempt_count else 4
                canvas = tk.Canvas(
                    block,
                    width=124,
                    height=10,
                    highlightthickness=0,
                    bg=ui_foundation.COLOR_BG,
                )
                canvas.pack(side=tk.LEFT, padx=(6, 8))
                fill = (
                    ui_common.COLOR_OK
                    if row.attempt_count
                    else ui_common.COLOR_MUTED
                )
                canvas.create_rectangle(0, 1, bar_width, 9, fill=fill, width=0)
                ttk.Label(block, text=row.summary_label, style="Muted.TLabel").pack(
                    side=tk.LEFT
                )

        # 3. Words to practice (Mistake Book attention — not due reviews)
        practice = self._section(config.ui("Từ cần luyện", "Words to practice"))
        self._render_practice_block(practice, view)

        # 4. Recent independent vocabulary answers
        answers = self._section(view.recent_attempts_title)
        if not view.recent_attempts:
            ttk.Label(
                answers,
                text=config.ui("Chưa có câu trả lời gần đây.", "No recent answers."),
                style="Muted.TLabel",
            ).pack(anchor="w")
        else:
            for item in view.recent_attempts[:8]:
                block = ttk.Frame(answers, padding=(0, 0, 0, 8))
                block.pack(fill=tk.X, anchor="w")
                ttk.Label(block, text=item.word).pack(anchor="w")
                ttk.Label(
                    block,
                    text=f"{item.when_label} · {item.result_label}",
                    style="Muted.TLabel",
                ).pack(anchor="w")

        # 5. Optional read-only sentence-practice summary (env-gated)
        self._render_sentence_summary()

    def _render_practice_block(self, parent: ttk.Frame, view: ProgressViewModel):
        from mistake_book import load_mistake_summaries, resolve_practice_entries
        from study_data import open_study_data

        summaries = load_mistake_summaries(language_code=self.language_code)
        self._practice_entries = []

        if view.no_attention or not summaries:
            ttk.Label(
                parent,
                text=config.ui(
                    "Không có từ nào cần chú ý lúc này.",
                    "No words need attention right now.",
                ),
                style="Muted.TLabel",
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

        ttk.Label(parent, text=view.attention_label, style="Muted.TLabel").pack(
            anchor="w"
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
            ttk.Label(
                parent, text=f"{word} — {detail}", style="Muted.TLabel"
            ).pack(anchor="w", pady=1)

        actions = ttk.Frame(parent)
        actions.pack(fill=tk.X, pady=(10, 0))
        practice_btn = ttk.Button(
            actions,
            text=config.ui("Luyện các từ này", "Practice these words"),
            style="Primary.TButton",
            command=self._start_practice,
        )
        practice_btn.pack(side=tk.LEFT)
        if not self._practice_entries:
            practice_btn.state(["disabled"])
        ttk.Button(
            actions,
            text=config.ui("Mở sổ lỗi", "Open Mistake Book"),
            style="Secondary.TButton",
            command=self._open_mistake_book,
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
        ttk.Label(
            box, text=summary.subtitle, style="Muted.TLabel", wraplength=460
        ).pack(anchor="w")
        if summary.status == "ok":
            for line in summary.detail_lines:
                ttk.Label(box, text=line, style="Muted.TLabel").pack(
                    anchor="w", pady=(4, 0)
                )
            if summary.suggestion:
                ttk.Label(
                    box,
                    text=summary.suggestion,
                    style="Muted.TLabel",
                    wraplength=460,
                ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            box,
            text=summary.device_local_note,
            style="Muted.TLabel",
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
        dialog = tk.Toplevel(self.window)
        dialog.title(config.ui("Chọn ngôn ngữ", "Choose language"))
        dialog.resizable(False, False)
        dialog.transient(self.window)
        frame = ttk.Frame(dialog, padding=16)
        frame.pack()
        ttk.Label(
            frame,
            text=config.ui(
                "Xem tiến độ ngôn ngữ nào?",
                "Progress for which language?",
            ),
        ).pack(anchor="w", pady=(0, 8))
        for code in codes:
            ttk.Button(
                frame,
                text=config.language_name(code),
                style="Secondary.TButton",
                command=lambda c=code: self._select_language(c, dialog),
            ).pack(fill=tk.X, pady=2)

    def _select_language(self, code: str, dialog: tk.Toplevel):
        dialog.destroy()
        self._close_child_windows()
        self.language_code = str(code or "").strip().lower()
        self._bound_language = self.language_code
        config.set_language(code)
        self.refresh()
