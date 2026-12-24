"""The question and the setting for starting with Windows, Microsoft Store app only."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

import brand
import config
import emergency_enroll
import store_startup
import ui_common
import ui_foundation


def offer_at_start(parent: tk.Misc) -> None:
    """Ask once. Closing the question decides nothing: the next start asks again."""
    if not store_startup.question_open():
        return
    title = config.ui("Mở app cùng Windows?", "Open the app when Windows starts?")
    choice = emergency_enroll.choose(
        parent,
        title,
        config.ui(
            "Nếu bật, app tự mở mỗi khi bạn đăng nhập Windows để nhắc bạn học. "
            "Bạn đổi lại lúc nào cũng được trong Cài đặt của app hoặc của Windows.",
            "If you turn this on, the app opens each time you sign in to Windows, to remind you "
            "to study. You can change this at any time in the app's Settings or in Windows.",
        ),
        (
            ("on", config.ui("Mở cùng Windows", "Open with Windows"), ""),
            ("off", config.ui("Không, tôi tự mở", "No, I will open it myself"), ""),
        ),
    )
    if not choice:
        return
    try:
        store_startup.note_answer()
    except OSError:
        _not_changed(parent)
        return
    if choice == "on":

        def done(state: str):
            if state not in store_startup.ON:
                _not_changed(parent)

        # Later: a worker can only answer while the main loop runs.
        parent.after(
            200,
            lambda: ui_common.run_async(
                parent,
                lambda: store_startup.set_enabled(True),
                done,
                lambda _error: _not_changed(parent),
            ),
        )


def _not_changed(parent: tk.Misc) -> None:
    try:
        messagebox.showinfo(
            brand.NAME,
            config.ui(
                "Windows chưa bật được việc này. Bạn có thể thử lại trong Cài đặt.",
                "Windows did not turn this on. You can try again in Settings.",
            ),
            parent=parent,
        )
    except tk.TclError:
        pass


def add_setting(parent: tk.Misc) -> None:
    """The box shows what Windows says, never what the app would like."""
    wanted = tk.BooleanVar(value=False)
    box = ui_foundation.ctk_checkbox(
        parent,
        config.ui("Mở app khi đăng nhập Windows", "Open the app when you sign in to Windows"),
        variable=wanted,
        command=lambda: ask(lambda value=wanted.get(): store_startup.set_enabled(value)),
    )
    box.pack(anchor="w")
    note = ui_foundation.ctk_label(parent, "", size=11, muted=True, wraplength=420)
    note.pack(anchor="w", pady=(6, 0))
    windows_settings = ui_foundation.ctk_secondary_button(
        parent,
        config.ui("Mở Cài đặt Windows", "Open Windows Settings"),
        lambda: os.startfile("ms-settings:startupapps"),
        height=34,
        font_size=12,
    )

    def ask(work):
        box.configure(state="disabled")
        ui_common.run_async(box, work, show, lambda _error: show(""))

    def show(state: str):
        wanted.set(state in store_startup.ON)
        changeable = bool(state) and state not in store_startup.BY_POLICY
        box.configure(state="normal" if changeable else "disabled")
        if not state:
            text = config.ui(
                "App chưa hỏi được Windows. Hãy mở lại Cài đặt để thử lại.",
                "The app could not ask Windows. Open Settings again to retry.",
            )
        elif state == store_startup.OFF_IN_WINDOWS:
            text = config.ui(
                "Bạn đã tắt việc này trong Windows, nên chỉ bật lại được ở đó.",
                "You turned this off in Windows, so it can only be turned on again there.",
            )
        elif state in store_startup.BY_POLICY:
            text = config.ui(
                "Người quản lý máy này quyết định việc này.",
                "The administrator of this PC decides this.",
            )
        elif state in store_startup.ON:
            text = config.ui(
                "App tự mở mỗi khi bạn đăng nhập Windows.",
                "The app opens each time you sign in to Windows.",
            )
        else:
            text = config.ui(
                "App chỉ mở khi bạn tự mở.", "The app opens only when you open it."
            )
        note.configure(text=text)
        if state == store_startup.OFF_IN_WINDOWS:
            windows_settings.pack(anchor="w", pady=(10, 0))
        else:
            windows_settings.pack_forget()

    ask(store_startup.state)
