"""Asks once whether the fox may come. Only the "yes" button turns it on."""

from __future__ import annotations

import tkinter as tk

import config
import fox_reminder
import fox_window
import ui_foundation


def show(root: tk.Tk) -> tk.Toplevel:
    """Open the question. Closing it without a button decides nothing."""
    title = config.ui(
        "Bạn có muốn cáo đồng hành cùng mình không?", "Would you like the fox to keep you company?"
    )
    dialog = tk.Toplevel(root)
    dialog.withdraw()
    dialog.title(title)
    dialog.resizable(False, False)
    if root.winfo_viewable():
        dialog.transient(root)
    frame = ui_foundation.ctk_dialog_body(dialog)

    picture = fox_window.cycling_fox(dialog, 5)
    fox = tk.Label(frame, image=picture, bg=ui_foundation.COLOR_BG, bd=0)
    fox.image = picture  # Tk drops an image nobody references
    fox.pack(pady=(0, 10))
    ui_foundation.ctk_label(frame, title, size=18, weight="bold", wraplength=440).pack(anchor="w")
    for vi, en in (
        (
            "Thỉnh thoảng, cáo sẽ đạp xe ngang màn hình và mang theo một từ vựng bạn đã lưu, "
            "giúp bạn ôn tập ngay cả khi đang làm việc khác.",
            "Now and then, the fox cycles across your screen with a word you have saved, so you "
            "can review even while you are doing something else.",
        ),
        (
            "Khi bật tính năng này, ứng dụng sẽ tiếp tục chạy ở khay hệ thống sau khi bạn đóng "
            "cửa sổ.",
            "While this is on, the app keeps running in the system tray after you close the "
            "window.",
        ),
    ):
        ui_foundation.ctk_label(frame, config.ui(vi, en), size=13, muted=True, wraplength=440).pack(
            anchor="w", pady=(8, 0)
        )
    problem = ui_foundation.ctk_label(
        frame, "", size=12, color=ui_foundation.COLOR_ERROR_TEXT, wraplength=440
    )

    def answer(enabled: bool) -> None:
        try:
            fox_reminder.set_enabled(enabled)
        except OSError:
            problem.configure(text=fox_reminder.not_saved_text())
            problem.pack(anchor="w", pady=(10, 0))
            return
        dialog.destroy()

    # Neither button has the keyboard, so Enter chooses nothing.
    ui_foundation.ctk_secondary_button(
        frame, config.ui("Để sau", "Maybe later"), lambda: answer(False), height=42
    ).pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
    ui_foundation.ctk_primary_button(
        frame,
        config.ui("Bật cáo nhắc từ", "Turn on fox reminders"),
        lambda: answer(True),
        height=42,
    ).pack(side=tk.BOTTOM, fill=tk.X, pady=(18, 0))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())

    dialog.update_idletasks()
    left = (dialog.winfo_screenwidth() - dialog.winfo_reqwidth()) // 2
    top = max(0, (dialog.winfo_screenheight() - dialog.winfo_reqheight()) // 3)
    dialog.geometry(f"+{left}+{top}")
    dialog.deiconify()
    dialog.lift()
    return dialog
