"""Voice settings. Discovery and preview stay off the Tk thread."""

from __future__ import annotations

import tkinter as tk
from typing import Optional

import customtkinter as ctk

import config
import languages
import ui_common
import ui_foundation
import voice_prefs
from ctk_keyboard import bind_activation
from listening_speech import preference_matches, resolve_saved_voice
from listening_windows_tts import (
    NORMAL_RATE,
    PREVIEW_TEXT,
    SLOW_RATE,
    WindowsVoiceInfo,
    voices_for_language,
)
from speech_player import invalidate_playback, play_async, playback_busy, refresh_voices

ctk.deactivate_automatic_dpi_awareness()
ctk.set_appearance_mode("light")


# Windows Settings language names for the cultures this app can speak.
# The second name is an extra pack of the same language, never a different language.
_SPEECH_PACKS = {
    "nl": ("Dutch (Netherlands)", ""),
    "en": ("English (United States)", "English (United Kingdom)"),
    "fr": ("French (France)", "French (Canada)"),
    "de": ("German (Germany)", ""),
    "es": ("Spanish (Spain)", "Spanish (Mexico)"),
    "it": ("Italian (Italy)", ""),
    "pt": ("Portuguese (Portugal)", "Portuguese (Brazil)"),
}


def install_guidance(language_code: str) -> str:
    """Tell the learner how to install speech for the language they selected."""
    code = str(language_code or "").strip().lower()
    primary, extra = _SPEECH_PACKS.get(code, ("", ""))
    name = config.language_name(code) if code else code
    pack = primary or name
    extra_vi = f" ({extra} cũng được)" if extra else ""
    extra_en = f" ({extra} works too)" if extra else ""
    return config.ui(
        f"Cách thêm giọng đọc {name}:\n\n"
        "1. Mở Settings (Cài đặt) của Windows, chọn Time & language, rồi Language & region.\n"
        f"2. Bấm Add a language và chọn {pack}{extra_vi}.\n"
        "3. Đánh dấu Text-to-speech, bỏ dấu ở Set as my Windows display language, rồi cài.\n"
        "4. Quay lại đây và bấm Tìm lại giọng.\n\n"
        "Windows của bạn vẫn giữ nguyên ngôn ngữ như cũ. Nếu cài xong mà chưa thấy giọng, "
        "hãy bấm dấu ... cạnh ngôn ngữ đó, chọn Language options, rồi tải mục Speech.",
        f"How to add a {name} voice:\n\n"
        "1. Open Windows Settings, then Time & language, then Language & region.\n"
        f"2. Press Add a language and choose {pack}{extra_en}.\n"
        "3. Tick Text-to-speech, untick Set as my Windows display language, then install.\n"
        "4. Come back here and press Look again.\n\n"
        "Windows itself stays in your current language. If no voice shows up, press ... next to "
        "that language, choose Language options, and download Speech.",
    )


def _short_name(voice: WindowsVoiceInfo) -> str:
    return voice.name.removeprefix("Microsoft ").removesuffix(" Desktop")


def _gender_label(gender: str) -> str:
    known = {
        "female": config.ui("giọng nữ", "female"),
        "male": config.ui("giọng nam", "male"),
    }
    return known.get(str(gender or "").strip().lower(), "")


class VoiceSettingsApp:
    def __init__(self, window: tk.Misc):
        self.window = window
        self._closed = False
        self._generation = 0
        self._preview_token = 0
        self._catalog: tuple[WindowsVoiceInfo, ...] | None = None
        self._voices: tuple[WindowsVoiceInfo, ...] = ()
        self._loading = False
        codes = [item.code for item in languages.iter_languages()]
        self._codes = codes
        active = config.active_code()
        self._language = active if active in codes else codes[0]
        window.title(config.ui("Giọng đọc", "Voices"))
        try:
            window.geometry("560x640")
            window.minsize(480, 520)
            window.configure(bg=ui_foundation.COLOR_BG)
        except tk.TclError:
            pass
        window.protocol("WM_DELETE_WINDOW", self.close)

        shell = ctk.CTkFrame(window, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        shell.pack(fill=tk.BOTH, expand=True, padx=16, pady=16)
        ctk.CTkLabel(
            shell,
            text=config.ui("Giọng đọc", "Voices"),
            font=ui_foundation.ctk_font(22, "bold"),
            text_color=ui_foundation.COLOR_TEXT,
            fg_color=ui_foundation.COLOR_BG,
        ).pack(anchor="w")
        ctk.CTkLabel(
            shell,
            text=config.ui(
                "Mỗi ngôn ngữ có thể dùng một giọng riêng. App dùng giọng có sẵn trên "
                "máy bạn.",
                "Each language can have its own voice. The app uses the voices on your "
                "PC.",
            ),
            font=ui_foundation.ctk_font(13),
            text_color=ui_foundation.COLOR_MUTED,
            fg_color=ui_foundation.COLOR_BG,
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(4, 12))

        ctk.CTkLabel(
            shell,
            text=config.ui("Ngôn ngữ", "Language"),
            font=ui_foundation.ctk_font(12, "bold"),
            text_color=ui_foundation.COLOR_TEXT,
            fg_color=ui_foundation.COLOR_BG,
        ).pack(anchor="w")
        self.language_menu = ctk.CTkOptionMenu(
            shell,
            values=[config.language_name(code) for code in codes],
            command=self._on_language,
            height=38,
            corner_radius=10,
            fg_color=ui_foundation.COLOR_SOFT,
            button_color=ui_foundation.COLOR_SOFT,
            button_hover_color=ui_foundation.COLOR_SOFT_HOVER,
            text_color=ui_foundation.COLOR_TEXT,
            dropdown_fg_color=ui_foundation.COLOR_CARD,
            dropdown_text_color=ui_foundation.COLOR_TEXT,
            dropdown_hover_color=ui_foundation.COLOR_SOFT,
            font=ui_foundation.ctk_font(13),
            dropdown_font=ui_foundation.ctk_font(13),
        )
        self.language_menu.set(config.language_name(self._language))
        self.language_menu.pack(fill=tk.X, pady=(4, 10))

        ctk.CTkLabel(
            shell,
            text=config.ui("Giọng", "Voice"),
            font=ui_foundation.ctk_font(12, "bold"),
            text_color=ui_foundation.COLOR_TEXT,
            fg_color=ui_foundation.COLOR_BG,
        ).pack(anchor="w")
        self.voice_menu = ctk.CTkOptionMenu(
            shell,
            values=[config.ui("Đang tìm giọng…", "Looking for voices…")],
            command=self._on_voice,
            height=38,
            corner_radius=10,
            fg_color=ui_foundation.COLOR_SOFT,
            button_color=ui_foundation.COLOR_SOFT,
            button_hover_color=ui_foundation.COLOR_SOFT_HOVER,
            text_color=ui_foundation.COLOR_TEXT,
            dropdown_fg_color=ui_foundation.COLOR_CARD,
            dropdown_text_color=ui_foundation.COLOR_TEXT,
            dropdown_hover_color=ui_foundation.COLOR_SOFT,
            font=ui_foundation.ctk_font(13),
            dropdown_font=ui_foundation.ctk_font(13),
        )
        self.voice_menu.pack(fill=tk.X, pady=(4, 8))
        self.detail = ctk.CTkLabel(
            shell,
            text="",
            font=ui_foundation.ctk_font(12),
            text_color=ui_foundation.COLOR_MUTED,
            fg_color=ui_foundation.COLOR_BG,
            wraplength=500,
            justify="left",
        )
        self.detail.pack(anchor="w", pady=(0, 8))
        self.guidance = ctk.CTkTextbox(
            shell,
            height=230,
            corner_radius=14,
            border_width=1,
            border_color=ui_foundation.COLOR_BORDER,
            font=ui_foundation.ctk_font(12),
            fg_color=ui_foundation.COLOR_CARD,
            text_color=ui_foundation.COLOR_TEXT,
            wrap="word",
        )
        self.guidance.insert("1.0", "")
        self.guidance.configure(state="disabled")

        row = ctk.CTkFrame(shell, fg_color=ui_foundation.COLOR_BG, corner_radius=0)
        row.pack(fill=tk.X, pady=(4, 0))
        self.normal_button = self._button(row, config.ui("Nghe thử", "Listen"), lambda: self._preview(NORMAL_RATE))
        self.slow_button = self._button(row, config.ui("Nghe chậm", "Preview slow"), lambda: self._preview(SLOW_RATE))
        self.refresh_button = self._button(row, config.ui("Tìm lại giọng", "Look again"), self._refresh)
        self.normal_button.pack(side=tk.LEFT, padx=(0, 8))
        self.slow_button.pack(side=tk.LEFT, padx=(0, 8))
        self.refresh_button.pack(side=tk.LEFT)
        self.status = ctk.CTkLabel(
            shell,
            text="",
            font=ui_foundation.ctk_font(12),
            text_color=ui_foundation.COLOR_TEXT,
            fg_color=ui_foundation.COLOR_BG,
            wraplength=500,
            justify="left",
        )
        self.status.pack(anchor="w", pady=(12, 0))
        self._refresh()

    def _button(self, parent, text, command):
        button = ctk.CTkButton(
            parent,
            text=text,
            command=command,
            height=36,
            corner_radius=10,
            fg_color=ui_foundation.COLOR_SOFT,
            hover_color=ui_foundation.COLOR_SOFT_HOVER,
            text_color=ui_foundation.COLOR_TEXT,
            font=ui_foundation.ctk_font(13, "bold"),
        )
        bind_activation(button)
        return button

    def close(self):
        self._closed = True
        self._generation += 1
        invalidate_playback()
        try:
            self.window.destroy()
        except tk.TclError:
            pass

    def _on_language(self, label: str):
        for code in self._codes:
            if config.language_name(code) == label:
                self._language = code
                break
        self._preview_token += 1
        self.status.configure(text="")
        if self._catalog is None:
            self._refresh()
            return
        self._render_catalog()
        if playback_busy():
            self._set_preview_enabled(False)
            self._arm_playback_watch()

    def _on_voice(self, label: str):
        voice = self._voice_by_label(label)
        if voice is None:
            return
        voice_prefs.set_selected_voice_name(self._language, voice.token())
        self._preview_token += 1
        self._show_voice(voice)
        if playback_busy():
            self._set_preview_enabled(False)
            self._arm_playback_watch()

    def _voice_by_label(self, label: str) -> Optional[WindowsVoiceInfo]:
        for voice in self._voices:
            if self._voice_label(voice) == label:
                return voice
        return None

    def _voice_label(self, voice: WindowsVoiceInfo) -> str:
        """Name first, plus what tells two voices apart. No engine names."""
        name = _short_name(voice)
        gender = _gender_label(voice.gender)
        label = f"{name} · {gender}" if gender else name
        twins = [
            item
            for item in self._voices
            if item is not voice
            and _short_name(item) == name
        ]
        # The menu maps labels back to voices, so two equal labels are not allowed.
        if twins:
            label = f"{label} · {voice.culture}"
            if any(item.culture == voice.culture for item in twins):
                label = f"{label} · {self._voices.index(voice) + 1}"
        return label

    def _refresh(self):
        if self._loading:
            return
        self._loading = True
        self._generation += 1
        self._preview_token += 1
        generation = self._generation
        self.status.configure(text=config.ui("Đang tìm giọng trên máy…", "Looking up voices on this PC…"))
        self._set_enabled(False)

        def work():
            return refresh_voices()

        def deliver(voices):
            self._loading = False
            if self._closed or generation != self._generation:
                return
            self._catalog = tuple(voices)
            self._render_catalog()

        def failed(error):
            self._loading = False
            if self._closed or generation != self._generation:
                return
            # Leave the catalog unknown so the next refresh discovers again.
            # Do not call voices_for() here: that would run PowerShell on the Tk thread.
            self._catalog = None
            self._voices = ()
            self._show_missing()
            self.status.configure(text=str(error))

        ui_common.run_async(self.window, work, deliver, failed)

    def _render_catalog(self):
        self._voices = tuple(voices_for_language(self._language, self._catalog or ()))
        self._set_enabled(True)
        if not self._voices:
            self._show_missing()
            self.status.configure(text="")
            return
        labels = [self._voice_label(voice) for voice in self._voices]
        self.voice_menu.configure(values=labels)
        saved = voice_prefs.selected_voice_name(self._language)
        chosen = resolve_saved_voice(self._language, self._voices, saved)
        if chosen is None:
            self._show_missing()
            self.status.configure(text="")
            return
        if saved and not preference_matches(chosen, saved):
            voice_prefs.set_selected_voice_name(self._language, chosen.token())
        self.voice_menu.set(self._voice_label(chosen))
        self._show_voice(chosen)
        self._set_guidance("")
        self._set_preview_enabled(not playback_busy())
        if playback_busy():
            self._arm_playback_watch()
        self.status.configure(text="")

    def _show_missing(self):
        missing = config.ui("Chưa có giọng", "No voice installed")
        self.voice_menu.configure(values=[missing])
        self.voice_menu.set(missing)
        self.voice_menu.configure(state="disabled")
        self.detail.configure(
            text=config.ui(
                "Máy này chưa có giọng đọc cho ngôn ngữ này.",
                "This PC has no voice for this language yet.",
            )
        )
        self._set_guidance(install_guidance(self._language))
        self._set_preview_enabled(False)
        self.language_menu.configure(state="normal")
        self.refresh_button.configure(state="normal")

    def _show_voice(self, voice: WindowsVoiceInfo):
        self.detail.configure(
            text=config.ui(
                "Bấm Nghe thử để xem giọng này có hợp với bạn không.",
                "Press Listen to hear whether this voice suits you.",
            )
        )

    def _set_guidance(self, text: str):
        self.guidance.configure(state="normal")
        self.guidance.delete("1.0", "end")
        if text:
            self.guidance.insert("1.0", text)
            self.guidance.pack(fill=tk.X, pady=(0, 8), after=self.detail)
        else:
            self.guidance.pack_forget()
        self.guidance.configure(state="disabled")

    def _set_enabled(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        for button in (self.refresh_button, self.language_menu, self.voice_menu):
            button.configure(state=state)
        if not enabled:
            self._set_preview_enabled(False)

    def _set_preview_enabled(self, enabled: bool):
        state = "normal" if enabled and self._voices and not self._loading else "disabled"
        self.normal_button.configure(state=state)
        self.slow_button.configure(state=state)

    def _preview(self, rate: int):
        if self._closed or self._loading or not self._voices:
            return
        voice = self._voice_by_label(self.voice_menu.get())
        if voice is None:
            return
        sample = PREVIEW_TEXT.get(self._language)
        if not sample:
            return
        language = self._language
        self._preview_token += 1
        token = self._preview_token
        voice_name = voice.token()

        def scope() -> bool:
            return (
                not self._closed
                and token == self._preview_token
                and language == self._language
                and not self._loading
            )

        started = play_async(
            self.window,
            text=sample,
            language_code=language,
            rate=rate,
            voice_name=voice_name,
            scope=scope,
            on_done=lambda: self._preview_done(token, language, ""),
            on_error=lambda error, code=language: self._preview_done(token, code, str(error)),
            on_settled=self._preview_settled,
        )
        if not started:
            self.status.configure(text=config.ui("Đang phát một đoạn khác.", "Another clip is still playing."))
            self._set_preview_enabled(False)
            self._arm_playback_watch()
            return
        self.status.configure(text=config.ui("Đang phát…", "Playing…"))
        self._set_preview_enabled(False)

    def _preview_done(self, token: int, language: str, error: str):
        if self._closed or token != self._preview_token or language != self._language or self._loading:
            return
        self.status.configure(text=error)

    def _arm_playback_watch(self):
        """Re-enable preview after another window releases the shared slot."""
        self._watch_token = getattr(self, "_watch_token", 0) + 1
        token = self._watch_token

        def tick():
            if self._closed or token != getattr(self, "_watch_token", None):
                return
            if self._loading:
                return
            if playback_busy():
                try:
                    self.window.after(200, tick)
                except tk.TclError:
                    pass
                return
            busy = config.ui("Đang phát một đoạn khác.", "Another clip is still playing.")
            try:
                if self.status.cget("text") == busy:
                    self.status.configure(text="")
            except tk.TclError:
                return
            self._set_preview_enabled(True)

        try:
            self.window.after(200, tick)
        except tk.TclError:
            pass

    def _preview_settled(self):
        if self._closed or self._loading:
            return
        if playback_busy():
            self._set_preview_enabled(False)
            return
        playing = config.ui("Đang phát…", "Playing…")
        if self.status.cget("text") == playing:
            self.status.configure(text="")
        self._set_preview_enabled(True)


def open_voice_settings(parent: tk.Misc) -> tk.Toplevel:
    window = tk.Toplevel(parent)
    window.transient(parent)
    VoiceSettingsApp(window)
    return window
