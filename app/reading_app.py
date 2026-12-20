"""Màn hình luyện đọc.

Bài đọc được AI viết mới dựa trên chính những từ bạn vừa kiểm tra hôm nay,
nên phần đọc luôn bám sát phần từ vựng.
"""

import re
import tkinter as tk
from tkinter import ttk

import account_client
import ai_teacher
import config
import dictionary
import lemmatizer
import reading_source
import ui_common
import ui_foundation
from progress import Progress
from reading_schema import count_questions
from text_utils import entry_word, normalize, sentence_around, strip_tags, without_article
from vocab_store import VocabStore


class ReadingApp:
    def __init__(
        self,
        window: tk.Misc,
        store: VocabStore = None,
        progress: Progress = None,
        on_completed=None,
        on_request_switch=None,
        on_emergency=None,
        on_failed=None,
        on_skip=None,
        required=True,
        locked=True,
    ):
        self.window = window
        self.window.title(f"{config.APP_NAME} — {config.ui('Đọc', 'Reading')}")

        from study_data import open_study_data

        bundle = open_study_data()
        self.store = store or bundle.vocab
        self.progress = progress or bundle.progress

        self.on_completed = on_completed
        self.on_request_switch = on_request_switch
        self.on_emergency = on_emergency
        self.on_failed = on_failed
        self.on_skip = on_skip
        self.required = required

        self.completed = False
        self.load_failed = False
        self.test = None
        self.group_states = []
        self.translation_visible = False
        self._loading = False
        self._bank = None
        self._bank_suspended = False

        ctk = ui_foundation.init_ctk()
        ui_common.apply_theme(window)
        ui_foundation.paint_root(window)
        try:
            window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        self.guard = ui_common.ScreenGuard(
            window,
            enabled=config.LOCK_SCREEN if locked else False,
            on_close_attempt=self._on_close_attempt,
            on_unlocked_close=self._leave_unlocked,
        )

        self.container = ctk.CTkFrame(
            window, fg_color=ui_foundation.COLOR_BG, corner_radius=0
        )
        self.container.pack(fill=tk.BOTH, expand=True, padx=18, pady=16)

        self.loading_view = self._build_loading_view()
        self.test_view = None
        self._show(self.loading_view)

        self._load_test(force_new=False)

    # ============================================================
    # Khung chờ
    # ============================================================

    def _build_loading_view(self):
        ctk = ui_foundation.init_ctk()
        view = ctk.CTkFrame(
            self.container, fg_color=ui_foundation.COLOR_BG, corner_radius=0
        )

        holder_outer = ui_foundation.ctk_card(view, corner_radius=16)
        holder_outer.place(relx=0.5, rely=0.44, anchor="center")
        holder = ctk.CTkFrame(holder_outer, fg_color="transparent", corner_radius=0)
        holder.pack(padx=32, pady=28)

        ui_foundation.ctk_label(
            holder,
            config.ui(
                f"Luyện đọc {config.current_language()['name_vi']}",
                f"{config.language_name(config.active_code())} reading",
            ),
            size=22,
            weight="bold",
            anchor="center",
            justify="center",
        ).pack()
        self.loading_label = ui_foundation.ctk_label(
            holder, "", size=15, weight="bold", anchor="center", justify="center"
        )
        self.loading_label.pack(pady=(12, 10))

        self.loading_bar = ctk.CTkProgressBar(
            holder,
            mode="indeterminate",
            width=360,
            progress_color=ui_foundation.COLOR_PRIMARY,
            fg_color=ui_foundation.COLOR_SOFT_GREEN,
        )
        self.loading_bar.pack(pady=6)

        self.loading_detail = ui_foundation.ctk_label(
            holder,
            "",
            size=12,
            muted=True,
            anchor="center",
            justify="center",
            wraplength=540,
        )
        self.loading_detail.pack(pady=(8, 12))

        self.loading_buttons = ctk.CTkFrame(
            holder, fg_color="transparent", corner_radius=0
        )
        self.loading_buttons.pack(pady=(4, 0))

        return view

    def _show(self, view):
        for other in (self.loading_view, self.test_view):
            if other is not None and other is not view:
                other.pack_forget()
        view.pack(fill=tk.BOTH, expand=True)

    # ============================================================
    # Nạp bài đọc
    # ============================================================

    def _load_test(self, force_new: bool):
        if self._loading:
            return
        self._loading = True

        for child in self.loading_buttons.winfo_children():
            child.destroy()
        self._show(self.loading_view)

        word_count = len(reading_source.select_words(self.store, self.progress))
        self.loading_label.configure(
            text=config.ui(
                f"Đang soạn bài đọc từ {word_count} từ bạn vừa học…",
                f"Preparing a reading from {word_count} words you just studied…",
            )
        )
        self.loading_detail.configure(
            text=config.ui(
                "AI viết bài mất khoảng 20–40 giây, bạn chờ một chút nhé.",
                "The AI needs about 20–40 seconds to write the passage.",
            )
        )
        self.loading_bar.start()

        ui_common.run_async(
            self.window,
            lambda: reading_source.build_test(self.store, self.progress, force_new=force_new),
            self._on_test_ready,
            self._on_test_error,
        )

    def _on_test_ready(self, test: dict):
        self._loading = False
        self.loading_bar.stop()
        self.test = test
        self.group_states = []

        if self.test_view is not None:
            self.test_view.destroy()
        self.test_view = self._build_test_view()
        self._show(self.test_view)

    def _on_test_error(self, error: Exception):
        self._loading = False
        self.loading_bar.stop()
        if isinstance(error, account_client.SessionExpired) and self._ask_login():
            self._load_test(True)
            return
        self.load_failed = True
        if callable(self.on_failed):
            self.on_failed()
        self.loading_label.configure(
            text=config.ui("Chưa tạo được bài đọc", "Couldn't create a reading")
        )
        self.loading_detail.configure(text=str(error))

        ui_foundation.ctk_primary_button(
            self.loading_buttons,
            config.ui("Thử lại", "Try again"),
            lambda: self._load_test(True),
            height=34,
            font_size=12,
        ).pack(side=tk.LEFT, padx=5)
        if callable(self.on_skip):
            ui_foundation.ctk_secondary_button(
                self.loading_buttons,
                config.ui("Kết thúc sớm", "Finish early"),
                self._finish_early,
                height=34,
                font_size=12,
                corner_radius=10,
            ).pack(side=tk.LEFT, padx=5)
        ui_foundation.ctk_quiet_button(
            self.loading_buttons,
            config.ui("Sổ từ", "Word list"),
            self._open_word_bank,
            height=34,
        ).pack(side=tk.LEFT, padx=5)
        if self.on_request_switch is not None:
            ui_foundation.ctk_quiet_button(
                self.loading_buttons,
                config.ui("Sang phần từ vựng", "Go to vocabulary"),
                self.on_request_switch,
                height=34,
            ).pack(side=tk.LEFT, padx=5)
        ui_foundation.ctk_danger_button(
            self.loading_buttons,
            config.ui("Thoát khẩn cấp", "Emergency exit"),
            self._emergency_exit,
            height=34,
        ).pack(side=tk.LEFT, padx=5)

    # ============================================================
    # Khung làm bài
    # ============================================================

    def _build_test_view(self):
        ctk = ui_foundation.init_ctk()
        view = ctk.CTkFrame(
            self.container, fg_color=ui_foundation.COLOR_BG, corner_radius=0
        )

        header = ctk.CTkFrame(view, fg_color="transparent", corner_radius=0)
        header.pack(fill=tk.X)
        ui_foundation.ctk_label(
            header, self.test["title"], size=22, weight="bold"
        ).pack(side=tk.LEFT)

        badge = self.test.get("level") or config.READING_LEVEL
        source = config.ui(
            "AI soạn theo từ vừa học" if self.test.get("source") == "ai" else "bài có sẵn",
            "written from words you just studied" if self.test.get("source") == "ai" else "saved passage",
        )
        ui_foundation.ctk_badge(
            header,
            config.ui(f"Trình độ {badge} • {source}", f"Level {badge} • {source}"),
            fg_color=ui_foundation.COLOR_SOFT_GREEN,
            text_color=ui_foundation.COLOR_TEXT,
        ).pack(side=tk.RIGHT)

        if self.test.get("warning"):
            ui_foundation.ctk_label(
                view,
                self.test["warning"],
                size=12,
                color=ui_common.COLOR_WARN,
                wraplength=1100,
            ).pack(fill=tk.X, pady=(6, 0))

        body = ctk.CTkFrame(view, fg_color="transparent", corner_radius=0)
        body.pack(fill=tk.BOTH, expand=True, pady=12)

        self._build_passage_panel(body)
        self._build_questions_panel(body)
        self._build_footer(view)
        return view

    # ---------- Bên trái: bài đọc ----------

    def _build_passage_panel(self, parent):
        ctk = ui_foundation.init_ctk()
        left = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 14))

        row = ctk.CTkFrame(left, fg_color="transparent", corner_radius=0)
        row.pack(fill=tk.X, pady=(0, 6))
        ui_foundation.ctk_label(
            row, config.ui("Bài đọc", "Reading"), size=15, weight="bold"
        ).pack(side=tk.LEFT)
        ui_foundation.ctk_label(
            row,
            config.ui(
                "Bấm một từ trong bài hoặc câu hỏi để tô sáng, dịch hoặc lưu.",
                "Click a word in the passage or questions to highlight, translate, or save.",
            ),
            size=11,
            muted=True,
        ).pack(side=tk.LEFT, padx=12)
        self.translation_button = ui_foundation.ctk_quiet_button(
            row,
            config.ui("Hiện bản dịch cả bài", "Show full translation"),
            self._toggle_translation,
            height=30,
            font_size=11,
        )
        self.translation_button.pack(side=tk.RIGHT)

        passage_outer = ui_foundation.ctk_card(left, corner_radius=14)
        passage_outer.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        passage_frame = ctk.CTkFrame(
            passage_outer, fg_color=ui_foundation.COLOR_CARD, corner_radius=0
        )
        passage_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)
        self.passage_text = ui_common.make_text(
            passage_frame, font=("Georgia", 13), padx=10, pady=8, spacing2=4, spacing3=8
        )
        self.passage_text.configure(
            bg=ui_foundation.COLOR_CARD, fg=ui_foundation.COLOR_TEXT
        )
        ui_common.set_text(self.passage_text, self.test["passage"])
        self.passage_text.config(state="normal")
        self.passage_text.bind("<Key>", self._block_passage_edit)
        self.passage_text.tag_configure("picked", background="#fff3bf")
        self.passage_text.bind("<Button-1>", self._on_word_click)
        self._highlight_target_words()
        self._word_popup = None

        self.translation_frame = ui_foundation.ctk_card(left, corner_radius=14)
        trans_inner = ctk.CTkFrame(
            self.translation_frame, fg_color=ui_foundation.COLOR_CARD, corner_radius=0
        )
        trans_inner.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)
        self.translation_text = ui_common.make_text(
            trans_inner, font=ui_common.FONT_BODY, height=8, padx=8, pady=6
        )
        self.translation_text.configure(
            bg=ui_foundation.COLOR_CARD, fg=ui_foundation.COLOR_TEXT
        )
        ui_common.set_text(self.translation_text, self._translation_content())

    def _translation_content(self) -> str:
        parts = []
        if self.test.get("translation_vi"):
            parts.append(self.test["translation_vi"])
        glossary = self.test.get("glossary") or []
        if glossary:
            lines = "\n".join(
                f"• {g.get('word') or g.get('nl')} — "
                f"{g.get('vi') or g.get('meaning') or ''}"
                for g in glossary
                if g.get("word") or g.get("nl")
            )
            parts.append(config.ui(f"Từ khóa trong bài:\n{lines}", f"Key words:\n{lines}"))
        return "\n\n".join(parts) or config.ui(
            "Bài đọc này không kèm bản dịch.",
            "This passage has no full translation.",
        )

    def _toggle_translation(self):
        self.translation_visible = not self.translation_visible
        if self.translation_visible:
            self.translation_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 4))
            self.translation_button.configure(text=config.ui("Ẩn bản dịch cả bài", "Hide full translation"))
        else:
            self.translation_frame.pack_forget()
            self.translation_button.configure(text=config.ui("Hiện bản dịch cả bài", "Show full translation"))

    def _block_passage_edit(self, event):
        if event.state & 0x4 and event.keysym.lower() in ("c", "a", "insert"):
            return None
        return "break"

    def _on_word_click(self, event):
        widget = event.widget
        index = widget.index(f"@{event.x},{event.y}")
        start = widget.index(f"{index} wordstart")
        end = widget.index(f"{index} wordend")
        raw = widget.get(start, end)
        word = raw.strip(".,;:!?\"'“”«»()[]{}…")
        if not re.search(r"[^\W\d_]", word, re.UNICODE):
            return
        self._open_word_popup(widget, word, start, end, index, event.x_root, event.y_root)

    def _sentence_at(self, widget, index) -> str:
        """Câu chứa chỗ bấm, cắt theo dấu chấm hoặc xuống dòng."""
        passage = widget.get("1.0", "end-1c")
        counted = widget.count("1.0", index, "chars")
        offset = int(counted[0]) if counted else 0
        return sentence_around(passage, offset)

    def _prepare_lookup_text(self, parent, content, font, foreground=None):
        """Ô chữ không sửa được. Bấm một từ thì hiện cùng bảng tô / dịch / lưu như bài đọc."""
        background = ui_foundation.COLOR_CARD
        widget = tk.Text(
            parent,
            wrap="word",
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            font=font,
            height=1,
            width=12,
            padx=2,
            pady=1,
            cursor="hand2",
            background=background,
            foreground=foreground or ui_foundation.COLOR_TEXT,
            insertwidth=0,
            takefocus=0,
        )
        widget.insert("1.0", content or "")
        widget.tag_configure("picked", background="#fff3bf")
        widget.bind("<Key>", self._block_passage_edit)
        widget.bind("<Button-1>", self._on_word_click)
        widget.bind("<MouseWheel>", self._scroll_questions)
        widget.bind("<Configure>", lambda _event, box=widget: self._fit_lookup_height(box))
        return widget

    def _set_lookup_text(self, widget, content):
        widget.config(state="normal")
        widget.delete("1.0", "end")
        if content:
            widget.insert("1.0", content)
        self._fit_lookup_height(widget)

    def _fit_lookup_height(self, widget):
        if widget.winfo_width() <= 20:
            return
        last = widget.dlineinfo("end-1c")
        first = widget.dlineinfo("1.0")
        if not last or not first or first[3] <= 0:
            return
        lines = max(1, int(round((last[1] - first[1]) / first[3])) + 1)
        if int(widget.cget("height")) != lines:
            widget.config(height=lines)

    def _scroll_questions(self, event):
        canvas = getattr(self, "_question_canvas", None)
        if canvas is not None:
            canvas.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _open_word_popup(self, widget, word, start, end, index, x_root, y_root):
        """In-window word-action overlay — never toggles Reading fullscreen/state."""
        if self._word_popup is not None:
            try:
                if self._word_popup.winfo_exists():
                    self._word_popup.destroy()
            except tk.TclError:
                pass

        # In-window Frame: keep ScreenGuard enforcement fully active (no pause).
        ctk = ui_foundation.init_ctk()
        pop = tk.Frame(
            self.window,
            bg=ui_foundation.COLOR_CARD,
            highlightbackground=ui_foundation.COLOR_BORDER,
            highlightthickness=1,
            bd=0,
        )
        self._word_popup = pop

        closed = {"done": False}

        def close(_event=None):
            if closed["done"]:
                return
            closed["done"] = True
            try:
                pop.grab_release()
            except tk.TclError:
                pass
            try:
                if pop.winfo_exists():
                    pop.destroy()
            except tk.TclError:
                pass

        pop.bind("<Destroy>", lambda event: close() if event.widget is pop else None)
        pop.bind("<Escape>", close)

        body = ctk.CTkFrame(pop, fg_color=ui_foundation.COLOR_CARD, corner_radius=0)
        body.pack(padx=14, pady=12)

        source = config.active_code()
        native = config.native_code()
        sentence = self._sentence_at(widget, index)
        try:
            existing_words = [entry_word(item) for item in self.store.all()]
        except Exception:
            existing_words = []
        suggestion = lemmatizer.resolve_lemma(
            word,
            source,
            sentence=sentence,
            native_code=native,
            existing_words=existing_words,
            ai_resolver=getattr(self, "lemma_ai_resolver", None),
        )

        ui_foundation.ctk_label(body, word, size=15, weight="bold").pack(anchor="w")
        lemma_hint_label = ui_foundation.ctk_label(
            body,
            config.ui(
                f"Dạng chuẩn gợi ý: {suggestion.lemma} (trong bài: {word})",
                f"Suggested base form: {suggestion.lemma} (in text: {word})",
            )
            if suggestion.changed
            else "",
            size=11,
            color=ui_foundation.COLOR_PRIMARY,
            wraplength=260,
            justify="left",
        )
        if suggestion.changed:
            lemma_hint_label.pack(anchor="w", pady=(2, 4))

        word_var = tk.StringVar(value=suggestion.lemma or word)
        word_row = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        word_row.pack(anchor="w", fill=tk.X, pady=(2, 4))
        user_edited = {"word": False, "meaning": False}
        active_base = {"lemma": suggestion.lemma or word}

        word_entry = ui_foundation.ctk_entry(
            word_row,
            textvariable=word_var,
            placeholder_text=config.ui("Từ cần lưu…", "Word to save…"),
            width=186 if suggestion.changed else 250,
            height=30,
        )
        word_entry.pack(side=tk.LEFT)
        getattr(word_entry, "_entry", word_entry).bind(
            "<Key>", lambda _e: user_edited.__setitem__("word", True), add="+"
        )

        use_surface_state = {"showing_surface": False}
        toggle_form_btn = None

        def toggle_word_form():
            user_edited["word"] = True
            if use_surface_state["showing_surface"]:
                word_var.set(active_base["lemma"] or word)
                use_surface_state["showing_surface"] = False
                if toggle_form_btn is not None:
                    toggle_form_btn.configure(text=config.ui("Dạng bài", "Text form"))
            else:
                word_var.set(word)
                use_surface_state["showing_surface"] = True
                if toggle_form_btn is not None:
                    toggle_form_btn.configure(text=config.ui("Dạng gốc", "Base form"))

        def _ensure_toggle_button():
            nonlocal toggle_form_btn
            if toggle_form_btn is not None:
                return
            word_entry.configure(width=186)
            toggle_form_btn = ui_foundation.ctk_quiet_button(
                word_row,
                config.ui("Dạng bài", "Text form"),
                toggle_word_form,
                height=30,
                font_size=10,
                width=62,
            )
            toggle_form_btn.pack(side=tk.LEFT, padx=(4, 0))
            pop._toggle_word_form = toggle_word_form

        if suggestion.changed:
            _ensure_toggle_button()

        meaning_var = tk.StringVar(value=suggestion.meaning_hint or "")
        meaning_entry = ui_foundation.ctk_entry(
            body,
            textvariable=meaning_var,
            placeholder_text=config.ui("Nghĩa…", "Meaning…"),
            width=250,
            height=30,
        )
        meaning_entry.pack(anchor="w", pady=(0, 4))
        getattr(meaning_entry, "_entry", meaning_entry).bind(
            "<Key>", lambda _e: user_edited.__setitem__("meaning", True), add="+"
        )

        result_label = ui_foundation.ctk_label(
            body, "", size=12, muted=True, wraplength=260, justify="left"
        )
        result_label.pack(anchor="w", pady=(2, 6))

        def toggle_highlight():
            if "picked" in widget.tag_names(start):
                widget.tag_remove("picked", start, end)
            else:
                widget.tag_add("picked", start, end)

        def _current_target_word() -> str:
            return word_var.get().strip() or active_base["lemma"] or word

        def _show_lemma_hint(text: str) -> None:
            lemma_hint_label.configure(text=text)
            if text and not lemma_hint_label.winfo_manager():
                lemma_hint_label.pack(anchor="w", pady=(2, 4), before=word_row)

        def _maybe_adopt_headword(matched_headword: str) -> None:
            if not matched_headword or user_edited["word"]:
                return
            current = word_var.get().strip()
            # Only auto-fill when user has not edited away from raw surface form.
            if (
                not suggestion.changed
                and normalize(current) == normalize(word)
                and normalize(matched_headword) != normalize(word)
            ):
                active_base["lemma"] = matched_headword
                word_var.set(matched_headword)
                _ensure_toggle_button()
                _show_lemma_hint(
                    config.ui(
                        f"Dạng chuẩn gợi ý: {matched_headword} (trong bài: {word})",
                        f"Suggested base form: {matched_headword} (in text: {word})",
                    )
                )

        def _apply_ai_context_lemma(ai_payload) -> None:
            if closed["done"] or not isinstance(ai_payload, dict):
                return
            validated = lemmatizer._sanitize_ai_suggestion(
                ai_payload, surface=word, language_code=source
            )
            if validated is None:
                return
            if not user_edited["word"]:
                existing = lemmatizer.find_existing_vocab_entry(
                    self.store, validated.lemma, source
                )
                chosen = (
                    strip_tags(entry_word(existing))
                    if existing is not None and entry_word(existing)
                    else validated.lemma
                )
                active_base["lemma"] = chosen
                word_var.set(chosen)
                if normalize(chosen) != normalize(word):
                    _ensure_toggle_button()
                note_part = f" · {validated.note}" if validated.note else ""
                _show_lemma_hint(
                    config.ui(
                        f"Dạng chuẩn (AI): {chosen}{note_part}",
                        f"Base form (AI): {chosen}{note_part}",
                    )
                )
            if (
                not user_edited["meaning"]
                and not meaning_var.get().strip()
                and validated.meaning_hint
            ):
                meaning_var.set(validated.meaning_hint)

        # Optional background contextual AI refinement when signed in / AI configured.
        # Fails silently back to offline Tier 1 suggestion if endpoint unavailable or offline.
        if (
            getattr(self, "lemma_ai_resolver", None) is None
            and source != native
            and ai_teacher.is_configured()
        ):
            ui_common.run_async(
                pop,
                lambda w=word, s=sentence: ai_teacher.lemmatize_word(w, s),
                _apply_ai_context_lemma,
                lambda _err: None,
            )

        def _lookup_target(query_word: str):
            return dictionary.lookup_with_headword(query_word, source, native)

        def translate_word():
            query_word = _current_target_word()
            result_label.configure(text=config.ui("Đang dịch từ…", "Translating word…"))

            def show(outcome):
                if closed["done"]:
                    return
                if isinstance(outcome, tuple) and len(outcome) == 2:
                    matched_headword, glosses = outcome
                else:
                    matched_headword, glosses = "", outcome
                _maybe_adopt_headword(matched_headword)
                self._show_word_glosses(result_label, meaning_var, glosses, source, native)

            def failed(error):
                if not closed["done"]:
                    result_label.configure(text=str(error))

            ui_common.run_async(
                pop, lambda q=query_word: _lookup_target(q), show, failed
            )

        def translate_sentence():
            if not sentence:
                result_label.configure(
                    text=config.ui("Không thấy câu quanh từ này.", "No sentence around this word.")
                )
                return
            result_label.configure(text=config.ui("Đang dịch câu…", "Translating sentence…"))

            def show(text):
                if closed["done"]:
                    return
                if text:
                    result_label.configure(text=f"{sentence}\n\n{text}")
                else:
                    result_label.configure(text=config.ui(
                        f"Không dịch được câu:\n{sentence}",
                        f"Couldn't translate:\n{sentence}",
                    ))

            def failed(error):
                if not closed["done"]:
                    result_label.configure(text=str(error))

            ui_common.run_async(
                pop,
                lambda: dictionary.translate_sentence(sentence, source, native),
                show,
                failed,
            )

        def remember(target_word: str, meaning: str) -> bool:
            existing = lemmatizer.find_existing_vocab_entry(self.store, target_word, source)
            if existing is not None:
                existing_label = strip_tags(entry_word(existing)) or target_word
                result_label.configure(text=config.ui(
                    f"Từ này đã có trong danh sách ({existing_label}).",
                    f"This word is already in your list ({existing_label}).",
                ))
                return True
            try:
                added = (
                    self.store.add(target_word, meaning, example=sentence)
                    if sentence
                    else self.store.add(target_word, meaning)
                )
            except TypeError:
                added = self.store.add(target_word, meaning)
            if not added:
                result_label.configure(text=config.ui(
                    "Chưa lưu được từ này.",
                    "Couldn't save this word.",
                ))
                return False
            result_label.configure(text=config.ui(
                f"Đã lưu “{target_word}” vào sổ từ.",
                f"Saved “{target_word}” to your word list.",
            ))
            return True

        def add_word():
            target_word = _current_target_word()
            if lemmatizer.find_existing_vocab_entry(self.store, target_word, source) is not None:
                remember(target_word, "")
                return
            meaning = meaning_var.get().strip()
            if meaning:
                remember(target_word, meaning)
                return
            result_label.configure(
                text=config.ui("Đang tìm nghĩa để lưu…", "Looking up a meaning to save…")
            )

            def show(outcome):
                if closed["done"]:
                    return
                if isinstance(outcome, tuple) and len(outcome) == 2:
                    matched_headword, glosses = outcome
                else:
                    matched_headword, glosses = "", outcome
                _maybe_adopt_headword(matched_headword)
                self._show_word_glosses(result_label, meaning_var, glosses, source, native)
                found = meaning_var.get().strip()
                if found:
                    remember(_current_target_word(), found)
                else:
                    result_label.configure(text=config.ui(
                        "Không thấy nghĩa. Hãy gõ nghĩa vào ô rồi bấm Lưu.",
                        "No meaning found. Type one in the box, then press Save.",
                    ))

            def failed(error):
                if not closed["done"]:
                    result_label.configure(text=str(error))

            ui_common.run_async(
                pop, lambda q=target_word: _lookup_target(q), show, failed
            )

        pop._word_var = word_var
        pop._meaning_var = meaning_var
        pop._suggestion = suggestion
        pop._save_action = add_word
        pop._translate_action = translate_word
        pop._result_label = result_label
        pop._toggle_word_form = toggle_word_form if toggle_form_btn is not None else None
        pop._user_edited = user_edited

        buttons = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
        buttons.pack(anchor="w", pady=(10, 0))
        row1 = ctk.CTkFrame(buttons, fg_color="transparent", corner_radius=0)
        row1.pack(anchor="w")
        row2 = ctk.CTkFrame(buttons, fg_color="transparent", corner_radius=0)
        row2.pack(anchor="w", pady=(6, 0))
        ui_foundation.ctk_quiet_button(
            row1, config.ui("Tô sáng", "Highlight"), toggle_highlight, height=30, font_size=11
        ).pack(side=tk.LEFT, padx=(0, 6))
        ui_foundation.ctk_secondary_button(
            row1, config.ui("Dịch từ", "Translate word"), translate_word, height=30, font_size=11, corner_radius=8
        ).pack(side=tk.LEFT, padx=(0, 6))
        ui_foundation.ctk_secondary_button(
            row1, config.ui("Dịch câu", "Translate sentence"), translate_sentence, height=30, font_size=11, corner_radius=8
        ).pack(side=tk.LEFT)
        ui_foundation.ctk_primary_button(
            row2, config.ui("Lưu từ", "Save word"), add_word, height=30, font_size=11, corner_radius=8
        ).pack(side=tk.LEFT, padx=(0, 6))
        ui_foundation.ctk_quiet_button(
            row2, config.ui("Đóng", "Close"), close, height=30, font_size=11
        ).pack(side=tk.LEFT)

        self._place_word_overlay(pop, x_root, y_root)
        try:
            pop.lift()
            pop.focus_set()
            pop.grab_set()
        except tk.TclError:
            pass
        self.window.wait_window(pop)

    def _place_word_overlay(self, pop, x_root, y_root):
        """Place the in-window word overlay near the click, clamped to the Reading window."""

        def clamp(_event=None):
            try:
                if not pop.winfo_exists():
                    return
            except tk.TclError:
                return
            pop.update_idletasks()
            width = max(pop.winfo_reqwidth(), 1)
            height = max(pop.winfo_reqheight(), 1)
            try:
                parent_w = max(self.window.winfo_width(), 1)
                parent_h = max(self.window.winfo_height(), 1)
                origin_x = self.window.winfo_rootx()
                origin_y = self.window.winfo_rooty()
            except tk.TclError:
                return
            x = int(x_root) - int(origin_x)
            y = int(y_root) - int(origin_y)
            x = min(max(8, x), max(8, parent_w - width - 8))
            y = min(max(8, y), max(8, parent_h - height - 8))
            pop.place(x=x, y=y)

        clamp()
        pop.after(30, clamp)

    def _show_word_glosses(self, label, meaning_var, glosses, source, native):
        native_name = "English" if native == "en" else "tiếng Việt"
        if source == native:
            label.configure(text=config.ui(
                "Đây là ngôn ngữ gốc, không cần dịch.",
                "This is already your language.",
            ))
            return
        if not glosses:
            label.configure(text=config.ui(
                f"Không thấy trong từ điển {native_name}.",
                f"Not in the {native_name} dictionary.",
            ))
            return
        label.configure(text="\n".join(f"• {item}" for item in glosses))
        if not meaning_var.get():
            meaning_var.set(glosses[0])

    def _highlight_target_words(self):
        """Tô đậm các từ mục tiêu để dễ thấy chúng được dùng thế nào."""
        words = self.test.get("target_words") or []
        if not words:
            return

        self.passage_text.tag_configure(
            "target", font=("Georgia", 13, "bold"), foreground=ui_common.COLOR_ACCENT
        )
        for raw in words:
            needle = without_article(strip_tags(raw).lower())
            if len(needle) < 3:
                continue
            start = "1.0"
            while True:
                position = self.passage_text.search(
                    needle, start, stopindex="end", nocase=True
                )
                if not position:
                    break
                end = f"{position}+{len(needle)}c"
                self.passage_text.tag_add("target", position, end)
                start = end

    # ---------- Bên phải: câu hỏi ----------

    def _build_questions_panel(self, parent):
        ctk = ui_foundation.init_ctk()
        right = ctk.CTkFrame(
            parent, width=520, fg_color="transparent", corner_radius=0
        )
        right.pack(side=tk.RIGHT, fill=tk.BOTH)
        right.pack_propagate(False)

        ui_foundation.ctk_label(
            right, config.ui("Câu hỏi", "Questions"), size=15, weight="bold"
        ).pack(anchor="w")
        ui_foundation.ctk_label(
            right,
            config.ui(
                "Bấm một từ ở đây cũng tô sáng, dịch hoặc lưu được.",
                "Click a word here to highlight, translate, or save it too.",
            ),
            size=11,
            muted=True,
            wraplength=480,
        ).pack(anchor="w", pady=(0, 6))

        scroller = ui_foundation.ctk_scrollable(right)
        self._question_canvas = getattr(scroller, "_parent_canvas", None)
        scroller.pack(fill=tk.BOTH, expand=True)

        for group in self.test["groups"]:
            if group["kind"] == "matching":
                self._build_matching_group(scroller, group)
            else:
                self._build_choice_group(scroller, group)

    def _build_matching_group(self, parent, group: dict):
        ctk = ui_foundation.init_ctk()
        outer = ui_foundation.ctk_card(parent, corner_radius=14)
        outer.pack(fill=tk.X, pady=(0, 10), padx=(0, 6))
        frame = ctk.CTkFrame(outer, fg_color="transparent", corner_radius=0)
        frame.pack(fill=tk.X, padx=14, pady=12)
        ui_foundation.ctk_label(frame, group["title"], size=13, weight="bold").pack(
            anchor="w", pady=(0, 6)
        )

        if group["instructions"]:
            instructions = self._prepare_lookup_text(
                frame, group["instructions"], ui_common.FONT_SMALL, ui_foundation.COLOR_MUTED
            )
            instructions.pack(fill=tk.X, pady=(0, 6))

        options_frame = ctk.CTkFrame(frame, fg_color="transparent", corner_radius=0)
        options_frame.pack(fill=tk.X, pady=(0, 8))
        for option in group["options"]:
            option_row = ctk.CTkFrame(options_frame, fg_color="transparent", corner_radius=0)
            option_row.pack(fill=tk.X, pady=1)
            code_lbl = ui_foundation.ctk_label(
                option_row, f"{option['code']}.", size=12, weight="bold"
            )
            code_lbl.configure(width=28)
            code_lbl.pack(side=tk.LEFT, anchor="n")
            option_text = self._prepare_lookup_text(
                option_row, option["text"], ui_common.FONT_SMALL, ui_foundation.COLOR_MUTED
            )
            option_text.pack(side=tk.LEFT, fill=tk.X, expand=True)

        codes = [o["code"] for o in group["options"]]
        variables, marks = [], []

        for index, prompt in enumerate(group["prompts"]):
            row = ctk.CTkFrame(frame, fg_color="transparent", corner_radius=0)
            row.pack(fill=tk.X, pady=3)

            num_lbl = ui_foundation.ctk_label(row, str(prompt["number"]), size=12, weight="bold")
            num_lbl.configure(width=24)
            num_lbl.pack(side=tk.LEFT)

            var = tk.StringVar()
            combo = ttk.Combobox(
                row, values=codes, textvariable=var, state="readonly", width=6
            )
            combo.pack(side=tk.LEFT, padx=6)
            self.guard.track_combobox(combo)
            variables.append(var)

            mark = ui_foundation.ctk_label(row, "", size=13, weight="bold", anchor="center")
            mark.configure(width=24)
            mark.pack(side=tk.RIGHT)
            marks.append(mark)

            prompt_text = self._prepare_lookup_text(row, prompt["text"], ui_common.FONT_BODY)
            prompt_text.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.group_states.append(
            {
                "vars": variables,
                "answers": group["answers"],
                "marks": marks,
                "explanations": group.get("explanations") or [],
                "explain_labels": [],
            }
        )

    def _build_choice_group(self, parent, group: dict):
        ctk = ui_foundation.init_ctk()
        outer = ui_foundation.ctk_card(parent, corner_radius=14)
        outer.pack(fill=tk.X, pady=(0, 10), padx=(0, 6))
        frame = ctk.CTkFrame(outer, fg_color="transparent", corner_radius=0)
        frame.pack(fill=tk.X, padx=14, pady=12)
        ui_foundation.ctk_label(frame, group["title"], size=13, weight="bold").pack(
            anchor="w", pady=(0, 6)
        )

        if group["instructions"]:
            instructions = self._prepare_lookup_text(
                frame, group["instructions"], ui_common.FONT_SMALL, ui_foundation.COLOR_MUTED
            )
            instructions.pack(fill=tk.X, pady=(0, 6))

        variables, answers, marks, explanations, explain_labels = [], [], [], [], []

        for question in group["questions"]:
            block = ctk.CTkFrame(frame, fg_color="transparent", corner_radius=0)
            block.pack(fill=tk.X, pady=(6, 4))

            title_row = ctk.CTkFrame(block, fg_color="transparent", corner_radius=0)
            title_row.pack(fill=tk.X)
            q_num = ui_foundation.ctk_label(
                title_row, f"{question['number']}.", size=12, weight="bold"
            )
            q_num.configure(width=28)
            q_num.pack(side=tk.LEFT, anchor="n")
            mark = ui_foundation.ctk_label(title_row, "", size=13, weight="bold", anchor="center")
            mark.configure(width=24)
            mark.pack(side=tk.RIGHT)
            marks.append(mark)
            prompt_text = self._prepare_lookup_text(title_row, question["prompt"], ui_common.FONT_BODY)
            prompt_text.pack(side=tk.LEFT, fill=tk.X, expand=True)

            var = tk.StringVar()
            for option in question["options"]:
                option_row = ctk.CTkFrame(block, fg_color="transparent", corner_radius=0)
                option_row.pack(fill=tk.X, padx=12, pady=1)
                ctk.CTkRadioButton(
                    option_row,
                    text=option["key"],
                    variable=var,
                    value=option["key"],
                    font=ui_foundation.ctk_font(size=12, weight="bold"),
                    text_color=ui_foundation.COLOR_TEXT,
                    fg_color=ui_foundation.COLOR_PRIMARY,
                    hover_color=ui_foundation.COLOR_PRIMARY_ACTIVE,
                    border_color=ui_foundation.COLOR_BORDER,
                    width=48,
                ).pack(side=tk.LEFT, anchor="n")
                option_text = self._prepare_lookup_text(option_row, option["text"], ui_common.FONT_BODY)
                option_text.pack(side=tk.LEFT, fill=tk.X, expand=True)

            explain = self._prepare_lookup_text(
                block, "", ui_common.FONT_SMALL, ui_foundation.COLOR_MUTED
            )
            explain_labels.append(explain)

            variables.append(var)
            answers.append(question["answer"])
            explanations.append(question.get("explanation", ""))

        self.group_states.append(
            {
                "vars": variables,
                "answers": answers,
                "marks": marks,
                "explanations": explanations,
                "explain_labels": explain_labels,
            }
        )

    # ---------- Thanh nút ----------

    def _build_footer(self, parent):
        ctk = ui_foundation.init_ctk()
        footer = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        footer.pack(fill=tk.X)

        ui_foundation.ctk_primary_button(
            footer,
            config.ui("Chấm bài", "Check answers"),
            self._check_answers,
            height=36,
            width=120,
        ).pack(side=tk.LEFT)
        ui_foundation.ctk_secondary_button(
            footer,
            config.ui("Tạo bài đọc mới", "New passage"),
            lambda: self._load_test(True),
            height=36,
            font_size=12,
            corner_radius=10,
        ).pack(side=tk.LEFT, padx=(8, 0))
        ui_foundation.ctk_quiet_button(
            footer,
            config.ui("Sổ từ", "Word list"),
            self._open_word_bank,
            height=36,
        ).pack(side=tk.LEFT, padx=(8, 0))

        if self.on_request_switch is not None:
            ui_foundation.ctk_quiet_button(
                footer,
                config.ui("Sang phần từ vựng", "Go to vocabulary"),
                self.on_request_switch,
                height=36,
            ).pack(side=tk.LEFT, padx=(8, 0))

        ui_foundation.ctk_danger_button(
            footer,
            config.ui("Thoát khẩn cấp", "Emergency exit"),
            self._emergency_exit,
            height=36,
        ).pack(side=tk.RIGHT)

        need = f"{config.READING_PASS_RATIO * 100:.0f}%"
        self.feedback_label = ui_foundation.ctk_label(
            parent,
            config.ui(
                f"Cần đúng ít nhất {need} số câu để qua phần này.",
                f"You need at least {need} correct to pass.",
            ),
            size=12,
            muted=True,
            wraplength=1100,
            justify="left",
        )
        self.feedback_label.pack(fill=tk.X, pady=(8, 0))

    # ============================================================
    # Chấm bài
    # ============================================================

    def _check_answers(self):
        total = correct = unanswered = 0

        for state in self.group_states:
            for index, var in enumerate(state["vars"]):
                total += 1
                expected = str(state["answers"][index]).strip().upper()
                given = (var.get() or "").strip().upper()
                mark = state["marks"][index]

                if not given:
                    unanswered += 1
                    mark.configure(text="•", text_color=ui_common.COLOR_WARN)
                elif given == expected:
                    correct += 1
                    mark.configure(text="✔", text_color=ui_foundation.COLOR_PRIMARY)
                else:
                    mark.configure(text="✘", text_color=ui_foundation.COLOR_ERROR_TEXT)

                self._show_explanation(state, index, revealed=bool(given) and given != expected)

        if total == 0:
            return

        ratio = correct / total
        passed = ratio >= config.READING_PASS_RATIO and unanswered == 0

        if passed:
            self.completed = True
            self.progress.mark_reading_done(correct, total)
            self.feedback_label.configure(
                text=config.ui(
                    f"Đúng {correct}/{total} câu. Qua phần đọc!",
                    f"{correct}/{total} correct. Reading complete!",
                ),
                text_color=ui_foundation.COLOR_PRIMARY,
            )
            self.guard.show_info(
                config.ui("Xong phần đọc", "Reading complete"),
                config.ui(
                    f"Bạn làm đúng {correct}/{total} câu ({ratio * 100:.0f}%).\n"
                    "Phần luyện đọc lần này đã hoàn thành.",
                    f"You got {correct}/{total} ({ratio * 100:.0f}%).\n"
                    "This reading session is complete.",
                ),
            )
            if callable(self.on_completed):
                self.on_completed()
            self.window.destroy()
            return

        missing = (
            config.ui(f", bỏ trống {unanswered} câu", f", {unanswered} left blank")
            if unanswered else ""
        )
        need = f"{config.READING_PASS_RATIO * 100:.0f}%"
        self.feedback_label.configure(
            text=config.ui(
                f"Đúng {correct}/{total} câu ({ratio * 100:.0f}%){missing}. "
                f"Cần {need} để qua. "
                "Các câu sai đã được đánh dấu ✘ kèm giải thích, hãy đọc lại và sửa.",
                f"{correct}/{total} correct ({ratio * 100:.0f}%){missing}. "
                f"You need {need}. "
                "Wrong answers are marked ✘. Read the explanation and try again.",
            ),
            text_color=ui_foundation.COLOR_ERROR_TEXT,
        )

    def _show_explanation(self, state: dict, index: int, revealed: bool):
        labels = state.get("explain_labels") or []
        if index >= len(labels):
            return
        explanations = state.get("explanations") or []
        text = explanations[index] if index < len(explanations) else ""
        if revealed and text:
            self._set_lookup_text(labels[index], config.ui(f"Gợi ý: {text}", f"Hint: {text}"))
            labels[index].pack(fill=tk.X, padx=18, pady=(2, 0))

    # ============================================================
    # Thoát
    # ============================================================

    def _ask_login(self) -> bool:
        self.guard.pause_enforcement()
        try:
            import setup_wizard
            return setup_wizard.ask(self.window)
        finally:
            self.guard.resume_enforcement(refocus=False)

    def _open_word_bank(self):
        """Mở sổ từ mà không đóng bài đọc / không đổi fullscreen Reading."""
        if self._bank is not None:
            try:
                if self._bank.winfo_exists():
                    self._bank.lift()
                    return
            except tk.TclError:
                pass
        self.guard.pause_enforcement()
        self._bank_suspended = True
        bank = None
        try:
            bank = ui_common.open_owned_popup(
                self.window,
                title=config.ui("Sổ từ", "Word list"),
                topmost=True,
            )
            self._bank = bank

            def release(event):
                if event.widget is not bank or not self._bank_suspended:
                    return
                self._bank_suspended = False
                self.guard.resume_enforcement(refocus=False)

            bank.bind("<Destroy>", release)
            from quiz_app import VocabQuizApp

            VocabQuizApp(
                bank,
                store=self.store,
                progress=self.progress,
                manage_only=True,
                locked=False,
                required=False,
            )
            try:
                if bank.winfo_exists():
                    bank.lift()
            except tk.TclError:
                pass
        except Exception:
            # Construction failed — never leave ScreenGuard paused or an orphan popup.
            self._bank = None
            if self._bank_suspended:
                self._bank_suspended = False
                try:
                    self.guard.resume_enforcement(refocus=False)
                except Exception:
                    pass
            if bank is not None:
                try:
                    if bank.winfo_exists():
                        bank.destroy()
                except tk.TclError:
                    pass
            raise

    def _finish_early(self):
        self.required = False
        self.load_failed = True
        if callable(self.on_skip):
            self.on_skip()
        elif callable(self.on_failed):
            self.on_failed()
        else:
            self.window.destroy()

    def _leave_unlocked(self):
        try:
            self.window.destroy()
        except tk.TclError:
            pass

    def _on_close_attempt(self):
        if self.guard.allows_unlocked_leave():
            self._leave_unlocked()
            return
        if self.completed:
            self.window.destroy()
            return
        # Optional Reading: unresolved close → skip (align with Listening).
        if not self.required or self.load_failed:
            if callable(self.on_skip):
                self.on_skip()
                return
            if callable(self.on_failed):
                self.on_failed()
                return
            self.window.destroy()
            return
        total = count_questions(self.test) if self.test else 0
        self.guard.show_info(
            config.ui("Chưa xong", "Not finished"),
            config.ui(
                f"Hãy hoàn thành bài đọc ({total} câu) trước khi đóng cửa sổ.\n\n"
                "Nếu app bị lỗi, hãy dùng nút “Thoát khẩn cấp”.",
                f"Finish the reading ({total} questions) before closing.\n\n"
                "If the app is stuck, use Emergency exit.",
            ),
        )

    def _emergency_exit(self):
        if not self.guard.confirm_emergency_exit():
            return
        if callable(self.on_emergency):
            self.on_emergency()
        else:
            self.window.destroy()
