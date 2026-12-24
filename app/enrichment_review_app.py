"""Enrichment Review dialog (Phase 15B).

Reusable Tk component. Production Word Detail only opens this when an
enrichment provider is explicitly configured — no fake data for real users.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

import ai_notice
import config
import ui_common
import ui_foundation
from vocabulary_enrichment import (
    EnrichmentApplySelection,
    EnrichmentDraft,
    EnrichmentReviewState,
    VocabularyEnrichmentService,
    apply_enrichment,
    build_review_state,
)


class EnrichmentReviewDialog:
    """Show current vs suggested enrichment; apply only selected fields."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        entry: dict,
        draft: EnrichmentDraft,
        on_apply: Optional[Callable[[EnrichmentApplySelection], None]] = None,
        form_labels: Optional[dict] = None,
    ):
        self.entry = entry
        self.draft = draft
        self.on_apply = on_apply
        self._vars: dict[str, tk.BooleanVar] = {}
        self._suggested_vars: dict[str, tk.StringVar] = {}

        labels = form_labels or {
            "plural": config.ui("Số nhiều", "Plural"),
            "past": config.ui("Quá khứ", "Past"),
            "past_participle": config.ui("Quá khứ phân từ", "Past participle"),
            "comparative": config.ui("So sánh hơn", "Comparative"),
            "superlative": config.ui("So sánh nhất", "Superlative"),
        }
        self.state = build_review_state(entry, draft, form_labels=labels)

        self.dialog = tk.Toplevel(parent)
        self.dialog.title(config.ui("Thêm thông tin cho từ", "Add word details"))
        self.dialog.resizable(True, True)
        self.dialog.transient(parent)
        try:
            self.dialog.geometry("540x520")
            self.dialog.minsize(480, 360)
            self.dialog.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        self._build()

    def _build(self):
        ctk = ui_foundation.init_ctk()
        shell = ui_foundation.ctk_shell(self.dialog, padx=20, pady=18)

        ui_foundation.ctk_label(
            shell, config.ui("Thêm thông tin cho từ", "Add word details"), size=20, weight="bold"
        ).pack(anchor="w", pady=(0, 6))
        ui_foundation.ctk_label(
            shell,
            config.ui(
                "Chọn những thông tin bạn muốn thêm. Phần không chọn sẽ giữ nguyên.",
                "Pick what you want to add. Anything you leave out stays as it is.",
            ),
            size=12,
            muted=True,
            wraplength=480,
        ).pack(anchor="w")

        source = self.state.source
        ui_foundation.ctk_label(
            shell,
            config.ui(f"Nguồn: {source}", f"Source: {source}"),
            size=11,
            muted=True,
        ).pack(anchor="w", pady=(4, 12))

        items = self.state.visible_items()
        ai_notice.add_row(
            shell,
            ai_notice.WORD,
            lambda: "\n".join(f"{item.label}: {item.suggested}" for item in items),
            pady=(0, 8),
        )
        scroll = ui_foundation.ctk_scrollable(shell)
        scroll.pack(fill=tk.BOTH, expand=True)

        if not items:
            ui_foundation.ctk_label(
                scroll,
                config.ui("Không có gợi ý.", "No suggestions."),
                size=12,
                muted=True,
            ).pack(anchor="w")
        else:
            for item in items:
                card = ui_foundation.ctk_card(scroll, corner_radius=14)
                card.pack(fill=tk.X, pady=(0, 10), padx=(0, 6))
                block = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
                block.pack(fill=tk.X, padx=16, pady=12)
                selected = tk.BooleanVar(value=item.selected)
                self._vars[item.key] = selected
                ui_foundation.ctk_checkbox(
                    block,
                    item.label,
                    variable=selected,
                ).pack(anchor="w")
                ui_foundation.ctk_label(
                    block,
                    config.ui(
                        f"Hiện tại: {item.current}",
                        f"Current: {item.current}",
                    ),
                    size=11,
                    muted=True,
                    wraplength=440,
                ).pack(anchor="w", padx=(28, 0), pady=(4, 4))
                suggested_var = tk.StringVar(value=item.suggested)
                self._suggested_vars[item.key] = suggested_var
                row = ctk.CTkFrame(block, fg_color="transparent", corner_radius=0)
                row.pack(fill=tk.X, padx=(28, 0), pady=(2, 0))
                ui_foundation.ctk_label(
                    row,
                    config.ui("Gợi ý:", "Suggested:"),
                    size=12,
                    muted=True,
                ).pack(side=tk.LEFT)
                ui_foundation.ctk_entry(
                    row, textvariable=suggested_var, width=320, height=34
                ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0))

        buttons = ctk.CTkFrame(shell, fg_color="transparent", corner_radius=0)
        buttons.pack(fill=tk.X, pady=(12, 0))
        ui_foundation.ctk_primary_button(
            buttons,
            config.ui("Thêm phần đã chọn", "Add selected"),
            self._apply,
            height=36,
            width=148,
        ).pack(side=tk.LEFT, padx=(0, 8))
        ui_foundation.ctk_quiet_button(
            buttons,
            config.ui("Hủy", "Cancel"),
            self.dialog.destroy,
            height=36,
            width=84,
        ).pack(side=tk.LEFT)

    def _current_state(self) -> EnrichmentReviewState:
        state = self.state
        for key, var in self._vars.items():
            state = state.with_selection(key, bool(var.get()))
        for key, var in self._suggested_vars.items():
            state = state.with_suggested(key, var.get())
        return state

    def _apply(self):
        selection = self._current_state().to_selection()
        if callable(self.on_apply):
            self.on_apply(selection)
        self.dialog.destroy()


def open_enrichment_review(
    parent: tk.Misc,
    *,
    entry: dict,
    draft: EnrichmentDraft,
    on_apply: Optional[Callable[[EnrichmentApplySelection], None]] = None,
) -> EnrichmentReviewDialog:
    return EnrichmentReviewDialog(
        parent, entry=entry, draft=draft, on_apply=on_apply
    )


def apply_selected_via_service(
    service: VocabularyEnrichmentService,
    store,
    index: int,
    draft: EnrichmentDraft,
    selection: EnrichmentApplySelection,
) -> bool:
    """Helper for callers that already have a service instance."""
    return service.apply_to_store(store, index, draft, selection)


# Re-export for tests that want a pure apply without UI.
__all__ = [
    "EnrichmentReviewDialog",
    "open_enrichment_review",
    "apply_selected_via_service",
    "apply_enrichment",
]
