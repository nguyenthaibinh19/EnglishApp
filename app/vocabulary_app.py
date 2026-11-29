"""Vocabulary Library v2 + Word Detail v1 — learner-facing browse/edit UI."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

import config
import ui_common
import ui_foundation
from progress import Progress
from text_utils import entry_word, normalize
from vocabulary_model import entry_alternatives, entry_example, entry_meaning
from vocabulary_library import (
    FILTER_ALL,
    FILTER_ATTENTION,
    FILTER_DUE,
    FILTER_NEW,
    VocabularyDetail,
    VocabularyListItem,
    attention_status_label,
    attempt_status_label,
    build_vocabulary_detail,
    due_status_label,
    filter_vocabulary_items,
    learning_state_label,
    load_vocabulary_library,
    mastery_rate_label,
)
from vocab_store import VocabStore


def commit_vocab_edit(
    store,
    *,
    mode: str,
    word: str,
    meaning: str,
    extra: dict,
    store_index: int | None = None,
) -> tuple[bool, str]:
    """Persist an add/edit. Failure returns a user message and does not imply close."""
    try:
        if mode == "add":
            ok = bool(store.add(word, meaning, **extra))
        else:
            ok = bool(store.update(store_index, word, meaning, **extra))
    except Exception:
        return False, config.ui("Không lưu được.", "Could not save.")
    if ok:
        return True, ""
    if mode == "add":
        return (
            False,
            config.ui(
                "Từ đã tồn tại (sau chuẩn hóa) hoặc không lưu được.",
                "Word already exists (after normalization) or could not be saved.",
            ),
        )
    return False, config.ui("Không lưu được.", "Could not save.")


class VocabularyLibraryApp:
    """Browse/search vocabulary, open Word Detail, add/edit/delete via VocabStore."""

    def __init__(
        self,
        window: tk.Misc,
        language_code: str = None,
        focus_add: bool = False,
        on_saved=None,
    ):
        self.window = window
        self.language_code = language_code or config.active_code()
        self.on_saved = on_saved
        config.set_language(self.language_code)
        self.focus_add = focus_add

        self.items: list[VocabularyListItem] = []
        self.visible: list[VocabularyListItem] = []
        self.store: VocabStore | None = None
        self.progress: Progress | None = None
        self.attempts = []
        self.summaries = []
        self.detail_window = None

        self.window.title(
            f"{config.APP_NAME} — "
            + config.ui("Từ", "Words")
            + f" · {config.language_name(self.language_code)}"
        )
        ui_common.apply_theme(window)
        ui_foundation.paint_root(window)
        try:
            self.window.geometry("640x560")
            self.window.minsize(520, 420)
            self.window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass

        root = ttk.Frame(window, padding=ui_common.PAD_PAGE)
        root.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(root)
        header.pack(fill=tk.X)
        ttk.Label(
            header,
            text=config.ui(
                f"Từ — {config.language_name(self.language_code)}",
                f"Words — {config.language_name(self.language_code)}",
            ),
            style="Page.TLabel",
        ).pack(side=tk.LEFT)
        ttk.Button(
            header,
            text=config.ui("Thêm từ", "Add word"),
            style="Primary.TButton",
            command=self._add_word_dialog,
        ).pack(side=tk.RIGHT)

        self.count_label = ttk.Label(root, text="", style="Muted.TLabel")
        self.count_label.pack(anchor="w", pady=(8, 8))

        tools = ttk.Frame(root)
        tools.pack(fill=tk.X, pady=(0, 8))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_filters())
        search = ttk.Entry(
            tools,
            textvariable=self.search_var,
            font=ui_common.FONT_BODY,
        )
        search.pack(side=tk.TOP, fill=tk.X, pady=(0, 6))
        search.insert(0, "")
        self._search_entry = search
        filter_row = ttk.Frame(tools)
        filter_row.pack(fill=tk.X)
        self.filter_var = tk.StringVar()
        filter_box = ttk.Combobox(
            filter_row,
            textvariable=self.filter_var,
            state="readonly",
            width=18,
        )
        filter_box.pack(side=tk.LEFT)
        self._localize_filter_box(filter_box)
        filter_box.bind("<<ComboboxSelected>>", lambda _e: self._apply_filters())

        list_frame = ttk.Frame(root)
        list_frame.pack(fill=tk.BOTH, expand=True)
        self.listbox = tk.Listbox(
            list_frame,
            font=ui_common.FONT_BODY,
            activestyle="none",
            bg=ui_foundation.COLOR_CARD,
            fg=ui_foundation.COLOR_TEXT,
            selectbackground=ui_foundation.COLOR_SOFT_GREEN,
            selectforeground=ui_foundation.COLOR_TEXT,
            highlightthickness=1,
            highlightbackground=ui_foundation.COLOR_BORDER,
            relief=tk.FLAT,
            borderwidth=0,
        )
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.bind("<Double-Button-1>", self._open_selected_detail)
        self.listbox.bind("<Return>", self._open_selected_detail)

        self.empty_label = ttk.Label(
            root, text="", style="Muted.TLabel", wraplength=560, justify="left"
        )

        footer = ttk.Frame(root)
        footer.pack(fill=tk.X, pady=(12, 0))
        ttk.Button(
            footer,
            text=config.ui("Mở chi tiết", "Open detail"),
            style="Secondary.TButton",
            command=self._open_selected_detail,
        ).pack(side=tk.LEFT)
        ttk.Button(
            footer,
            text=config.ui("Nghe", "Hear"),
            command=self._hear_selected,
        ).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(
            footer,
            text=config.ui("Nghe chậm", "Slow"),
            command=self._hear_selected_slow,
        ).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(
            footer, text=config.ui("Đóng", "Close"), command=self.window.destroy
        ).pack(side=tk.RIGHT)
        self.audio_status = ttk.Label(
            root, text="", style="Muted.TLabel", wraplength=560, justify="left"
        )
        self.audio_status.pack(anchor="w", pady=(8, 0))

        self.reload()
        if focus_add:
            self.window.after(120, self._add_word_dialog)

    def _localize_filter_box(self, box: ttk.Combobox):
        # FILTER_* keys unchanged; learner copy uses "To review" for due.
        labels = {
            FILTER_ALL: config.ui("Tất cả", "All"),
            FILTER_DUE: config.ui("Cần ôn", "To review"),
            FILTER_NEW: config.ui("Mới", "New"),
            FILTER_ATTENTION: config.ui("Cần chú ý", "Needs attention"),
        }
        self._filter_labels = labels
        self._filter_keys = {v: k for k, v in labels.items()}
        box.configure(values=list(labels.values()))
        self.filter_var.set(labels[FILTER_ALL])

    def _current_filter_key(self) -> str:
        label = self.filter_var.get()
        return self._filter_keys.get(label, FILTER_ALL)

    def reload(self):
        items, store, progress, attempts, summaries = load_vocabulary_library(
            self.language_code
        )
        self.items = items
        self.store = store
        self.progress = progress
        self.attempts = attempts
        self.summaries = summaries
        self._apply_filters()

    def _apply_filters(self):
        if self.store is None:
            return
        self.visible = filter_vocabulary_items(
            self.items,
            query=self.search_var.get(),
            filter_key=self._current_filter_key(),
            vocab_entries=self.store.all(),
        )
        self.listbox.delete(0, tk.END)
        for item in self.visible:
            state = learning_state_label(item)
            meaning = item.prompt
            if len(meaning) > 48:
                meaning = meaning[:45] + "…"
            word = item.word
            if len(word) > 28:
                word = word[:25] + "…"
            self.listbox.insert(tk.END, f"{word}  —  {meaning}    · {state}")
        total = len(self.items)
        shown = len(self.visible)
        self.count_label.config(
            text=config.ui(
                f"{total} từ · đang hiện {shown}",
                f"{total} words · showing {shown}",
            )
        )
        if total == 0:
            self.empty_label.config(
                text=config.ui(
                    "Chưa có từ nào. Nhấn Thêm từ để bắt đầu.",
                    "No words yet. Tap Add word to begin.",
                )
            )
            self.empty_label.pack(anchor="w", pady=(8, 0))
        elif shown == 0:
            self.empty_label.config(
                text=config.ui(
                    "Không có từ khớp tìm kiếm hoặc bộ lọc này.",
                    "No words match this search or filter.",
                )
            )
            self.empty_label.pack(anchor="w", pady=(8, 0))
        else:
            self.empty_label.pack_forget()

    def _selected_item(self) -> VocabularyListItem | None:
        selection = self.listbox.curselection()
        if not selection:
            return None
        return self.visible[selection[0]]

    def _audio_feedback(self, text: str):
        label = getattr(self, "audio_status", None)
        if label is None:
            return
        try:
            label.config(text=text)
        except tk.TclError:
            pass

    def _hear_selected(self):
        self._hear_selected_at_rate(None)

    def _hear_selected_slow(self):
        from listening_windows_tts import SLOW_RATE

        self._hear_selected_at_rate(SLOW_RATE)

    def _hear_selected_at_rate(self, rate):
        item = self._selected_item()
        if item is None:
            self._audio_feedback(config.ui("Hãy chọn một từ.", "Select a word first."))
            return
        from speech_player import play_async, playback_busy
        import voice_prefs
        from listening_windows_tts import NORMAL_RATE

        language = self.language_code
        identity = (item.store_index, item.word)
        playing = config.ui("Đang phát…", "Playing…")
        speak_rate = NORMAL_RATE if rate is None else rate

        def scope() -> bool:
            current = self._selected_item()
            return (
                current is not None
                and (current.store_index, current.word) == identity
                and self.language_code == language
            )

        def show_error(error: Exception):
            self._audio_feedback(str(error))

        def clear_playing():
            label = getattr(self, "audio_status", None)
            if label is None or playback_busy():
                return
            try:
                if label.cget("text") == playing:
                    label.config(text="")
            except tk.TclError:
                pass

        started = play_async(
            self.window,
            text=item.word,
            language_code=language,
            rate=speak_rate,
            voice_name=voice_prefs.selected_voice_name(language) or None,
            scope=scope,
            on_error=show_error,
            on_settled=clear_playing,
        )
        if not started:
            self._audio_feedback(
                config.ui("Đang phát một đoạn khác.", "Another clip is still playing.")
            )
            return
        self._audio_feedback(playing)

    def _open_selected_detail(self, _event=None):
        item = self._selected_item()
        if item is None:
            return
        self._open_detail(item.store_index)

    def _open_detail(self, store_index: int):
        if self.store is None or self.progress is None:
            return
        entry = self.store.get(store_index)
        if not entry:
            return
        detail = build_vocabulary_detail(
            entry,
            store_index,
            language_code=self.language_code,
            progress_words=self.progress.data.get("words") or {},
            attempts=self.attempts,
            mistake_summaries=self.summaries,
        )
        if self.detail_window is not None and self.detail_window.winfo_exists():
            self.detail_window.destroy()
        self.detail_window = tk.Toplevel(self.window)
        ui_common.own_toplevel(self.detail_window, self.window)
        from vocabulary_enrichment import resolve_production_enrichment_provider

        WordDetailApp(
            self.detail_window,
            detail=detail,
            store=self.store,
            language_code=self.language_code,
            on_changed=self._on_detail_changed,
            enrichment_provider=resolve_production_enrichment_provider(),
        )

    def _on_detail_changed(self):
        self.reload()

    def _add_word_dialog(self):
        self._edit_dialog(mode="add")

    def open_add_dialog(self):
        """Public hook for Home “Add words” when the library is already open."""
        self._add_word_dialog()

    def _edit_dialog(self, mode: str, store_index: int = None, entry: dict = None):
        dialog = tk.Toplevel(self.window)
        dialog.title(
            config.ui("Thêm từ", "Add word")
            if mode == "add"
            else config.ui("Sửa từ", "Edit word")
        )
        dialog.resizable(False, False)
        dialog.transient(self.window)
        try:
            dialog.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        frame = ttk.Frame(dialog, padding=16)
        frame.pack()

        # Preserve existing optional values even when More details stays collapsed.
        vars_map = {
            "word": tk.StringVar(value=entry_word(entry) if entry else ""),
            "meaning": tk.StringVar(value=entry_meaning(entry) if entry else ""),
            "alt": tk.StringVar(value=" | ".join(entry_alternatives(entry) if entry else [])),
            "example": tk.StringVar(value=entry_example(entry) if entry else ""),
        }
        primary = [
            ("word", config.ui("Từ", "Word")),
            ("meaning", config.ui("Nghĩa", "Meaning")),
        ]
        entries = {}
        for row, (key, label) in enumerate(primary):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ent = ttk.Entry(
                frame, textvariable=vars_map[key], width=36, font=ui_common.FONT_BODY
            )
            ent.grid(row=row, column=1, sticky="ew", pady=4, padx=(8, 0))
            entries[key] = ent

        more_toggle = ttk.Button(
            frame,
            text=config.ui("Thêm chi tiết ▸", "More details ▸"),
            style="Small.TButton",
        )
        more_toggle.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        more_frame = ttk.Frame(frame)
        more_visible = {"open": False}
        optional = [
            ("alt", config.ui("Cách viết khác (|)", "Other spellings (|)")),
            ("example", config.ui("Câu ví dụ", "Example sentence")),
        ]
        for row, (key, label) in enumerate(optional):
            ttk.Label(more_frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ent = ttk.Entry(
                more_frame, textvariable=vars_map[key], width=36, font=ui_common.FONT_BODY
            )
            ent.grid(row=row, column=1, sticky="ew", pady=4, padx=(8, 0))
            entries[key] = ent

        def toggle_more():
            if more_visible["open"]:
                more_frame.grid_forget()
                more_toggle.config(
                    text=config.ui("Thêm chi tiết ▸", "More details ▸")
                )
                more_visible["open"] = False
            else:
                more_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
                more_toggle.config(
                    text=config.ui("Ẩn chi tiết ▾", "Hide details ▾")
                )
                more_visible["open"] = True

        more_toggle.configure(command=toggle_more)
        if mode != "add" and (
            vars_map["alt"].get().strip() or vars_map["example"].get().strip()
        ):
            toggle_more()

        status = ttk.Label(frame, text="", style="Muted.TLabel")
        status.grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def save():
            word = vars_map["word"].get().strip()
            meaning = vars_map["meaning"].get().strip()
            alt = [a.strip() for a in vars_map["alt"].get().split("|") if a.strip()]
            example = vars_map["example"].get().strip()
            # Always pass through existing optional fields — collapse must not wipe them.
            extra = {"alternatives": alt, "example": example}
            if not word or not meaning:
                status.config(
                    text=config.ui(
                        "Cần có từ và nghĩa.", "Word and meaning are required."
                    )
                )
                return
            ok, message = commit_vocab_edit(
                self.store,
                mode=mode,
                word=word,
                meaning=meaning,
                extra=extra,
                store_index=store_index,
            )
            if not ok:
                status.config(text=message)
                return
            dialog.destroy()
            self.reload()
            if callable(self.on_saved):
                self.on_saved()

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(
            buttons,
            text=config.ui("Lưu", "Save"),
            style="Primary.TButton",
            command=save,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            buttons, text=config.ui("Hủy", "Cancel"), command=dialog.destroy
        ).pack(side=tk.LEFT)
        entries["word"].focus_set()
        dialog.bind("<Return>", lambda _e: save())


class WordDetailApp:
    """Word Detail panel with learning state, attempts, edit/delete/practice."""

    def __init__(
        self,
        window: tk.Misc,
        *,
        detail: VocabularyDetail,
        store: VocabStore,
        language_code: str,
        on_changed=None,
        enrichment_provider=None,
    ):
        self.window = window
        self.detail = detail
        self.store = store
        self.language_code = language_code
        self.on_changed = on_changed
        self.practice_window = None
        # Enrich is shown only when a real provider is configured (AI ready).
        self.enrichment_provider = enrichment_provider
        self._enriching = False
        self._enrich_button = None

        self.window.title(f"{config.APP_NAME} — {detail.word}")
        ui_common.apply_theme(window)
        ui_foundation.paint_root(window)
        try:
            self.window.geometry("520x560")
            self.window.minsize(420, 400)
            self.window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass

        self._build_body()

    def _speak(self, text: str, *, slow: bool = False):
        spoken = str(text or "").strip()
        if not spoken:
            return
        from speech_player import play_async
        import voice_prefs
        from listening_windows_tts import NORMAL_RATE, SLOW_RATE

        language = self.language_code
        detail_word = self.detail.word

        def scope() -> bool:
            return self.language_code == language and self.detail.word == detail_word

        started = play_async(
            self.window,
            text=spoken,
            language_code=language,
            rate=SLOW_RATE if slow else NORMAL_RATE,
            voice_name=voice_prefs.selected_voice_name(language) or None,
            scope=scope,
            on_error=lambda error: self._audio_note(str(error)),
        )
        if not started:
            self._audio_note(config.ui("Đang phát một đoạn khác.", "Another clip is still playing."))

    def _audio_note(self, text: str):
        label = getattr(self, "_audio_status", None)
        if label is None:
            return
        try:
            label.config(text=text)
        except tk.TclError:
            pass

    def _build_body(self):
        for child in list(self.window.winfo_children()):
            try:
                child.destroy()
            except tk.TclError:
                pass

        detail = self.detail
        root = ttk.Frame(self.window, padding=ui_common.PAD_PAGE)
        root.pack(fill=tk.BOTH, expand=True)

        ttk.Label(root, text=detail.word, style="Page.TLabel").pack(anchor="w")
        audio_row = ttk.Frame(root)
        audio_row.pack(anchor="w", pady=(6, 0))
        ttk.Button(
            audio_row,
            text=config.ui("Nghe", "Hear"),
            command=lambda: self._speak(detail.word),
        ).pack(side=tk.LEFT)
        ttk.Button(
            audio_row,
            text=config.ui("Nghe chậm", "Slow"),
            command=lambda: self._speak(detail.word, slow=True),
        ).pack(side=tk.LEFT, padx=(8, 0))
        example_text = ""
        detail_examples = getattr(detail, "examples", ()) or ()
        if detail_examples:
            example_text = str(getattr(detail_examples[0], "text", "") or "")
        elif detail.example:
            example_text = str(detail.example)
        if example_text.strip():
            ttk.Button(
                audio_row,
                text=config.ui("Nghe câu ví dụ", "Hear the example"),
                command=lambda text=example_text: self._speak(text),
            ).pack(side=tk.LEFT, padx=(8, 0))
        self._audio_status = ttk.Label(root, text="", style="Muted.TLabel", wraplength=460)
        self._audio_status.pack(anchor="w", pady=(4, 0))
        ttk.Label(root, text=detail.prompt, style="H2.TLabel").pack(anchor="w", pady=(4, 8))
        if getattr(detail, "part_of_speech", ""):
            ttk.Label(
                root,
                text=config.ui(
                    f"Loại từ: {detail.part_of_speech}",
                    f"Part of speech: {detail.part_of_speech}",
                ),
                style="Muted.TLabel",
            ).pack(anchor="w")
        if detail.alt:
            ttk.Label(
                root,
                text=config.ui(
                    "Khác: " + " | ".join(detail.alt),
                    "Also: " + " | ".join(detail.alt),
                ),
                style="Muted.TLabel",
            ).pack(anchor="w")
        if getattr(detail, "pronunciation_ipa", ""):
            ttk.Label(
                root,
                text=config.ui(
                    f"Phát âm: /{detail.pronunciation_ipa}/",
                    f"Pronunciation: /{detail.pronunciation_ipa}/",
                ),
                style="Muted.TLabel",
            ).pack(anchor="w", pady=(4, 0))
        form_items = getattr(detail, "forms", ()) or ()
        if form_items:
            form_labels = {
                "plural": config.ui("Số nhiều", "Plural"),
                "past": config.ui("Quá khứ", "Past"),
                "past_participle": config.ui("Quá khứ phân từ", "Past participle"),
                "comparative": config.ui("So sánh hơn", "Comparative"),
                "superlative": config.ui("So sánh nhất", "Superlative"),
            }
            lines = [
                f"{form_labels.get(name, name)}: {value}"
                for name, value in form_items
                if value
            ]
            if lines:
                ttk.Label(
                    root,
                    text=config.ui("Dạng từ", "Forms") + " — " + " · ".join(lines),
                    style="Muted.TLabel",
                    wraplength=460,
                ).pack(anchor="w", pady=(4, 0))
        detail_examples = getattr(detail, "examples", ()) or ()
        if detail_examples:
            for item in detail_examples:
                line = item.text
                if getattr(item, "meaning", ""):
                    line = f"{item.text} — {item.meaning}"
                ttk.Label(
                    root, text=line, style="Muted.TLabel", wraplength=460
                ).pack(anchor="w", pady=(4, 0))
        elif detail.example:
            ttk.Label(
                root, text=detail.example, style="Muted.TLabel", wraplength=460
            ).pack(anchor="w", pady=(4, 0))

        card = ttk.LabelFrame(
            root,
            text=config.ui("Tiến độ học", "Learning progress"),
            style="Card.TLabelframe",
            padding=ui_common.PAD_CARD,
        )
        card.pack(fill=tk.X, pady=(ui_common.GAP_SECTION, 8))
        for line in self._progress_lines(detail):
            ttk.Label(card, text=line, style="Muted.TLabel").pack(anchor="w")

        attempts_card = ttk.LabelFrame(
            root,
            text=config.ui("Lần trả lời gần đây", "Recent attempts"),
            style="Card.TLabelframe",
            padding=ui_common.PAD_CARD,
        )
        attempts_card.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        if not detail.recent_attempts:
            ttk.Label(
                attempts_card,
                text=config.ui("Chưa có lần trả lời nào.", "No attempts yet."),
                style="Muted.TLabel",
            ).pack(anchor="w")
        else:
            scroll = ui_common.ScrollableFrame(attempts_card)
            scroll.pack(fill=tk.BOTH, expand=True)
            for attempt in detail.recent_attempts:
                block = ttk.Frame(scroll.body, padding=(0, 0, 0, 10))
                block.pack(fill=tk.X, anchor="w")
                ttk.Label(
                    block,
                    text=f"{attempt.timestamp} · {attempt_status_label(attempt)}",
                    style="Muted.TLabel",
                ).pack(anchor="w")
                ttk.Label(
                    block,
                    text=config.ui(
                        f"Bạn: {attempt.user_answer or '—'}",
                        f"You: {attempt.user_answer or '—'}",
                    ),
                ).pack(anchor="w")
                ttk.Label(
                    block,
                    text=config.ui(
                        f"Đáp án: {attempt.expected_answer or '—'}",
                        f"Expected: {attempt.expected_answer or '—'}",
                    ),
                    style="Muted.TLabel",
                ).pack(anchor="w")

        actions = ttk.Frame(root)
        actions.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(
            actions,
            text=config.ui("Luyện từ này", "Practice"),
            style="Primary.TButton",
            command=self._practice,
        ).pack(side=tk.LEFT)
        ttk.Button(
            actions,
            text=config.ui("Sửa", "Edit"),
            style="Secondary.TButton",
            command=self._edit,
        ).pack(side=tk.LEFT, padx=6)
        if self.enrichment_provider is not None:
            self._enrich_button = ttk.Button(
                actions,
                text=config.ui("Làm giàu", "Enrich"),
                style="Secondary.TButton",
                command=self._enrich,
            )
            self._enrich_button.pack(side=tk.LEFT, padx=6)
            if self._enriching:
                self._enrich_button.state(["disabled"])
        ttk.Button(
            actions,
            text=config.ui("Xóa", "Delete"),
            style="Secondary.TButton",
            command=self._delete,
        ).pack(side=tk.LEFT)
        ttk.Button(
            actions, text=config.ui("Đóng", "Close"), command=self.window.destroy
        ).pack(side=tk.RIGHT)

    def _progress_lines(self, detail: VocabularyDetail) -> list[str]:
        lines = [
            due_status_label(detail),
            attention_status_label(detail.needs_attention, detail.attention_count),
            config.ui(
                f"Đã gặp: {detail.seen} · Thuộc: {detail.mastered_count} · "
                f"Chưa thuộc: {detail.non_mastered_count} · Chuỗi: {detail.streak}",
                f"Seen: {detail.seen} · Mastered: {detail.mastered_count} · "
                f"Not mastered: {detail.non_mastered_count} · Streak: {detail.streak}",
            ),
            mastery_rate_label(detail.mastery_rate, detail.seen),
        ]
        if detail.interval_days is not None:
            lines.append(
                config.ui(
                    f"Khoảng cách SRS: {detail.interval_days} ngày",
                    f"SRS interval: {detail.interval_days} days",
                )
            )
        return lines

    def _practice(self):
        from quiz_app import VocabQuizApp

        entry = self.store.get(self.detail.store_index)
        if not entry:
            return
        if self.practice_window is not None and self.practice_window.winfo_exists():
            self.practice_window.lift()
            return
        from study_data import open_study_data

        bundle = open_study_data(self.language_code)
        self.practice_window = tk.Toplevel(self.window)
        ui_common.own_toplevel(self.practice_window, self.window)
        VocabQuizApp(
            self.practice_window,
            store=bundle.vocab,
            progress=bundle.progress,
            quiz_entries=[entry],
            target=1,
            language_code=self.language_code,
            required=False,
            locked=False,
            allow_manage=False,
            window_title=config.ui("Luyện một từ", "Practice one word"),
            on_closed=self._on_practice_closed,
        )

    def _on_practice_closed(self):
        self.practice_window = None
        if callable(self.on_changed):
            self.on_changed()
        self._refresh_from_disk()

    def _refresh_from_disk(self):
        from study_data import open_study_data
        from mistake_book import summarize_mistakes

        bundle = open_study_data(self.language_code)
        store = bundle.vocab
        progress = bundle.progress
        attempts = bundle.attempts.load_attempts()
        summaries = summarize_mistakes(attempts, language_code=self.language_code)
        from vocab_identity import entry_id

        target_id = str(getattr(self.detail, "vocab_id", "") or "")
        key = normalize(self.detail.word)
        matched_index = None
        matched_entry = None
        if target_id:
            for index, entry in enumerate(store.all()):
                if entry_id(entry) == target_id:
                    matched_index = index
                    matched_entry = entry
                    break
        if matched_entry is None:
            candidate = store.get(self.detail.store_index)
            if candidate is not None and normalize(entry_word(candidate)) == key:
                matched_index = self.detail.store_index
                matched_entry = candidate
            else:
                for index, entry in enumerate(store.all()):
                    if normalize(entry_word(entry)) == key:
                        matched_index = index
                        matched_entry = entry
                        break
        if matched_entry is None:
            self.window.destroy()
            return
        self.store = store
        self.detail = build_vocabulary_detail(
            matched_entry,
            matched_index,
            language_code=self.language_code,
            progress_words=progress.data.get("words") or {},
            attempts=attempts,
            mistake_summaries=summaries,
        )
        self._build_body()

    def _enrich(self, draft=None):
        """Request AI draft (async) then open Phase 15B review dialog."""
        entry = self.store.get(self.detail.store_index)
        if not entry:
            return
        from vocab_identity import entry_id
        from vocabulary_enrichment import EnrichmentRequest, VocabularyEnrichmentService
        from vocabulary_model import entry_part_of_speech

        if draft is not None:
            self._open_enrichment_review(entry, draft)
            return

        if self.enrichment_provider is None or self._enriching:
            return

        request = EnrichmentRequest(
            vocab_id=str(entry_id(entry) or self.detail.vocab_id or ""),
            word=str(entry.get("word") or ""),
            meaning=entry_meaning(entry),
            study_language=self.language_code,
            native_language=config.native_code(),
            part_of_speech=entry_part_of_speech(entry),
        )
        service = VocabularyEnrichmentService(self.enrichment_provider)
        self._enriching = True
        if self._enrich_button is not None:
            self._enrich_button.state(["disabled"])

        def work():
            return service.request_draft(request)

        def on_success(result_draft):
            self._enriching = False
            if self._enrich_button is not None:
                try:
                    self._enrich_button.state(["!disabled"])
                except tk.TclError:
                    pass
            if not result_draft.has_suggestions():
                messagebox.showinfo(
                    config.ui("Làm giàu từ", "Enrichment"),
                    config.ui(
                        "Không có gợi ý cho từ này.",
                        "No suggestions for this word.",
                    ),
                )
                return
            current = self.store.get(self.detail.store_index) or entry
            self._open_enrichment_review(current, result_draft)

        def on_error(error):
            self._enriching = False
            if self._enrich_button is not None:
                try:
                    self._enrich_button.state(["!disabled"])
                except tk.TclError:
                    pass
            message = str(error) if str(error) else config.ui(
                "Không làm giàu được từ này.",
                "Couldn't enrich this word.",
            )
            messagebox.showerror(
                config.ui("Làm giàu từ", "Enrichment"),
                message,
            )

        ui_common.run_async(self.window, work, on_success, on_error)

    def _open_enrichment_review(self, entry: dict, draft):
        from enrichment_review_app import open_enrichment_review
        from vocabulary_enrichment import apply_enrichment

        def on_apply(selection):
            current = self.store.get(self.detail.store_index)
            if not current:
                return
            updates = apply_enrichment(current, draft, selection)
            if updates:
                ok = self.store.update(
                    self.detail.store_index,
                    str(current.get("word") or ""),
                    entry_meaning(current),
                    **updates,
                )
                if not ok:
                    return
            if callable(self.on_changed):
                self.on_changed()
            self._refresh_from_disk()

        open_enrichment_review(
            self.window, entry=entry, draft=draft, on_apply=on_apply
        )

    def _edit(self):
        entry = self.store.get(self.detail.store_index)
        if not entry:
            return
        dialog = tk.Toplevel(self.window)
        dialog.title(config.ui("Sửa từ", "Edit word"))
        dialog.resizable(False, False)
        dialog.transient(self.window)
        frame = ttk.Frame(dialog, padding=16)
        frame.pack()
        vars_map = {
            "word": tk.StringVar(value=self.detail.word),
            "meaning": tk.StringVar(value=self.detail.prompt),
            "alt": tk.StringVar(value=" | ".join(self.detail.alt)),
            "example": tk.StringVar(value=self.detail.example),
        }
        for row, (key, label) in enumerate(
            [
                ("word", config.ui("Từ:", "Word:")),
                ("meaning", config.ui("Nghĩa:", "Meaning:")),
                ("alt", config.ui("Cách viết khác (|):", "Other spellings (|):")),
                ("example", config.ui("Câu ví dụ:", "Example:")),
            ]
        ):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Entry(frame, textvariable=vars_map[key], width=36).grid(
                row=row, column=1, sticky="ew", padx=(8, 0), pady=4
            )
        status = ttk.Label(frame, text="", style="Muted.TLabel")
        status.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))

        def save():
            word = vars_map["word"].get().strip()
            meaning = vars_map["meaning"].get().strip()
            alt = [a.strip() for a in vars_map["alt"].get().split("|") if a.strip()]
            example = vars_map["example"].get().strip()
            if not word or not meaning:
                status.config(
                    text=config.ui(
                        "Cần có từ và nghĩa.", "Word and meaning are required."
                    )
                )
                return
            ok, message = commit_vocab_edit(
                self.store,
                mode="edit",
                word=word,
                meaning=meaning,
                extra={"alternatives": alt, "example": example},
                store_index=self.detail.store_index,
            )
            if not ok:
                status.config(text=message)
                return
            dialog.destroy()
            if callable(self.on_changed):
                self.on_changed()
            self._refresh_from_disk()

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(
            buttons,
            text=config.ui("Lưu", "Save"),
            style="Primary.TButton",
            command=save,
        ).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(
            buttons, text=config.ui("Hủy", "Cancel"), command=dialog.destroy
        ).pack(side=tk.LEFT)

    def _delete(self):
        entry = self.store.get(self.detail.store_index)
        if not entry:
            return
        if not messagebox.askyesno(
            config.ui("Xóa từ", "Delete word"),
            config.ui(
                f"Xóa “{self.detail.word} — {self.detail.prompt}”?\n"
                "Lịch sử học / attempts vẫn giữ lại.",
                f"Delete “{self.detail.word} — {self.detail.prompt}”?\n"
                "Learning history / attempts are kept.",
            ),
            parent=self.window,
        ):
            return
        self.store.delete(self.detail.store_index)
        if callable(self.on_changed):
            self.on_changed()
        self.window.destroy()
