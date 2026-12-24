"""Màn hình luyện đọc.

Bài đọc được AI viết mới dựa trên chính những từ bạn vừa kiểm tra hôm nay,
nên phần đọc luôn bám sát phần từ vựng.
"""

from collections import OrderedDict
from dataclasses import dataclass
import inspect
import json
import re
import threading
import tkinter as tk
from tkinter import ttk

import account_client
import ai_notice
import ai_teacher
import brand
import config
import dictionary
import lemmatizer
import reading_source
import street_scene
import ui_common
import ui_foundation
from ai.base import LemmatizeAuthContext
from progress import Progress
from reading_schema import count_questions
from text_utils import entry_word, normalize, sentence_around, strip_tags, without_article
from vocab_store import VocabStore

# reading_schema fills these in when a passage leaves them out. The server shares
# that file, so the learner's own language is applied here, where they are shown.
_ENGLISH_DEFAULTS = {
    "Chọn tiêu đề cho từng đoạn": "Choose a heading for each paragraph",
    "Nối nhân vật với nhận định": "Match each person with a statement",
    "Nối các vế với nhau": "Match the pairs",
    "Nối từ với nghĩa": "Match the words with their meanings",
    "Trắc nghiệm": "Multiple choice",
    "Câu hỏi": "Questions",
    "TRUE - đúng với bài đọc": "TRUE - the passage says so",
    "FALSE - trái với bài đọc": "FALSE - the passage says the opposite",
    "NOT GIVEN - bài đọc không nhắc tới": "NOT GIVEN - the passage does not say",
}


def _in_own_language(text: str) -> str:
    return config.ui(text, _ENGLISH_DEFAULTS.get(text, text))


_AI_LEMMA_CACHE_MAX = 128


@dataclass(frozen=True)
class _PopupRequestSnapshot:
    """Immutable popup state snapshot bound to each asynchronous lookup/AI callback."""

    rev: int
    word_rev: int
    requested_word: str
    requested_norm: str
    source: str
    native: str
    scope: tuple
    auth_context: LemmatizeAuthContext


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
        account_generation_reader=None,
    ):
        self.window = window
        self.window.title(f"{brand.NAME} — {config.ui('Đọc', 'Reading')}")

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
        self.account_generation_reader = account_generation_reader

        self.completed = False
        self.load_failed = False
        self.test = None
        self.group_states = []
        self.translation_visible = False
        self._loading = False
        self._bank = None
        self._bank_suspended = False
        self._word_popup = None
        self._emergency_btn = None
        self._ai_lemma_lock = threading.Lock()
        self._ai_lemma_cache = OrderedDict()
        self._ai_lemma_inflight = set()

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
        self._street = street_scene.pack_street(window, content=520, low=1, high=400, fox=True)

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
            fg_color=ui_foundation.COLOR_SOFT,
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
            holder, fg_color="transparent", corner_radius=0, height=1
        )
        self.loading_buttons.pack(pady=(4, 0))

        return view

    def _show(self, view):
        for other in (self.loading_view, self.test_view):
            if other is not None and other is not view:
                other.pack_forget()
        view.pack(fill=tk.BOTH, expand=True)
        if self._street is not None:
            # Once there is a passage, the text gets most of the height.
            if view is self.loading_view:
                self._street.fit(520, 1, 400)
            else:
                self._street.fit(694, 1, 260)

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
            config.ui("Danh sách từ", "Word list"),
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
        self._add_exit_button(self.loading_buttons, height=34, side=tk.LEFT, padx=5)

    def _add_exit_button(self, parent, *, height: int, **pack):
        """Emergency exit belongs to the screen lock. Without it the learner just leaves."""
        self._emergency_btn = None
        if self.guard.locks_the_user():
            button = self._emergency_btn = ui_foundation.ctk_danger_button(
                parent,
                config.ui("Thoát khẩn cấp", "Emergency exit"),
                self._emergency_exit,
                height=height,
            )
        else:
            button = ui_foundation.ctk_quiet_button(
                parent,
                config.ui("Để lúc khác", "Leave for now"),
                self._leave_unlocked,
                height=height,
            )
        button.pack(**pack)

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
            "viết từ những từ bạn vừa học" if self.test.get("source") == "ai" else "bài có sẵn trong app",
            "written from words you just studied" if self.test.get("source") == "ai" else "saved passage",
        )
        ui_foundation.ctk_badge(
            header,
            config.ui(f"Trình độ {badge} • {source}", f"Level {badge} • {source}"),
            fg_color=ui_foundation.COLOR_SOFT,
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

        # Fixed shares, so a long hint on one side cannot squeeze the other.
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=3, uniform="reading")
        body.grid_columnconfigure(1, weight=2, uniform="reading")
        self._build_passage_panel(body)
        self._build_questions_panel(body)
        if self.test.get("source") == "ai":
            ai_notice.add_row(
                view, ai_notice.READING, self._ai_text, side=tk.BOTTOM, before=body
            )
        # Packed ahead of the body so a short screen shortens the passage and
        # never hides Check answers or Emergency exit.
        foot = ctk.CTkFrame(view, fg_color="transparent", corner_radius=0)
        foot.pack(side=tk.BOTTOM, fill=tk.X, before=body)
        self._build_footer(foot)
        return view

    def _ai_text(self) -> str:
        """The whole exercise as the AI wrote it, for a report."""
        shown = {
            key: self.test[key]
            for key in ("title", "passage", "translation_vi", "glossary", "groups")
            if self.test.get(key)
        }
        return json.dumps(shown, ensure_ascii=False, indent=1)

    # ---------- Bên trái: bài đọc ----------

    def _build_passage_panel(self, parent):
        ctk = ui_foundation.init_ctk()
        left = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        row = ctk.CTkFrame(left, fg_color="transparent", corner_radius=0)
        row.pack(fill=tk.X, pady=(0, 6))
        ui_foundation.ctk_label(
            row, config.ui("Bài đọc", "Reading"), size=15, weight="bold"
        ).pack(side=tk.LEFT)
        self.translation_button = ui_foundation.ctk_quiet_button(
            row,
            config.ui("Hiện bản dịch cả bài", "Show full translation"),
            self._toggle_translation,
            height=30,
            font_size=11,
        )
        self.translation_button.pack(side=tk.RIGHT)
        # Last, so a narrow window shortens the hint and not the button.
        ui_foundation.ctk_label(
            row,
            config.ui(
                "Bấm một từ trong bài hoặc câu hỏi để tô sáng, dịch hoặc lưu.",
                "Click a word in the passage or questions to highlight, translate, or save.",
            ),
            size=11,
            muted=True,
        ).pack(side=tk.LEFT, padx=12)

        passage_outer = ui_foundation.ctk_card(left, corner_radius=14)
        passage_outer.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        passage_frame = ctk.CTkFrame(
            passage_outer, fg_color=ui_foundation.COLOR_CARD, corner_radius=0
        )
        passage_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)
        self.passage_text = ui_common.make_text(
            passage_frame, font=(brand.FONT_BODY_FAMILY, 13), padx=10, pady=8, spacing2=4, spacing3=8
        )
        self.passage_text.configure(
            bg=ui_foundation.COLOR_CARD,
            fg=ui_foundation.COLOR_TEXT,
            height=10,  # the least it needs; it grows with the window
        )
        ui_common.set_text(self.passage_text, self.test["passage"])
        self.passage_text.config(state="normal")
        self.passage_text.bind("<Key>", self._block_passage_edit)
        self.passage_text.tag_configure("picked", background=ui_foundation.COLOR_WARM_HOVER)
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
        widget.tag_configure("picked", background=ui_foundation.COLOR_WARM_HOVER)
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
        # Counts wrapped lines, also those the box is still too short to show.
        counted = widget.count("1.0", "end-1c", "update", "displaylines")
        wraps = counted[0] if isinstance(counted, tuple) else counted
        lines = int(wraps or 0) + 1
        if int(widget.cget("height")) != lines:
            widget.config(height=lines)

    def _scroll_questions(self, event):
        # Over a question the page moves as far as anywhere else on it.
        scroller = getattr(self, "_question_scroller", None)
        if scroller is not None:
            scroller._mouse_wheel_all(event)
        return "break"

    def _current_account_generation(self) -> int:
        reader = getattr(self, "account_generation_reader", None)
        if callable(reader):
            try:
                return int(reader() or 0)
            except Exception:
                return -1
        return 0

    def _capture_auth_context(self) -> LemmatizeAuthContext:
        """Capture initiating auth mode, account identity, bound token, and monotonic epochs."""
        use_proxy = bool(config.uses_account_server())
        return LemmatizeAuthContext(
            use_account_proxy=use_proxy,
            user_id=int(config.account_user_id() or 0),
            token=str(config.account_token() or ""),
            auth_epoch=int(config.account_auth_epoch()),
            account_generation=self._current_account_generation(),
        )

    def _capture_popup_scope(self, auth_ctx: LemmatizeAuthContext = None) -> tuple:
        """Capture non-sensitive popup scope tuple (uses hashed token fingerprint, never raw token)."""
        ctx = auth_ctx if auth_ctx is not None else self._capture_auth_context()
        return (
            config.active_code(),
            config.native_code(),
            ctx.use_account_proxy,
            ctx.user_id,
            ctx.token_fingerprint(),
            ctx.auth_epoch,
            ctx.account_generation,
        )

    def _auth_context_still_current(self, expected: LemmatizeAuthContext) -> bool:
        """Verify initiating auth mode, account id, bound token, and epochs remain unchanged."""
        live = self._capture_auth_context()
        if live.auth_epoch != expected.auth_epoch:
            return False
        if live.account_generation != expected.account_generation:
            return False
        if live.use_account_proxy != expected.use_account_proxy:
            return False
        if live.user_id != expected.user_id or live.token != expected.token:
            return False
        if expected.use_account_proxy:
            return bool(expected.token) and bool(live.token)
        return True

    def _get_ai_lemma_lock(self) -> threading.Lock:
        lock = getattr(self, "_ai_lemma_lock", None)
        if lock is None:
            lock = threading.Lock()
            self._ai_lemma_lock = lock
        return lock

    def _get_ai_lemma_cache(self) -> OrderedDict:
        cache = getattr(self, "_ai_lemma_cache", None)
        if cache is None:
            cache = OrderedDict()
            self._ai_lemma_cache = cache
        return cache

    def _get_ai_lemma_inflight(self) -> set:
        inflight = getattr(self, "_ai_lemma_inflight", None)
        if inflight is None:
            inflight = set()
            self._ai_lemma_inflight = inflight
        return inflight

    @staticmethod
    def _headword_matches_target(matched_headword: str, target_word: str, lang_code: str) -> bool:
        """True when a dictionary headword matches the target word without lexical drift."""
        if not matched_headword:
            return True
        mh = normalize(matched_headword)
        tw = normalize(target_word)
        if not mh or not tw:
            return False
        if mh == tw:
            return True
        art, bare = lemmatizer.split_leading_article(target_word, lang_code)
        return bool(art and bare == mh)

    @staticmethod
    def _invoke_ai_lemmatize(
        word: str,
        sentence: str,
        *,
        language_code: str,
        native_code: str,
        auth_context: LemmatizeAuthContext,
        account_generation_reader=None,
    ):
        fn = ai_teacher.lemmatize_word
        try:
            sig = inspect.signature(fn)
            params = sig.parameters
            accepts_kw = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
        except (TypeError, ValueError):
            params = {}
            accepts_kw = True
        kwargs = {
            "language_code": language_code,
            "native_code": native_code,
        }
        if accepts_kw or "auth_context" in params:
            kwargs["auth_context"] = auth_context
        if accepts_kw or "account_generation_reader" in params:
            kwargs["account_generation_reader"] = account_generation_reader
        return fn(word, sentence, **kwargs)

    def _open_word_popup(self, widget, word, start, end, index, x_root, y_root):
        """In-window word-action overlay — never toggles Reading fullscreen/state."""
        if getattr(self, "_word_popup", None) is not None:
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

        initial_auth = self._capture_auth_context()
        initial_scope = self._capture_popup_scope(initial_auth)
        source, native = initial_scope[0], initial_scope[1]

        state = {
            "closed": False,
            "rev": 0,
            "word_rev": 0,
            "word_edited": False,
            "meaning_edited": False,
            "internal_word_write": False,
            "internal_meaning_write": False,
            "ai_pending": False,
            "showing_surface": False,
            "active_base": word,
            "meaning_origin": "none",  # none | auto | manual
            "meaning_for_word": "",
            "meaning_for_word_rev": None,
            "manual_draft_needs_confirm": False,
            "manual_draft_confirm_word": "",
            "manual_draft_confirm_rev": None,
            "scope_tainted": False,
        }
        user_edited = {"word": False, "meaning": False}
        word_var = None
        meaning_var = None
        word_trace_id = None
        meaning_trace_id = None

        def close(_event=None):
            if state["closed"]:
                return
            state["closed"] = True
            state["rev"] += 1
            if word_var is not None and word_trace_id is not None:
                try:
                    word_var.trace_remove("write", word_trace_id)
                except tk.TclError:
                    pass
            if meaning_var is not None and meaning_trace_id is not None:
                try:
                    meaning_var.trace_remove("write", meaning_trace_id)
                except tk.TclError:
                    pass
            try:
                pop.grab_release()
            except tk.TclError:
                pass
            if getattr(self, "_word_popup", None) is pop:
                self._word_popup = None
            try:
                if pop.winfo_exists():
                    pop.destroy()
            except tk.TclError:
                pass

        try:
            pop.bind("<Destroy>", lambda event: close() if event.widget is pop else None)
            pop.bind("<Escape>", close)

            def _point_in_widget(target_widget, rx: int, ry: int) -> bool:
                if target_widget is None:
                    return False
                try:
                    if not target_widget.winfo_exists() or not target_widget.winfo_ismapped():
                        return False
                    wx = target_widget.winfo_rootx()
                    wy = target_widget.winfo_rooty()
                    ww = target_widget.winfo_width()
                    wh = target_widget.winfo_height()
                    return wx <= rx <= wx + ww and wy <= ry <= wy + wh
                except tk.TclError:
                    return False

            def _on_overlay_button_press(event):
                if state["closed"]:
                    return
                rx = int(getattr(event, "x_root", 0))
                ry = int(getattr(event, "y_root", 0))
                if _point_in_widget(pop, rx, ry):
                    return
                hit_emergency = _point_in_widget(
                    getattr(self, "_emergency_btn", None), rx, ry
                )
                close()
                if hit_emergency and callable(getattr(self, "_emergency_exit", None)):
                    try:
                        self.window.after_idle(self._emergency_exit)
                    except tk.TclError:
                        pass

            pop.bind("<Button-1>", _on_overlay_button_press)

            body = ctk.CTkFrame(pop, fg_color=ui_foundation.COLOR_CARD, corner_radius=0)
            body.pack(padx=14, pady=12)

            sentence = self._sentence_at(widget, index)
            suggestion = lemmatizer.resolve_lemma(
                word,
                source,
                sentence=sentence,
                native_code=native,
                ai_resolver=getattr(self, "lemma_ai_resolver", None),
            )
            initial_word = suggestion.lemma or word
            state["active_base"] = initial_word
            if suggestion.meaning_hint:
                state["meaning_origin"] = "auto"
                state["meaning_for_word"] = normalize(initial_word)
                state["meaning_for_word_rev"] = 0

            ui_foundation.ctk_label(body, word, size=15, weight="bold").pack(anchor="w")
            lemma_hint_label = ui_foundation.ctk_label(
                body,
                config.ui(
                    f"Dạng gốc: {suggestion.lemma} (trong bài: {word})",
                    f"Base form: {suggestion.lemma} (in the text: {word})",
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

            word_var = tk.StringVar(value=initial_word)
            meaning_var = tk.StringVar(value=suggestion.meaning_hint or "")

            result_label = None
            pending_ai = {"data": None}
            apply_ai_btn = None

            def _clear_pending_ai_suggestion() -> None:
                pending_ai["data"] = None
                if apply_ai_btn is not None:
                    try:
                        if apply_ai_btn.winfo_exists() and apply_ai_btn.winfo_manager():
                            apply_ai_btn.pack_forget()
                    except tk.TclError:
                        pass

            def _set_meaning_auto(value: str, *, for_word: str) -> None:
                text = str(value or "")
                state["internal_meaning_write"] = True
                try:
                    meaning_var.set(text)
                finally:
                    state["internal_meaning_write"] = False
                if text.strip():
                    state["meaning_origin"] = "auto"
                    state["meaning_for_word"] = normalize(for_word)
                    state["meaning_for_word_rev"] = state["word_rev"]
                    state["meaning_edited"] = False
                    user_edited["meaning"] = False
                else:
                    state["meaning_origin"] = "none"
                    state["meaning_for_word"] = ""
                    state["meaning_for_word_rev"] = None
                state["manual_draft_needs_confirm"] = False
                state["manual_draft_confirm_word"] = ""
                state["manual_draft_confirm_rev"] = None

            def _handle_meaning_after_word_change(new_word_raw: str) -> None:
                """Enforce B1 provenance whenever the target word changes."""
                new_norm = normalize(new_word_raw)
                origin = state["meaning_origin"]
                if origin == "auto":
                    if new_norm != state["meaning_for_word"]:
                        _set_meaning_auto("", for_word="")
                        if result_label is not None and not state["closed"]:
                            try:
                                result_label.configure(text="")
                            except tk.TclError:
                                pass
                elif origin == "manual" and meaning_var.get().strip():
                    if new_norm != state["meaning_for_word"]:
                        # Preserve manual meaning as a draft; require explicit confirmation.
                        state["manual_draft_needs_confirm"] = True
                        state["manual_draft_confirm_word"] = ""
                        state["manual_draft_confirm_rev"] = None
                    else:
                        state["manual_draft_needs_confirm"] = False
                        state["manual_draft_confirm_word"] = ""
                        state["manual_draft_confirm_rev"] = None

            def _on_word_var_write(*_args):
                if state["internal_word_write"] or state["closed"]:
                    return
                state["word_edited"] = True
                user_edited["word"] = True
                state["word_rev"] += 1
                state["rev"] += 1
                _clear_pending_ai_suggestion()
                _handle_meaning_after_word_change(word_var.get())

            def _on_meaning_var_write(*_args):
                if state["internal_meaning_write"] or state["closed"]:
                    return
                state["meaning_edited"] = True
                user_edited["meaning"] = True
                state["rev"] += 1
                _clear_pending_ai_suggestion()
                cur_m = meaning_var.get().strip()
                if cur_m:
                    state["meaning_origin"] = "manual"
                    state["meaning_for_word"] = normalize(word_var.get().strip())
                    state["meaning_for_word_rev"] = state["word_rev"]
                else:
                    state["meaning_origin"] = "none"
                    state["meaning_for_word"] = ""
                    state["meaning_for_word_rev"] = None
                state["manual_draft_needs_confirm"] = False
                state["manual_draft_confirm_word"] = ""
                state["manual_draft_confirm_rev"] = None

            word_trace_id = word_var.trace_add("write", _on_word_var_write)
            meaning_trace_id = meaning_var.trace_add("write", _on_meaning_var_write)

            def _set_word_var(value: str, *, bump_rev: bool = True, reconcile_meaning: bool = True) -> None:
                state["internal_word_write"] = True
                try:
                    word_var.set(value)
                finally:
                    state["internal_word_write"] = False
                if bump_rev:
                    state["word_rev"] += 1
                    state["rev"] += 1
                if reconcile_meaning:
                    _handle_meaning_after_word_change(value)

            def _scope_is_current() -> bool:
                if state["scope_tainted"]:
                    return False
                current_ok = (
                    self._auth_context_still_current(initial_auth)
                    and self._capture_popup_scope() == initial_scope
                )
                if not current_ok:
                    state["scope_tainted"] = True
                return current_ok

            def _current_target_word() -> str:
                # Never silently restore a previous lemma when the input box is empty.
                return word_var.get().strip()

            def _snapshot_for(target_word: str) -> _PopupRequestSnapshot:
                return _PopupRequestSnapshot(
                    rev=state["rev"],
                    word_rev=state["word_rev"],
                    requested_word=target_word,
                    requested_norm=normalize(target_word),
                    source=source,
                    native=native,
                    scope=initial_scope,
                    auth_context=initial_auth,
                )

            def _is_snapshot_valid(snap: _PopupRequestSnapshot) -> bool:
                if state["closed"]:
                    return False
                if not _scope_is_current() or snap.scope != initial_scope:
                    return False
                if state["rev"] != snap.rev or state["word_rev"] != snap.word_rev:
                    return False
                if normalize(_current_target_word()) != snap.requested_norm:
                    return False
                return True

            word_row = ctk.CTkFrame(body, fg_color="transparent", corner_radius=0)
            word_row.pack(anchor="w", fill=tk.X, pady=(2, 4))

            word_entry = ui_foundation.ctk_entry(
                word_row,
                textvariable=word_var,
                placeholder_text=config.ui("Từ cần lưu…", "Word to save…"),
                width=186 if suggestion.changed else 250,
                height=30,
            )
            word_entry.pack(side=tk.LEFT)
            for target_w in (word_entry, getattr(word_entry, "_entry", None)):
                if target_w is not None:
                    target_w.bind("<Escape>", close, add="+")

            toggle_form_btn = None

            def toggle_word_form():
                if state["closed"]:
                    return
                _clear_pending_ai_suggestion()
                state["word_edited"] = True
                user_edited["word"] = True
                if state["showing_surface"]:
                    _set_word_var(state["active_base"] or word, bump_rev=True, reconcile_meaning=True)
                    state["showing_surface"] = False
                    if toggle_form_btn is not None:
                        toggle_form_btn.configure(text=config.ui(
                            "Theo bài đọc",
                            "As in the text",
                        ))
                else:
                    _set_word_var(word, bump_rev=True, reconcile_meaning=True)
                    state["showing_surface"] = True
                    if toggle_form_btn is not None:
                        toggle_form_btn.configure(text=config.ui("Dạng gốc", "Base form"))

            def _ensure_toggle_button():
                nonlocal toggle_form_btn
                if toggle_form_btn is not None:
                    return
                word_entry.configure(width=186)
                toggle_form_btn = ui_foundation.ctk_quiet_button(
                    word_row,
                    config.ui("Theo bài đọc", "As in the text"),
                    toggle_word_form,
                    height=30,
                    font_size=10,
                    width=62,
                )
                toggle_form_btn.pack(side=tk.LEFT, padx=(4, 0))
                pop._toggle_word_form = toggle_word_form

            if suggestion.changed:
                _ensure_toggle_button()

            meaning_entry = ui_foundation.ctk_entry(
                body,
                textvariable=meaning_var,
                placeholder_text=config.ui("Nghĩa…", "Meaning…"),
                width=250,
                height=30,
            )
            meaning_entry.pack(anchor="w", pady=(0, 4))
            for target_w in (meaning_entry, getattr(meaning_entry, "_entry", None)):
                if target_w is not None:
                    target_w.bind("<Escape>", close, add="+")

            result_label = ui_foundation.ctk_label(
                body, "", size=12, muted=True, wraplength=260, justify="left"
            )
            result_label.pack(anchor="w", pady=(2, 6))

            def toggle_highlight():
                if state["closed"]:
                    return
                if "picked" in widget.tag_names(start):
                    widget.tag_remove("picked", start, end)
                else:
                    widget.tag_add("picked", start, end)

            ai_report = ai_notice.report_button(
                body, ai_notice.WORD, lambda: lemma_hint_label.cget("text")
            )

            def _show_lemma_hint(text: str) -> None:  # only for AI suggestions
                lemma_hint_label.configure(text=text)
                if text and not ai_report.winfo_manager():
                    ai_report.pack(anchor="w", before=word_row)
                if text and not lemma_hint_label.winfo_manager():
                    lemma_hint_label.pack(anchor="w", pady=(2, 4), before=word_row)

            def _apply_validated_ai_now(validated: lemmatizer.LemmaSuggestion, base_norm: str) -> None:
                """Apply a validated AI lemma/meaning atomically (called seamlessly when no
                manual meaning exists, or after explicit user acceptance)."""
                chosen = validated.lemma
                lemma_changed = normalize(chosen) != base_norm
                state["active_base"] = chosen
                state["showing_surface"] = False
                if lemma_changed:
                    _set_word_var(chosen, bump_rev=True, reconcile_meaning=False)
                if normalize(chosen) != normalize(word):
                    _ensure_toggle_button()
                note_part = f" · {validated.note}" if validated.note else ""
                _show_lemma_hint(
                    config.ui(
                        f"AI gợi ý dạng gốc: {chosen}{note_part}",
                        f"AI suggests the base form: {chosen}{note_part}",
                    )
                )
                if validated.meaning_hint:
                    _set_meaning_auto(validated.meaning_hint, for_word=chosen)
                elif lemma_changed:
                    _handle_meaning_after_word_change(chosen)
                result_label.configure(text="")

            def accept_pending_ai_suggestion() -> bool:
                """Explicitly accept a staged AI (lemma, meaning) suggestion over a manual meaning."""
                staged = pending_ai["data"]
                if staged is None or state["closed"] or not _scope_is_current():
                    _clear_pending_ai_suggestion()
                    return False
                validated, expected_rev, expected_word_rev, expected_norm = staged
                if (
                    state["rev"] != expected_rev
                    or state["word_rev"] != expected_word_rev
                    or normalize(_current_target_word()) != expected_norm
                ):
                    _clear_pending_ai_suggestion()
                    return False
                _clear_pending_ai_suggestion()
                _apply_validated_ai_now(validated, expected_norm)
                return True

            def _apply_ai_context_lemma(ai_payload, snap: _PopupRequestSnapshot) -> str:
                """Apply AI lemma + meaning atomically, preserving manually entered meanings.

                Returns ``"applied"`` when applied seamlessly, ``"staged"`` when a manual
                meaning exists and the suggestion awaits explicit acceptance, or
                ``"rejected"`` when stale or invalid.
                """
                if not _is_snapshot_valid(snap):
                    return "rejected"
                validated = lemmatizer._sanitize_ai_suggestion(
                    ai_payload, surface=snap.requested_word, language_code=snap.source
                )
                if validated is None:
                    return "rejected"

                has_manual_meaning = (
                    state["meaning_origin"] == "manual"
                    and bool(meaning_var.get().strip())
                )
                if has_manual_meaning:
                    # C1: Never discard a manually entered meaning without explicit acceptance.
                    pending_ai["data"] = (
                        validated,
                        state["rev"],
                        state["word_rev"],
                        snap.requested_norm,
                    )
                    if apply_ai_btn is not None:
                        try:
                            if apply_ai_btn.winfo_exists() and not apply_ai_btn.winfo_manager():
                                apply_ai_btn.pack(side=tk.LEFT, padx=(0, 6), before=close_btn)
                        except tk.TclError:
                            pass
                    note_part = f" · {validated.note}" if validated.note else ""
                    meaning_part = f" — {validated.meaning_hint}" if validated.meaning_hint else ""
                    _show_lemma_hint(
                        config.ui(
                            f"Gợi ý AI: {validated.lemma}{meaning_part}{note_part}",
                            f"AI suggestion: {validated.lemma}{meaning_part}{note_part}",
                        )
                    )
                    result_label.configure(
                        text=config.ui(
                            "Nghĩa bạn nhập vẫn được giữ. Bấm “Dùng gợi ý AI” nếu muốn thay bằng gợi ý trên.",
                            "Your entered meaning is preserved. Press “Apply AI” to replace it with the suggestion.",
                        )
                    )
                    return "staged"

                _clear_pending_ai_suggestion()
                _apply_validated_ai_now(validated, snap.requested_norm)
                return "applied"

            ai_refine_btn = None

            def _set_ai_btn_enabled(enabled: bool) -> None:
                if ai_refine_btn is None or state["closed"]:
                    return
                try:
                    ai_refine_btn.configure(state="normal" if enabled else "disabled")
                except tk.TclError:
                    pass

            def request_ai_refine():
                """Explicit non-blocking contextual AI refinement with B2/B3 lifecycle & auth binding."""
                if state["closed"] or not _scope_is_current():
                    return
                if source == native or not ai_teacher.is_configured():
                    return
                if state["ai_pending"]:
                    return
                query_word = _current_target_word()
                if not query_word:
                    result_label.configure(
                        text=config.ui("Hãy nhập từ trước khi hỏi AI.", "Enter a word before asking AI.")
                    )
                    return
                snap = _snapshot_for(query_word)
                cache_key = (
                    snap.scope,
                    snap.requested_norm,
                    normalize(sentence),
                )
                lock = self._get_ai_lemma_lock()
                cache = self._get_ai_lemma_cache()
                inflight = self._get_ai_lemma_inflight()

                with lock:
                    if cache_key in cache:
                        cached = cache[cache_key]
                        cache.move_to_end(cache_key)
                    else:
                        cached = None
                        if cache_key in inflight:
                            return
                        inflight.add(cache_key)

                if cached is not None:
                    _apply_ai_context_lemma(cached, snap)
                    return

                state["ai_pending"] = True
                _set_ai_btn_enabled(False)
                result_label.configure(
                    text=config.ui("Đang hỏi AI…", "Asking the AI…")
                )

                req_state = {"tainted": False}
                gen_reader = getattr(self, "account_generation_reader", None)

                def _work():
                    try:
                        # B3: Revalidate initiating account/auth context BEFORE dispatch.
                        if not _scope_is_current() or not self._auth_context_still_current(snap.auth_context):
                            req_state["tainted"] = True
                            raise ai_teacher.AITeacherError("Phiên đăng nhập đã thay đổi.")
                        payload = self._invoke_ai_lemmatize(
                            snap.requested_word,
                            sentence,
                            language_code=snap.source,
                            native_code=snap.native,
                            auth_context=snap.auth_context,
                            account_generation_reader=gen_reader,
                        )
                        # B3: Revalidate AFTER request returns (catches switch-while-running
                        # and taints the request against A -> B -> A switch-back).
                        if not _scope_is_current() or not self._auth_context_still_current(snap.auth_context):
                            req_state["tainted"] = True
                            raise ai_teacher.AITeacherError("Phiên đăng nhập đã thay đổi.")
                        return payload
                    finally:
                        # B2: Always release inflight reservation independently of widget lifecycle.
                        with lock:
                            inflight.discard(cache_key)

                def _on_ok(ai_payload):
                    state["ai_pending"] = False
                    _set_ai_btn_enabled(True)
                    if req_state["tainted"] or not _scope_is_current() or not self._auth_context_still_current(snap.auth_context):
                        return
                    validated = lemmatizer._sanitize_ai_suggestion(
                        ai_payload, surface=snap.requested_word, language_code=snap.source
                    )
                    if validated is not None:
                        with lock:
                            # Double-check scope before caching (never cache under invalid/mismatched scope).
                            if not req_state["tainted"] and _scope_is_current() and self._auth_context_still_current(snap.auth_context):
                                cache[cache_key] = {
                                    "lemma": validated.lemma,
                                    "meaning": validated.meaning_hint,
                                    "part_of_speech": validated.part_of_speech,
                                    "note": validated.note,
                                }
                                while len(cache) > _AI_LEMMA_CACHE_MAX:
                                    cache.popitem(last=False)
                    if not _is_snapshot_valid(snap):
                        return
                    if validated is None:
                        result_label.configure(
                            text=config.ui(
                                "AI chưa có gợi ý phù hợp. Từ của bạn được giữ nguyên.",
                                "The AI had no good suggestion. Your word is unchanged.",
                            )
                        )
                        return
                    _apply_ai_context_lemma(ai_payload, snap)

                def _on_err(_error):
                    state["ai_pending"] = False
                    _set_ai_btn_enabled(True)
                    if req_state["tainted"] or not _is_snapshot_valid(snap):
                        return
                    result_label.configure(
                        text=config.ui(
                            "AI chưa trả lời được. Từ của bạn được giữ nguyên.",
                            "The AI did not answer. Your word is unchanged.",
                        )
                    )

                try:
                    ui_common.run_async(pop, _work, _on_ok, _on_err)
                except Exception:
                    with lock:
                        inflight.discard(cache_key)
                    state["ai_pending"] = False
                    _set_ai_btn_enabled(True)
                    raise

            def _lookup_target(query_word: str, q_source: str, q_native: str):
                return dictionary.lookup_with_headword(query_word, q_source, q_native)

            def _report_headword_mismatch(snap: _PopupRequestSnapshot, matched_headword: str, glosses: list) -> None:
                """Uniform B1 behavior for both Translate and Save on lexical headword mismatch."""
                first_gloss = glosses[0] if glosses else ""
                result_label.configure(text=config.ui(
                    f"Không thấy “{snap.requested_word}” trong từ điển. Từ gần nhất là “"
                    f"{matched_headword}”: {first_gloss}. Bạn có thể sửa từ hoặc tự gõ "
                    "nghĩa rồi bấm Lưu.",
                    f"“{snap.requested_word}” is not in the dictionary. The closest word "
                    f"is “{matched_headword}”: {first_gloss}. Fix the word, or type a "
                    "meaning and press Save.",
                ))

            def translate_word():
                if state["closed"] or not _scope_is_current():
                    return
                query_word = _current_target_word()
                if not query_word:
                    result_label.configure(
                        text=config.ui("Hãy nhập từ trước khi dịch.", "Enter a word before translating.")
                    )
                    return
                snap = _snapshot_for(query_word)
                result_label.configure(text=config.ui("Đang dịch từ…", "Translating word…"))

                def show(outcome):
                    if not _is_snapshot_valid(snap):
                        return
                    if isinstance(outcome, tuple) and len(outcome) == 2:
                        matched_headword, glosses = outcome
                    else:
                        matched_headword, glosses = "", outcome
                    if glosses and not self._headword_matches_target(
                        matched_headword, snap.requested_word, snap.source
                    ):
                        # Never silently adopt a different lexical headword or fill its gloss.
                        _report_headword_mismatch(snap, matched_headword, glosses)
                        return
                    self._show_word_glosses(
                        result_label,
                        meaning_var,
                        glosses,
                        snap.source,
                        snap.native,
                        set_meaning=lambda m: _set_meaning_auto(m, for_word=snap.requested_word),
                        allow_fill_meaning=state["meaning_origin"] != "manual",
                    )

                def failed(error):
                    if _is_snapshot_valid(snap):
                        result_label.configure(text=str(error))

                ui_common.run_async(
                    pop,
                    lambda q=snap.requested_word, s=snap.source, n=snap.native: _lookup_target(q, s, n),
                    show,
                    failed,
                )

            def translate_sentence():
                if state["closed"] or not _scope_is_current():
                    return
                if not sentence:
                    result_label.configure(
                        text=config.ui("Không thấy câu quanh từ này.", "No sentence around this word.")
                    )
                    return
                result_label.configure(text=config.ui("Đang dịch câu…", "Translating sentence…"))

                def show(text):
                    if state["closed"] or not _scope_is_current():
                        return
                    if text:
                        result_label.configure(text=f"{sentence}\n\n{text}")
                    else:
                        result_label.configure(text=config.ui(
                            f"Không dịch được câu:\n{sentence}",
                            f"Couldn't translate:\n{sentence}",
                        ))

                def failed(error):
                    if not state["closed"] and _scope_is_current():
                        result_label.configure(text=str(error))

                ui_common.run_async(
                    pop,
                    lambda s=source, n=native: dictionary.translate_sentence(sentence, s, n),
                    show,
                    failed,
                )

            def _report_duplicate(dup: lemmatizer.DuplicateCheckResult, target_word: str) -> bool:
                if dup.status in ("exact", "equivalent") and dup.entry is not None:
                    existing_label = strip_tags(entry_word(dup.entry)) or target_word
                    result_label.configure(text=config.ui(
                        f"Từ này đã có trong danh sách ({existing_label}).",
                        f"This word is already in your list ({existing_label}).",
                    ))
                    return True
                if dup.status == "ambiguous":
                    labels = ", ".join(
                        strip_tags(entry_word(item))
                        for item in dup.candidates[:4]
                        if entry_word(item)
                    )
                    result_label.configure(text=config.ui(
                        f"Đã có nhiều mục gần giống ({labels}). Hãy thêm mạo từ để phân biệt rồi lưu lại.",
                        f"Multiple similar entries exist ({labels}). Add an article to distinguish before saving.",
                    ))
                    return True
                return False

            def remember(target_word: str, meaning: str) -> bool:
                if state["closed"] or not _scope_is_current():
                    return False
                if not str(target_word or "").strip():
                    result_label.configure(text=config.ui(
                        "Hãy nhập từ cần lưu trước khi lưu.",
                        "Enter a word before saving.",
                    ))
                    return False
                dup = lemmatizer.inspect_existing_vocab_entry(self.store, target_word, source)
                if _report_duplicate(dup, target_word):
                    return dup.status != "ambiguous"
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
                if state["closed"] or not _scope_is_current():
                    return
                target_word = _current_target_word()
                if not target_word:
                    result_label.configure(text=config.ui(
                        "Hãy nhập từ cần lưu trước khi lưu.",
                        "Enter a word before saving.",
                    ))
                    return
                dup = lemmatizer.inspect_existing_vocab_entry(self.store, target_word, source)
                if _report_duplicate(dup, target_word):
                    return

                target_norm = normalize(target_word)
                meaning = meaning_var.get().strip()

                # Defense-in-depth B1: never save an auto-generated meaning that does not
                # belong to the exact current word & revision.
                if meaning and state["meaning_origin"] == "auto":
                    if (
                        state["meaning_for_word"] != target_norm
                        or state["meaning_for_word_rev"] != state["word_rev"]
                    ):
                        _set_meaning_auto("", for_word="")
                        meaning = ""

                # B1 manual draft guard: preserve user's manual meaning across word edits,
                # but require explicit re-confirmation before saving under the changed word.
                if meaning and state["meaning_origin"] == "manual" and state["manual_draft_needs_confirm"]:
                    if (
                        state["manual_draft_confirm_word"] == target_norm
                        and state["manual_draft_confirm_rev"] == state["word_rev"]
                    ):
                        state["manual_draft_needs_confirm"] = False
                        state["meaning_for_word"] = target_norm
                        state["meaning_for_word_rev"] = state["word_rev"]
                    else:
                        state["manual_draft_confirm_word"] = target_norm
                        state["manual_draft_confirm_rev"] = state["word_rev"]
                        result_label.configure(text=config.ui(
                            f"Từ đã đổi sang “{target_word}” — kiểm tra lại nghĩa đã nhập rồi bấm Lưu lần nữa để xác nhận.",
                            f"Word changed to “{target_word}” — check your entered meaning and press Save again to confirm.",
                        ))
                        return

                if meaning:
                    remember(target_word, meaning)
                    return

                snap = _snapshot_for(target_word)
                result_label.configure(
                    text=config.ui("Đang tìm nghĩa để lưu…", "Looking up a meaning to save…")
                )

                def show(outcome):
                    if not _is_snapshot_valid(snap):
                        if not state["closed"] and _scope_is_current():
                            result_label.configure(text=config.ui(
                                "Từ đã thay đổi khi đang tra nghĩa — hãy bấm Lưu lại.",
                                "Word changed while looking up meaning — press Save again.",
                            ))
                        return
                    if isinstance(outcome, tuple) and len(outcome) == 2:
                        matched_headword, glosses = outcome
                    else:
                        matched_headword, glosses = "", outcome
                    if not glosses:
                        result_label.configure(text=config.ui(
                            "Không thấy nghĩa. Hãy gõ nghĩa vào ô rồi bấm Lưu.",
                            "No meaning found. Type one in the box, then press Save.",
                        ))
                        return
                    # Uniform B1 contract: never silently adopt a different lexical headword
                    # or save its gloss under snap.requested_word.
                    if not self._headword_matches_target(
                        matched_headword, snap.requested_word, snap.source
                    ):
                        _report_headword_mismatch(snap, matched_headword, glosses)
                        return
                    self._show_word_glosses(
                        result_label,
                        meaning_var,
                        glosses,
                        snap.source,
                        snap.native,
                        set_meaning=lambda m: _set_meaning_auto(m, for_word=snap.requested_word),
                        allow_fill_meaning=True,
                    )
                    remember(snap.requested_word, glosses[0])

                def failed(error):
                    if _is_snapshot_valid(snap):
                        result_label.configure(text=str(error))

                ui_common.run_async(
                    pop,
                    lambda q=snap.requested_word, s=snap.source, n=snap.native: _lookup_target(q, s, n),
                    show,
                    failed,
                )

            pop._word_var = word_var
            pop._meaning_var = meaning_var
            pop._suggestion = suggestion
            pop._save_action = add_word
            pop._translate_action = translate_word
            pop._ai_refine_action = request_ai_refine
            pop._apply_ai_suggestion_action = accept_pending_ai_suggestion
            pop._close_action = close
            pop._result_label = result_label
            pop._toggle_word_form = toggle_word_form if toggle_form_btn is not None else None
            pop._user_edited = user_edited
            pop._state = state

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
            if (
                getattr(self, "lemma_ai_resolver", None) is None
                and source != native
                and ai_teacher.is_configured()
            ):
                ai_refine_btn = ui_foundation.ctk_secondary_button(
                    row2,
                    config.ui("Hỏi AI", "Ask AI"),
                    request_ai_refine,
                    height=30,
                    font_size=11,
                    corner_radius=8,
                )
                ai_refine_btn.pack(side=tk.LEFT, padx=(0, 6))
                apply_ai_btn = ui_foundation.ctk_primary_button(
                    row2,
                    config.ui("Dùng gợi ý AI", "Apply AI"),
                    accept_pending_ai_suggestion,
                    height=30,
                    font_size=11,
                    corner_radius=8,
                )
            close_btn = ui_foundation.ctk_quiet_button(
                row2, config.ui("Đóng", "Close"), close, height=30, font_size=11
            )
            close_btn.pack(side=tk.LEFT)

            self._place_word_overlay(pop, x_root, y_root)
            try:
                pop.lift()
                pop.focus_set()
                pop.grab_set()
            except tk.TclError:
                pass
        except Exception:
            close()
            raise
        self.window.wait_window(pop)

    def _place_word_overlay(self, pop, x_root, y_root):
        """Place the in-window word overlay near the click, never covering Emergency Exit."""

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
            max_y = max(8, parent_h - height - 8)
            em_btn = getattr(self, "_emergency_btn", None)
            if em_btn is not None:
                try:
                    if em_btn.winfo_exists() and em_btn.winfo_ismapped():
                        em_top = int(em_btn.winfo_rooty()) - int(origin_y)
                        safe_above = em_top - height - 8
                        if safe_above >= 8:
                            max_y = min(max_y, safe_above)
                except tk.TclError:
                    pass
            x = int(x_root) - int(origin_x)
            y = int(y_root) - int(origin_y)
            x = min(max(8, x), max(8, parent_w - width - 8))
            y = min(max(8, y), max_y)
            pop.place(x=x, y=y)

        clamp()
        pop.after(30, clamp)

    def _show_word_glosses(
        self,
        label,
        meaning_var,
        glosses,
        source,
        native,
        *,
        set_meaning=None,
        allow_fill_meaning: bool = True,
    ):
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
        if allow_fill_meaning and not meaning_var.get():
            if callable(set_meaning):
                set_meaning(glosses[0])
            else:
                meaning_var.set(glosses[0])

    def _highlight_target_words(self):
        """Tô đậm các từ mục tiêu để dễ thấy chúng được dùng thế nào."""
        words = self.test.get("target_words") or []
        if not words:
            return

        self.passage_text.tag_configure(
            "target", font=(brand.FONT_BODY_FAMILY, 13, "bold"), foreground=ui_common.COLOR_ACCENT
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
        right.grid(row=0, column=1, sticky="nsew")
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
            wraplength=360,
        ).pack(anchor="w", pady=(0, 6))

        scroller = ui_foundation.ctk_scrollable(right)
        self._question_scroller = scroller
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
        ui_foundation.ctk_label(frame, _in_own_language(group["title"]), size=13, weight="bold").pack(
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
                option_row, _in_own_language(option["text"]), ui_common.FONT_SMALL, ui_foundation.COLOR_MUTED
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
        ui_foundation.ctk_label(frame, _in_own_language(group["title"]), size=13, weight="bold").pack(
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
                wording = _in_own_language(option["text"])
                # "TRUE - the passage says so" already starts with its label.
                labelled = wording.upper().startswith(option["key"].upper() + " ")
                key = "" if labelled or wording.upper() == option["key"].upper() else option["key"]
                ctk.CTkRadioButton(
                    option_row,
                    text=key,
                    variable=var,
                    value=option["key"],
                    font=ui_foundation.ctk_font(size=12, weight="bold"),
                    text_color=ui_foundation.COLOR_TEXT,
                    fg_color=ui_foundation.COLOR_PRIMARY,
                    hover_color=ui_foundation.COLOR_PRIMARY_ACTIVE,
                    border_color=ui_foundation.COLOR_BORDER,
                    width=48 if key else 28,
                ).pack(side=tk.LEFT, anchor="n", padx=(0, 6))
                option_text = self._prepare_lookup_text(option_row, wording, ui_common.FONT_BODY)
                if option["text"] in _ENGLISH_DEFAULTS:
                    # The app's own words are not for looking up: a click answers.
                    option_text.configure(cursor="arrow")
                    option_text.bind(
                        "<Button-1>",
                        lambda _event, var=var, value=option["key"]: var.set(value) or "break",
                    )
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
            config.ui("Danh sách từ", "Word list"),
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

        self._add_exit_button(footer, height=36, side=tk.RIGHT)

        need = f"{config.READING_PASS_RATIO * 100:.0f}%"
        self.feedback_label = ui_foundation.ctk_label(
            parent,
            config.ui(
                f"Đúng ít nhất {need} số câu là xong phần đọc.",
                f"Get at least {need} right to finish the reading.",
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
                title=config.ui("Danh sách từ", "Word list"),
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
