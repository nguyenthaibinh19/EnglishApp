"""Mistake Book v1 — màn hình xem từ cần chú ý (đọc từ AttemptHistory)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import config
import ui_common
import ui_foundation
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
    return config.ui("Cần chú ý", "Needs attention")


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
            f"Đáp án: {summary.expected_answer or '—'}",
            f"Expected: {summary.expected_answer or '—'}",
        ),
        config.ui(
            f"Cần chú ý: {summary.attention_count} lần · {status_label(summary)}",
            f"Needs attention: {summary.attention_count}× · {status_label(summary)}",
        ),
        summary.last_timestamp,
    ]


class MistakeBookApp:
    """Cửa sổ Mistake Book — reload mỗi lần mở / bấm Làm mới."""

    def __init__(self, window: tk.Misc, language_code: str = None):
        self.window = window
        self.language_code = language_code or config.active_code()
        config.set_language(self.language_code)

        self.window.title(
            f"{config.APP_NAME} — " + config.ui("Sổ lỗi", "Mistake Book")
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
            header, config.ui("Sổ lỗi", "Mistake Book"), size=22, weight="bold"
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
            config.ui("Luyện từ lỗi", "Practice mistakes"),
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
                f"{lang_name} · {len(summaries)} từ cần chú ý",
                f"{lang_name} · {len(summaries)} words need attention",
            )
        )

        if not summaries:
            ui_foundation.set_widget_enabled(self.practice_button, False)
            self.empty_label.configure(
                text=config.ui(
                    "Chưa có từ nào cần chú ý.\n"
                    "Hãy tiếp tục học — những từ khó sẽ xuất hiện ở đây.",
                    "No vocabulary needs attention yet.\n"
                    "Keep studying and your difficult words will appear here.",
                )
            )
            self.empty_label.pack(anchor="w", pady=20)
            return

        if not self._practice_entries:
            ui_foundation.set_widget_enabled(self.practice_button, False)
            self.info_label.configure(
                text=config.ui(
                    "Các từ trong sổ lỗi không còn trong kho từ hiện tại, "
                    "nên chưa luyện được. Hãy thêm lại từ hoặc học tiếp.",
                    "Listed words are no longer in the current vocabulary, "
                    "so practice isn’t available. Re-add them or keep studying.",
                )
            )
        else:
            ui_foundation.set_widget_enabled(self.practice_button, True)
            skipped = len(summaries) - len(self._practice_entries)
            if skipped > 0:
                self.info_label.configure(
                    text=config.ui(
                        f"{skipped} từ trong lịch sử không còn trong kho — sẽ bỏ qua khi luyện.",
                        f"{skipped} history word(s) missing from vocabulary — skipped in practice.",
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
                    "Không có từ nào trong kho để luyện lúc này.",
                    "No vocabulary entries are available to practice right now.",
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
            window_title=config.ui("Luyện từ lỗi", "Practice mistakes"),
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
                f"Đáp án: {summary.expected_answer or '—'}",
                f"Expected: {summary.expected_answer or '—'}",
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
            chip_bg = ui_foundation.COLOR_SOFT_GREEN
        ui_foundation.ctk_badge(
            card,
            config.ui(
                f"Cần chú ý: {summary.attention_count} lần · {status_label(summary)}",
                f"Needs attention: {summary.attention_count}× · {status_label(summary)}",
            ),
            fg_color=chip_bg,
            text_color=status_color,
        ).pack(anchor="w", pady=(8, 2))
        if summary.last_timestamp:
            ui_foundation.ctk_label(
                card, summary.last_timestamp, size=11, muted=True
            ).pack(anchor="w", pady=(2, 0))
