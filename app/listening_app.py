"""Listening activity Tk adapter (Phase 17C content + 17B audio).

Launched from StudyMaster. Owns ScreenGuard when locked.
Content loads asynchronously; audio uses the existing provider seam.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

import ai_notice
import brand
import config
import street_scene
import ui_common
import ui_foundation
from listening import (
    ListeningAudioError,
    ListeningAudioProvider,
    ListeningError,
    ListeningItem,
    ListeningSession,
)
from listening_source import (
    NoListeningAvailable,
    build_listening_item,
    bundled_listening_item,
)
from listening_windows_tts import NORMAL_RATE, SLOW_RATE
from speech_player import finish_playback, reserve_playback
from word_lookup_overlay import (
    open_word_action_overlay,
    prepare_clickable_text,
    word_at_text_index,
)


class ListeningApp:
    """Play → answer → Check → Continue with async AI/bundled content."""

    def __init__(
        self,
        window: tk.Misc,
        *,
        language_code: str = None,
        audio_provider: Optional[ListeningAudioProvider] = None,
        item: Optional[ListeningItem] = None,
        content_loader: Optional[Callable[[], ListeningItem]] = None,
        vocab_store=None,
        on_completed: Optional[Callable[[], None]] = None,
        on_failed: Optional[Callable[[], None]] = None,
        on_skip: Optional[Callable[[], None]] = None,
        on_emergency: Optional[Callable[[], None]] = None,
        required: bool = False,
        locked: bool = False,
    ):
        self.window = window
        self.language_code = language_code or config.active_code()
        self.audio_provider = audio_provider
        self.on_completed = on_completed
        self.on_failed = on_failed
        self.on_skip = on_skip
        self.on_emergency = on_emergency
        self.required = bool(required)
        self.locked = locked
        self._play_busy = False
        self._load_generation = 0
        self._closed = False
        self._word_popup = None
        self.vocab_store = vocab_store
        self.session: Optional[ListeningSession] = None
        self._prebuilt_item = item
        self._content_loader = content_loader

        self._use_ctk = isinstance(window, tk.Misc)
        ui_common.apply_theme(window)
        try:
            window.configure(bg=ui_foundation.COLOR_BG if self._use_ctk else ui_common.COLOR_BG)
        except tk.TclError:
            pass
        window.title(f"{brand.NAME} — {config.ui('Nghe', 'Listening')}")
        if not locked:
            window.geometry("600x700")
            try:
                window.minsize(500, 440)
            except tk.TclError:
                pass

        self.guard = ui_common.ScreenGuard(
            window,
            enabled=config.LOCK_SCREEN if locked else False,
            on_close_attempt=self._on_close_attempt,
            on_unlocked_close=self._leave_unlocked,
        )

        if self._use_ctk:
            ctk = ui_foundation.init_ctk()
            self.root = ui_foundation.ctk_shell(window, padx=22, pady=18)
            ui_foundation.ctk_label(
                self.root, config.ui("Nghe", "Listening"), size=22, weight="bold"
            ).pack(anchor="w")
            ui_foundation.ctk_label(
                self.root,
                config.language_name(self.language_code),
                size=12,
                muted=True,
            ).pack(anchor="w", pady=(2, 12))
            self.body = ctk.CTkFrame(
                self.root, fg_color="transparent", corner_radius=0
            )
            self.body.pack(fill=tk.BOTH, expand=True)
            street_scene.pack_street(
                self.root.master, content=560, low=1, high=400, fox=True
            )
        else:
            self.root = ttk.Frame(window, padding=ui_common.PAD_PAGE)
            self.root.pack(fill=tk.BOTH, expand=True)
            ttk.Label(
                self.root, text=config.ui("Nghe", "Listening"), style="Page.TLabel"
            ).pack(anchor="w")
            ttk.Label(
                self.root,
                text=config.language_name(self.language_code),
                style="Muted.TLabel",
            ).pack(anchor="w", pady=(0, 12))
            self.body = ttk.Frame(self.root)
            self.body.pack(fill=tk.BOTH, expand=True)

        if self._prebuilt_item is not None:
            self._bind_item(self._prebuilt_item)
            return

        self._show_loading()
        self._start_content_load()

    def _alive(self) -> bool:
        if self._closed:
            return False
        try:
            return bool(self.window.winfo_exists())
        except tk.TclError:
            return False

    def _clear_body(self):
        for child in self.body.winfo_children():
            try:
                child.destroy()
            except tk.TclError:
                pass

    def _set_status(self, widget, text: str, color: str = None):
        if widget is None:
            return
        try:
            if self._use_ctk:
                kwargs = {"text": text}
                if color is not None:
                    kwargs["text_color"] = color
                widget.configure(**kwargs)
            else:
                kwargs = {"text": text}
                if color is not None:
                    kwargs["foreground"] = color
                widget.config(**kwargs)
        except tk.TclError:
            pass

    def _add_emergency_button(self, parent, *, height: int = 34, **pack):
        """Emergency exit belongs to the screen lock. Without it the window just closes."""
        if not self.guard.locks_the_user():
            return
        label = config.ui("Thoát khẩn cấp", "Emergency exit")
        if self._use_ctk:
            button = ui_foundation.ctk_danger_button(
                parent, label, self._emergency_exit, height=height
            )
        else:
            button = ttk.Button(
                parent, text=label, style="Small.TButton", command=self._emergency_exit
            )
        button.pack(**pack)

    def _show_loading(self):
        self._clear_body()
        if self._use_ctk:
            ctk = ui_foundation.init_ctk()
            card_outer = ui_foundation.ctk_card(self.body, corner_radius=14)
            card_outer.pack(fill=tk.X)
            card = ctk.CTkFrame(card_outer, fg_color="transparent", corner_radius=0)
            card.pack(fill=tk.X, padx=18, pady=18)
            ui_foundation.ctk_label(
                card,
                config.ui(
                    "Đang chuẩn bị bài nghe…",
                    "Preparing listening exercise…",
                ),
                size=13,
                muted=True,
                wraplength=480,
            ).pack(anchor="w", pady=(0, 14))
            actions = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
            actions.pack(fill=tk.X)
            self._add_emergency_button(actions, side=tk.RIGHT)
            if callable(self.on_skip):
                ui_foundation.ctk_quiet_button(
                    actions,
                    config.ui("Bỏ qua", "Skip"),
                    self._skip,
                ).pack(side=tk.RIGHT, padx=(0, 8))
            return
        ttk.Label(
            self.body,
            text=config.ui(
                "Đang chuẩn bị bài nghe…",
                "Preparing listening exercise…",
            ),
            style="Muted.TLabel",
            wraplength=480,
        ).pack(anchor="w", pady=(8, 16))
        if callable(self.on_skip):
            ttk.Button(
                self.body,
                text=config.ui("Bỏ qua", "Skip"),
                style="Small.TButton",
                command=self._skip,
            ).pack(anchor="e")
        self._add_emergency_button(self.body, anchor="e", pady=(8, 0))

    def _default_content_loader(self) -> ListeningItem:
        if self._content_loader is not None:
            return self._content_loader()
        from study_data import open_study_data

        bundle = open_study_data(self.language_code)
        store = self.vocab_store or bundle.vocab
        progress = bundle.progress
        summaries = None
        try:
            from mistake_book import load_mistake_summaries

            summaries = load_mistake_summaries(language_code=self.language_code)
        except Exception:
            summaries = None
        return build_listening_item(
            store,
            progress,
            language_code=self.language_code,
            native_code=config.native_code(),
            native_label=config.native_label(),
            level=config.READING_LEVEL,
            mistake_summaries=summaries,
        )

    def _start_content_load(self):
        self._load_generation += 1
        generation = self._load_generation
        language = self.language_code

        def work():
            return self._default_content_loader()

        def on_ok(item: ListeningItem):
            if generation != self._load_generation or not self._alive():
                return
            if language != self.language_code:
                return
            self._bind_item(item)

        def on_error(error: Exception):
            if generation != self._load_generation or not self._alive():
                return
            self.session = ListeningSession.create(
                self.language_code,
                audio_provider=self.audio_provider,
                item=ListeningItem(text="", question="", answer=""),
            )
            self.session.unavailable = True
            self.session.unavailable_reason = "no_content"
            self._build_unavailable(extra=str(error))

        ui_common.run_async(self.window, work, on_ok, on_error)

    def _bind_item(self, item: ListeningItem):
        self.session = ListeningSession.create(
            self.language_code,
            item=item,
            audio_provider=self.audio_provider,
        )
        if self.session.unavailable:
            self._build_unavailable()
            return
        self._build_exercise()

    def _build_unavailable(self, extra: str = ""):
        self._clear_body()
        reason = ""
        if self.session is not None:
            reason = self.session.unavailable_reason_message()
            if not reason:
                if self.session.unavailable_reason == "no_voice":
                    reason = config.ui(
                        "Máy này chưa có giọng đọc "
                        f"{config.language_name(self.language_code)}.",
                        f"This PC has no {config.language_name(self.language_code)} voice "
                        "yet.",
                    )
                elif self.session.unavailable_reason == "no_content":
                    reason = config.ui(
                        "Chưa có bài nghe cho ngôn ngữ này.",
                        "No listening exercise is available for this language.",
                    )
                else:
                    reason = config.ui(
                        "Máy này chưa có giọng đọc nên chưa nghe được.",
                        "This PC has no voice installed, so listening is not available.",
                    )
        if extra and not reason:
            reason = extra
        elif extra:
            reason = f"{reason}\n\n{extra}" if reason else extra
        if self._use_ctk:
            ctk = ui_foundation.init_ctk()
            card_outer = ui_foundation.ctk_card(self.body, corner_radius=14)
            card_outer.pack(fill=tk.X)
            card = ctk.CTkFrame(card_outer, fg_color="transparent", corner_radius=0)
            card.pack(fill=tk.X, padx=18, pady=18)
            ui_foundation.ctk_label(
                card, reason, size=13, muted=True, wraplength=480
            ).pack(anchor="w", pady=(0, 16))
            actions = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
            actions.pack(fill=tk.X)
            self._add_emergency_button(actions, side=tk.RIGHT)
            ui_foundation.ctk_primary_button(
                actions,
                config.ui("Tiếp tục", "Continue"),
                self._resolve_unavailable,
                height=36,
                width=112,
            ).pack(side=tk.RIGHT, padx=(0, 8))
            return
        ttk.Label(
            self.body,
            text=reason,
            style="Muted.TLabel",
            wraplength=480,
        ).pack(anchor="w", pady=(8, 16))
        ttk.Button(
            self.body,
            text=config.ui("Tiếp tục", "Continue"),
            style="Primary.TButton",
            command=self._resolve_unavailable,
        ).pack(anchor="e")
        self._add_emergency_button(self.body, anchor="e", pady=(8, 0))

    def _build_exercise(self):
        """Render the play/answer UI. Construction failures go to unavailable."""
        try:
            self._render_exercise_widgets()
        except Exception as error:  # noqa: BLE001 - recover into unavailable lifecycle
            if self.session is not None:
                self.session.unavailable = True
                if not self.session.unavailable_reason:
                    self.session.unavailable_reason = "no_content"
            # Drop any partial widgets (e.g. Play without status) before recovery UI.
            for attr in (
                "play_button",
                "slow_button",
                "replay_button",
                "question_text",
                "answer_entry",
                "status",
                "check_button",
                "continue_button",
                "transcript_frame",
            ):
                if hasattr(self, attr):
                    try:
                        delattr(self, attr)
                    except Exception:
                        pass
            if self._alive():
                self._build_unavailable(extra=str(error))

    def _written_by_ai(self) -> bool:
        """Everything except the samples that come with the app."""
        return self.session.item != bundled_listening_item(
            self.language_code, native_code=config.native_code()
        )

    def _ai_text(self) -> str:
        item = self.session.item
        shown = [item.question]
        if self.session.answered:  # the text stays hidden until then
            shown += [item.text, item.meaning]
        return "\n".join(part for part in shown if part)

    def _render_exercise_widgets(self):
        self._clear_body()
        assert self.session is not None
        if self._use_ctk:
            ctk = ui_foundation.init_ctk()
            card_outer = ui_foundation.ctk_card(self.body, corner_radius=14)
            card_outer.pack(fill=tk.BOTH, expand=True)
            card = ctk.CTkFrame(card_outer, fg_color="transparent", corner_radius=0)
            card.pack(fill=tk.BOTH, expand=True, padx=18, pady=16)

            ui_foundation.ctk_label(
                card,
                config.ui(
                    "Nghe rồi trả lời câu hỏi. Lời thoại sẽ hiện sau khi bạn trả lời.",
                    "Listen, then answer the question. The text appears after you answer.",
                ),
                size=12,
                muted=True,
                wraplength=480,
            ).pack(anchor="w")

            controls = ctk.CTkFrame(card, fg_color="transparent", corner_radius=0)
            controls.pack(anchor="w", pady=(12, 10))
            self.play_button = ui_foundation.ctk_secondary_button(
                controls,
                config.ui("Phát", "Play"),
                lambda: self._play(NORMAL_RATE),
                height=34,
                font_size=12,
                width=84,
                corner_radius=10,
            )
            self.play_button.pack(side=tk.LEFT)
            self.slow_button = ui_foundation.ctk_secondary_button(
                controls,
                config.ui("Chậm", "Slow"),
                lambda: self._play(SLOW_RATE),
                height=34,
                font_size=12,
                width=84,
                corner_radius=10,
            )
            self.slow_button.pack(side=tk.LEFT, padx=(8, 0))
            self.replay_button = ui_foundation.ctk_quiet_button(
                controls,
                config.ui("Nghe lại", "Replay"),
                lambda: self._play(NORMAL_RATE),
                height=34,
                font_size=12,
                width=92,
            )
            self.replay_button.pack(side=tk.LEFT, padx=(8, 0))

            ui_foundation.ctk_label(
                card, config.ui("Câu hỏi", "Question"), size=11, muted=True
            ).pack(anchor="w", pady=(4, 2))
            q_holder = ctk.CTkFrame(
                card, fg_color=ui_foundation.COLOR_FIELD, corner_radius=10
            )
            q_holder.pack(fill=tk.X, pady=(0, 10))
            self.question_text = prepare_clickable_text(
                q_holder,
                self.session.item.question,
                font=ui_common.FONT_BODY,
                on_click=self._on_question_word_click,
                height=3,
                width=58,
            )
            self.question_text.configure(bg=ui_foundation.COLOR_FIELD)
            self.question_text.pack(anchor="w", fill=tk.X, padx=10, pady=8)

            self.answer_var = tk.StringVar()
            self.answer_entry = ui_foundation.ctk_entry(
                card, textvariable=self.answer_var, width=420, height=38
            )
            self.answer_entry.pack(anchor="w", fill=tk.X)
            self.answer_entry.focus_set()

            self.status = ui_foundation.ctk_label(
                card, "", size=12, muted=True, wraplength=480
            )
            self.status.pack(anchor="w", pady=(8, 0))

            # Transcript/meaning containers stay empty until Check (no hidden content).
            self.transcript_frame = ctk.CTkFrame(
                card, fg_color="transparent", corner_radius=0
            )
            self.transcript_frame.pack(anchor="w", fill=tk.X, pady=(8, 0))
            self.transcript_label = None
            self.transcript_text = None
            self.meaning_label = None
            if self._written_by_ai():
                ai_notice.add_row(card, ai_notice.LISTENING, self._ai_text, pady=(4, 0))

            actions = ctk.CTkFrame(self.body, fg_color="transparent", corner_radius=0)
            actions.pack(fill=tk.X, pady=(12, 0))
            self.check_button = ui_foundation.ctk_primary_button(
                actions,
                config.ui("Kiểm tra", "Check"),
                self._check,
                height=36,
                width=112,
            )
            self.check_button.pack(side=tk.LEFT)
            self.continue_button = ui_foundation.ctk_secondary_button(
                actions,
                config.ui("Xong", "Finish"),
                self._finish,
                height=36,
                width=92,
                corner_radius=10,
            )
            ui_foundation.set_widget_enabled(self.continue_button, False)
            self.continue_button.pack(side=tk.LEFT, padx=(8, 0))
            if callable(self.on_skip):
                ui_foundation.ctk_quiet_button(
                    actions,
                    config.ui("Bỏ qua", "Skip"),
                    self._skip,
                    height=36,
                ).pack(side=tk.RIGHT)
            self._add_emergency_button(
                actions,
                height=36,
                side=tk.RIGHT,
                padx=(0, 8) if callable(self.on_skip) else (0, 0),
            )
            self.window.bind("<Return>", lambda _e: self._check())
            return

        ttk.Label(
            self.body,
            text=config.ui(
                "Nghe rồi trả lời câu hỏi. Lời thoại sẽ hiện sau khi bạn trả lời.",
                "Listen, then answer the question. The text appears after you answer.",
            ),
            style="Muted.TLabel",
            wraplength=480,
        ).pack(anchor="w")

        controls = ttk.Frame(self.body)
        controls.pack(anchor="w", pady=(12, 8))
        self.play_button = ttk.Button(
            controls,
            text=config.ui("Phát", "Play"),
            style="Secondary.TButton",
            command=lambda: self._play(NORMAL_RATE),
        )
        self.play_button.pack(side=tk.LEFT)
        self.slow_button = ttk.Button(
            controls,
            text=config.ui("Chậm", "Slow"),
            style="Secondary.TButton",
            command=lambda: self._play(SLOW_RATE),
        )
        self.slow_button.pack(side=tk.LEFT, padx=(8, 0))
        self.replay_button = ttk.Button(
            controls,
            text=config.ui("Nghe lại", "Replay"),
            style="Secondary.TButton",
            command=lambda: self._play(NORMAL_RATE),
        )
        self.replay_button.pack(side=tk.LEFT, padx=(8, 0))

        ttk.Label(
            self.body,
            text=config.ui("Câu hỏi", "Question"),
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(4, 2))
        self.question_text = prepare_clickable_text(
            self.body,
            self.session.item.question,
            font=ui_common.FONT_BODY,
            on_click=self._on_question_word_click,
            height=3,
            width=58,
        )
        self.question_text.pack(anchor="w", fill=tk.X, pady=(0, 8))

        self.answer_var = tk.StringVar()
        self.answer_entry = ttk.Entry(
            self.body, textvariable=self.answer_var, width=48, font=ui_common.FONT_BODY
        )
        self.answer_entry.pack(anchor="w", fill=tk.X)
        self.answer_entry.focus_set()

        self.status = ttk.Label(self.body, text="", style="Muted.TLabel", wraplength=480)
        self.status.pack(anchor="w", pady=(8, 0))

        # Transcript/meaning containers stay empty until Check (no hidden content).
        self.transcript_frame = ttk.Frame(self.body)
        self.transcript_frame.pack(anchor="w", fill=tk.X, pady=(8, 0))
        self.transcript_label = None
        self.transcript_text = None
        self.meaning_label = None

        actions = ttk.Frame(self.body)
        actions.pack(fill=tk.X, pady=(16, 0))
        self.check_button = ttk.Button(
            actions,
            text=config.ui("Kiểm tra", "Check"),
            style="Primary.TButton",
            command=self._check,
        )
        self.check_button.pack(side=tk.LEFT)
        self.continue_button = ttk.Button(
            actions,
            text=config.ui("Xong", "Finish"),
            style="Secondary.TButton",
            command=self._finish,
            state="disabled",
        )
        self.continue_button.pack(side=tk.LEFT, padx=(8, 0))
        if callable(self.on_skip):
            ttk.Button(
                actions,
                text=config.ui("Bỏ qua", "Skip"),
                style="Small.TButton",
                command=self._skip,
            ).pack(side=tk.RIGHT)
        self._add_emergency_button(
            actions,
            side=tk.RIGHT,
            padx=(0, 8) if callable(self.on_skip) else (0, 0),
        )

        self.window.bind("<Return>", lambda _e: self._check())

    def _on_question_word_click(self, event):
        if self.session is None or self.session.unavailable:
            return
        word, _start, _end = word_at_text_index(event.widget, f"@{event.x},{event.y}")
        if not word:
            return
        question = self.session.item.question
        self._word_popup = open_word_action_overlay(
            self.window,
            word=word,
            x_root=event.x_root,
            y_root=event.y_root,
            language_code=self.language_code,
            native_code=config.native_code(),
            sentence_provider=lambda: question,
            on_save=self._save_word,
            previous=self._word_popup,
        )

    def _on_transcript_word_click(self, event):
        if self.session is None or not self.session.answered:
            return
        word, _start, _end = word_at_text_index(event.widget, f"@{event.x},{event.y}")
        if not word:
            return
        transcript = self.session.item.text
        self._word_popup = open_word_action_overlay(
            self.window,
            word=word,
            x_root=event.x_root,
            y_root=event.y_root,
            language_code=self.language_code,
            native_code=config.native_code(),
            sentence_provider=lambda: transcript,
            on_save=self._save_word,
            previous=self._word_popup,
        )

    def _save_word(self, word: str, meaning: str):
        """Return ``saved`` / ``duplicate`` / ``failed`` for truthful overlay UX."""
        store = self.vocab_store
        if store is None:
            from study_data import open_study_data

            store = open_study_data(self.language_code).vocab
        text = str(word or "").strip()
        gloss = str(meaning or "").strip()
        if not text or not gloss:
            return "failed"
        if store.index_of(text) is not None:
            return "duplicate"
        if store.add(text, gloss):
            return "saved"
        return "failed"

    def _audio_buttons(self):
        return (
            getattr(self, "play_button", None),
            getattr(self, "slow_button", None),
            getattr(self, "replay_button", None),
        )

    def _set_audio_enabled(self, enabled: bool):
        for button in self._audio_buttons():
            if button is None:
                continue
            ui_foundation.set_widget_enabled(button, enabled)

    def _same_exercise(self, language: str, generation: int, item: ListeningItem) -> bool:
        return (
            self._alive()
            and not self._closed
            and generation == self._load_generation
            and self.language_code == language
            and self.session is not None
            and self.session.item is item
            and self.session.language_code == language
        )

    def _play(self, rate: int = 0):
        if self._closed or self.session is None or self._play_busy or self.session.unavailable:
            return
        if self.session._playing:
            return
        play_button = getattr(self, "play_button", None)
        status = getattr(self, "status", None)
        if play_button is None or status is None:
            # Partial construction must not raise AttributeError on Play.
            return
        token = reserve_playback()
        if token is None:
            self._set_status(
                status,
                config.ui("Đang phát một đoạn khác.", "Another clip is still playing."),
                ui_common.COLOR_WARN,
            )
            return
        language = self.language_code
        generation = self._load_generation
        item = self.session.item
        self._play_busy = True
        self._set_audio_enabled(False)
        self._set_status(
            status,
            config.ui("Đang phát…", "Playing…"),
            ui_foundation.COLOR_MUTED,
        )
        import voice_prefs

        voice_name = voice_prefs.selected_voice_name(language) or None

        def work():
            try:
                self.session.play(rate=rate, voice_name=voice_name)
                return True
            finally:
                finish_playback(token)

        def on_ok(_result):
            self._play_busy = False
            if not self._same_exercise(language, generation, item):
                return
            try:
                if not self.session.unavailable:
                    self._set_audio_enabled(True)
                lbl = getattr(self, "status", None)
                if lbl is not None:
                    self._set_status(
                        lbl,
                        config.ui("Đã phát.", "Played."),
                        ui_foundation.COLOR_MUTED,
                    )
            except tk.TclError:
                pass

        def on_error(error: Exception):
            self._play_busy = False
            if not self._same_exercise(language, generation, item):
                return
            try:
                lbl = getattr(self, "status", None)
                if lbl is not None:
                    self._set_status(lbl, str(error), ui_common.COLOR_WARN)
            except tk.TclError:
                pass
            if self.session is not None and self.session.unavailable_reason == "no_voice":
                self._build_unavailable()
                return
            self._resolve_unavailable()

        try:
            ui_common.run_async(self.window, work, on_ok, on_error)
        except Exception:
            self._play_busy = False
            finish_playback(token)
            raise

    def _check(self):
        if self.session is None or self.session.answered or self.session.unavailable:
            return
        try:
            result = self.session.submit(self.answer_var.get())
        except ListeningError as error:
            self._set_status(self.status, str(error), ui_common.COLOR_WARN)
            return
        if result.correct:
            self._set_status(
                self.status,
                config.ui("Đúng.", "Correct."),
                ui_foundation.COLOR_PRIMARY,
            )
        else:
            self._set_status(
                self.status,
                config.ui(
                    f"Chưa đúng. Gợi ý đáp án: {result.expected}",
                    f"Not yet. Expected something like: {result.expected}",
                ),
                ui_common.COLOR_WARN,
            )

        for child in self.transcript_frame.winfo_children():
            child.destroy()
        if self._use_ctk:
            ctk = ui_foundation.init_ctk()
            ui_foundation.ctk_label(
                self.transcript_frame,
                config.ui("Lời thoại", "Text"),
                size=11,
                muted=True,
            ).pack(anchor="w")
            t_holder = ctk.CTkFrame(
                self.transcript_frame, fg_color=ui_foundation.COLOR_FIELD, corner_radius=10
            )
            t_holder.pack(fill=tk.X, pady=(2, 6))
            self.transcript_text = prepare_clickable_text(
                t_holder,
                self.session.item.text,
                font=ui_common.FONT_BODY,
                on_click=self._on_transcript_word_click,
                height=3,
                width=58,
            )
            self.transcript_text.configure(bg=ui_foundation.COLOR_FIELD)
            self.transcript_text.pack(anchor="w", fill=tk.X, padx=10, pady=8)
            if self.session.item.meaning:
                self.meaning_label = ui_foundation.ctk_label(
                    self.transcript_frame,
                    config.ui(
                        f"Nghĩa: {self.session.item.meaning}",
                        f"Meaning: {self.session.item.meaning}",
                    ),
                    size=12,
                    muted=True,
                    wraplength=480,
                )
                self.meaning_label.pack(anchor="w")
        else:
            ttk.Label(
                self.transcript_frame,
                text=config.ui("Lời thoại", "Text"),
                style="Muted.TLabel",
            ).pack(anchor="w")
            self.transcript_text = prepare_clickable_text(
                self.transcript_frame,
                self.session.item.text,
                font=ui_common.FONT_BODY,
                on_click=self._on_transcript_word_click,
                height=3,
                width=58,
            )
            self.transcript_text.pack(anchor="w", fill=tk.X, pady=(2, 4))
            if self.session.item.meaning:
                self.meaning_label = ttk.Label(
                    self.transcript_frame,
                    text=config.ui(
                        f"Nghĩa: {self.session.item.meaning}",
                        f"Meaning: {self.session.item.meaning}",
                    ),
                    style="Muted.TLabel",
                    wraplength=480,
                )
                self.meaning_label.pack(anchor="w")

        ui_foundation.set_widget_enabled(self.continue_button, True)
        ui_foundation.set_widget_enabled(self.check_button, False)

    def _finish(self):
        if self._closed or self.session is None or self.session.completed:
            return
        try:
            self.session.finish()
        except ListeningError as error:
            self._set_status(self.status, str(error), ui_common.COLOR_WARN)
            return
        if callable(self.on_completed):
            self.on_completed()
        self._closed = True
        self.window.destroy()

    def _skip(self):
        self._closed = True
        self._load_generation += 1
        if callable(self.on_skip):
            self.on_skip()
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass

    def _resolve_unavailable(self):
        if self.session is not None:
            self.session.unavailable = True
        self._closed = True
        self._load_generation += 1
        if callable(self.on_failed):
            self.on_failed()
        try:
            if self.window.winfo_exists():
                self.window.destroy()
        except tk.TclError:
            pass

    def _leave_unlocked(self):
        self._closed = True
        self._load_generation += 1
        try:
            self.window.destroy()
        except tk.TclError:
            pass

    def _on_close_attempt(self):
        if self.guard.allows_unlocked_leave():
            self._leave_unlocked()
            return
        if self.session is not None and self.session.completed:
            self._closed = True
            self.window.destroy()
            return
        if self.session is not None and self.session.unavailable:
            self._resolve_unavailable()
            return
        if not self.required:
            if callable(self.on_skip):
                self._skip()
                return
            if callable(self.on_failed):
                self.on_failed()
            self._closed = True
            self._load_generation += 1
            self.window.destroy()
            return
        self.guard.show_info(
            config.ui("Chưa xong", "Not finished"),
            config.ui(
                "Hãy hoàn thành phần nghe trước khi đóng cửa sổ.\n\n"
                "Nếu app bị lỗi, hãy dùng nút “Thoát khẩn cấp”.",
                "Finish Listening before closing.\n\n"
                "If the app is stuck, use Emergency exit.",
            ),
        )

    def _emergency_exit(self):
        if not self.guard.confirm_emergency_exit():
            return
        self._closed = True
        self._load_generation += 1
        if callable(self.on_emergency):
            self.on_emergency()
        else:
            self.window.destroy()
