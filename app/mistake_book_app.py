"""Mistake Book v1 — màn hình xem từ cần chú ý (đọc từ AttemptHistory)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import brand
import config
import ui_common
import ui_foundation
from friendly_time import friendly_moment
from mistake_book import (
    STATUS_HINT,
    STATUS_NEAR,
    STATUS_WRONG,
    MistakeSummary,
    attention_status,
    load_mistake_summaries,
    practice_target,
    resolve_practice_entries,
)
from progress import Progress
from vocab_store import VocabStore


def status_label(summary: MistakeSummary) -> str:
    """Localized label from verdict / hint_used — no AI copy."""
    key = attention_status(summary.last_verdict, summary.last_hint_used)
    if key == STATUS_HINT:
        return config.ui("Đã xem gợi ý", "Used a hint")
    if key == STATUS_NEAR:
        return config.ui("Gần đúng", "Almost correct")
    if key == STATUS_WRONG:
        return config.ui("Sai", "Wrong")
    return config.ui("Cần luyện lại", "Practice again")


def format_item_lines(summary: MistakeSummary) -> list[str]:
    """Pure view-model lines for one list row (testable without Tk)."""
    return [
        summary.word,
        summary.prompt,
        config.ui(
            f"Bạn trả lời: {summary.last_user_answer or '—'}",
            f"Your answer: {summary.last_user_answer or '—'}",
        ),
        config.ui(
            f"Đáp án đúng: {summary.expected_answer or '—'}",
            f"Correct answer: {summary.expected_answer or '—'}",
        ),
        config.ui(
            f"{status_label(summary)} · {summary.attention_count} lần",
            f"{status_label(summary)} · {summary.attention_count}×",
        ),
        friendly_moment(summary.last_timestamp),
    ]


class MistakeBookApp:
    """Cửa sổ Mistake Book — reload mỗi lần mở / bấm Làm mới."""

    def __init__(self, window: tk.Misc, language_code: str = None):
        self.window = window
        self.language_code = language_code or config.active_code()
        config.set_language(self.language_code)

        self.window.title(
            f"{brand.NAME} — " + config.ui("Từ hay sai", "Tricky words")
        )
        ctk = ui_foundation.init_ctk()
        ui_foundation.paint_root(window)
        try:
            self.window.geometry("600x580")
            self.window.minsize(480, 400)
            self.window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass

        self.practice_window = None
        self._practice_entries: list = []
        self._info_label = None

        self.root = ui_foundation.ctk_shell(window, padx=22, pady=18)

        header = ctk.CTkFrame(self.root, fg_color="transparent", corner_radius=0)
        header.pack(fill=tk.X)
        ui_foundation.ctk_label(
            header, config.ui("Từ hay sai", "Tricky words"), size=22, weight="bold"
        ).pack(side=tk.LEFT)
        ui_foundation.ctk_quiet_button(
            header,
            config.ui("Làm mới", "Refresh"),
            self.refresh,
            height=34,
            width=92,
        ).pack(side=tk.RIGHT)

        self.meta_label = ui_foundation.ctk_label(self.root, "", size=12, muted=True)
        self.meta_label.pack(anchor="w", pady=(6, 4))

        self.info_label = ui_foundation.ctk_label(
            self.root, "", size=12, muted=True, wraplength=520
        )
        self.info_label.pack(anchor="w", pady=(0, 8))

        self.scroll = ui_foundation.ctk_scrollable(self.root)
        self.scroll.pack(fill=tk.BOTH, expand=True)
        self.scroll_body = self.scroll

        self.empty_label = ui_foundation.ctk_label(
            self.root,
            "",
            size=12,
            muted=True,
            wraplength=500,
            justify="left",
        )

        footer = ctk.CTkFrame(self.root, fg_color="transparent", corner_radius=0)
        footer.pack(fill=tk.X, pady=(12, 0))
        self.practice_button = ui_foundation.ctk_primary_button(
            footer,
            config.ui("Luyện lại", "Practice again"),
            self._start_practice,
            height=38,
            width=140,
        )
        self.practice_button.pack(side=tk.LEFT)
        ui_foundation.ctk_quiet_button(
            footer,
            config.ui("Đóng", "Close"),
            self.window.destroy,
            height=38,
            width=88,
        ).pack(side=tk.RIGHT)

        self.refresh()

    def refresh(self):
        for child in self.scroll_body.winfo_children():
            child.destroy()
        self.empty_label.pack_forget()
        self.info_label.configure(text="")

        from study_data import open_study_data

        bundle = open_study_data(self.language_code)
        summaries = load_mistake_summaries(language_code=self.language_code)
        store = bundle.vocab
        self._practice_entries = resolve_practice_entries(summaries, store.all())

        lang_name = config.language_name(self.language_code)
        self.meta_label.configure(
            text=config.ui(
                f"{lang_name} · {len(summaries)} từ cần luyện lại",
                f"{lang_name} · {len(summaries)} words to practice again",
            )
        )

        if not summaries:
            ui_foundation.set_widget_enabled(self.practice_button, False)
            self.empty_label.configure(
                text=config.ui(
                    "Chưa có từ nào hay sai.\n"
                    "Từ nào bạn trả lời sai sẽ xuất hiện ở đây.",
                    "No tricky words yet.\n"
                    "Words you get wrong will show up here.",
                )
            )
            self.empty_label.pack(anchor="w", pady=20)
            return

        if not self._practice_entries:
            ui_foundation.set_widget_enabled(self.practice_button, False)
            self.info_label.configure(
                text=config.ui(
                    "Những từ này đã bị xóa khỏi danh sách nên chưa luyện được. Hãy thêm "
                    "lại nếu bạn muốn học.",
                    "These words were removed from your list. Add them back if you want "
                    "to practice them.",
                )
            )
        else:
            ui_foundation.set_widget_enabled(self.practice_button, True)
            skipped = len(summaries) - len(self._practice_entries)
            if skipped > 0:
                self.info_label.configure(
                    text=config.ui(
                        f"{skipped} từ đã bị xóa khỏi danh sách nên sẽ được bỏ qua khi "
                        "luyện.",
                        f"{skipped} word(s) were removed from your list and will be "
                        "skipped.",
                    )
                )

        for summary in summaries:
            self._add_row(summary)

    def _start_practice(self):
        if self.practice_window is not None and self.practice_window.winfo_exists():
            self.practice_window.lift()
            return

        # Re-resolve in case vocab changed since last refresh.
        from study_data import open_study_data

        bundle = open_study_data(self.language_code)
        summaries = load_mistake_summaries(language_code=self.language_code)
        store = bundle.vocab
        entries = resolve_practice_entries(summaries, store.all())
        self._practice_entries = entries
        if not entries:
            ui_foundation.set_widget_enabled(self.practice_button, False)
            self.info_label.configure(
                text=config.ui(
                    "Chưa có từ nào để luyện lúc này.",
                    "There are no words to practice right now.",
                )
            )
            return

        from quiz_app import VocabQuizApp

        target = practice_target(len(entries))
        self.practice_window = tk.Toplevel(self.window)
        ui_common.own_toplevel(self.practice_window, self.window)
        VocabQuizApp(
            self.practice_window,
            store=bundle.vocab,
            progress=bundle.progress,
            quiz_entries=entries,
            target=target,
            language_code=self.language_code,
            required=False,
            locked=False,
            allow_manage=False,
            window_title=config.ui("Luyện lại", "Practice again"),
            on_closed=self._on_practice_closed,
        )

    def _on_practice_closed(self):
        self.practice_window = None
        try:
            if self.window.winfo_exists():
                self.refresh()
        except tk.TclError:
            pass

    def _add_row(self, summary: MistakeSummary):
        ctk = ui_foundation.init_ctk()
        outer = ui_foundation.ctk_card(self.scroll_body, corner_radius=14)
        outer.pack(fill=tk.X, pady=(0, 10), padx=(0, 6))
        card = ctk.CTkFrame(outer, fg_color="transparent", corner_radius=0)
        card.pack(fill=tk.X, padx=16, pady=12)

        ui_foundation.ctk_label(card, summary.word, size=15, weight="bold").pack(
            anchor="w"
        )
        if summary.prompt:
            ui_foundation.ctk_label(card, summary.prompt, size=12, muted=True).pack(
                anchor="w", pady=(1, 4)
            )

        ui_foundation.ctk_label(
            card,
            config.ui(
                f"Bạn trả lời: {summary.last_user_answer or '—'}",
                f"Your answer: {summary.last_user_answer or '—'}",
            ),
            size=12,
            muted=True,
        ).pack(anchor="w")
        ui_foundation.ctk_label(
            card,
            config.ui(
                f"Đáp án đúng: {summary.expected_answer or '—'}",
                f"Correct answer: {summary.expected_answer or '—'}",
            ),
            size=12,
        ).pack(anchor="w")

        key = attention_status(summary.last_verdict, summary.last_hint_used)
        if key == STATUS_WRONG:
            status_color = ui_foundation.COLOR_ERROR_TEXT
            chip_bg = ui_foundation.COLOR_ERROR_BG
        elif key == STATUS_NEAR:
            status_color = ui_common.COLOR_WARN
            chip_bg = ui_foundation.COLOR_WARM
        else:
            status_color = ui_foundation.COLOR_TEXT
            chip_bg = ui_foundation.COLOR_SOFT
        ui_foundation.ctk_badge(
            card,
            config.ui(
                f"{status_label(summary)} · {summary.attention_count} lần",
                f"{status_label(summary)} · {summary.attention_count}×",
            ),
            fg_color=chip_bg,
            text_color=status_color,
        ).pack(anchor="w", pady=(8, 2))
        when = friendly_moment(summary.last_timestamp)
        if when:
            ui_foundation.ctk_label(
                card, when, size=11, muted=True
            ).pack(anchor="w", pady=(2, 0))
