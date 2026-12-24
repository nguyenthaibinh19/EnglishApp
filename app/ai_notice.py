"""Says which text an AI wrote, and lets the learner report it (ADR-032).

Every place that shows AI text calls ``add_row``. A report is a normal email that the
learner sees and sends from their own email program: the app itself sends nothing.
"""

from __future__ import annotations

import json
import os
import tkinter as tk
from datetime import datetime, timezone
from urllib.parse import quote

import brand
import config
import ui_common
import ui_foundation

# The public support and privacy contact of langstudyguard.com.
REPORT_ADDRESS = "mrbin12192003@gmail.com"
PRIVACY_URL = "https://langstudyguard.com/privacy"

SAVED_FILE = "ai_reports.json"
_MAX_SAVED = 20
_MAX_LINK = 1900  # Windows cuts longer mail links

READING, LISTENING, SENTENCE, WORD = "reading", "listening", "sentence", "word"


def _categories() -> tuple[tuple[str, str], ...]:
    return (
        ("offensive", config.ui("Xúc phạm hoặc thù ghét", "Offensive or hateful")),
        ("sexual", config.ui("Nội dung tình dục", "Sexual content")),
        ("dangerous", config.ui("Bạo lực hoặc nguy hiểm", "Violent or dangerous")),
        ("wrong", config.ui("Sai kiến thức ngôn ngữ", "Wrong language help")),
        ("other", config.ui("Lý do khác", "Something else")),
    )


# ---------- the row under AI text ----------


def add_row(parent: tk.Misc, what: str, get_text, **pack):
    """``get_text`` is called when the learner presses Report. Returns the row."""
    ctk = ui_foundation.init_ctk()
    row = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
    ui_foundation.ctk_label(
        row,
        config.ui("AI viết phần này, có thể sai.", "Written by AI. It can be wrong."),
        size=11,
        muted=True,
    ).pack(side=tk.LEFT)
    report_button(row, what, get_text).pack(side=tk.LEFT, padx=(6, 0))
    row.pack(**{"anchor": "w", **pack})
    return row


def report_button(parent: tk.Misc, what: str, get_text):
    return ui_foundation.ctk_text_button(
        parent,
        config.ui("Báo cáo nội dung AI", "Report AI content"),
        lambda: open_report(parent, what, str(get_text() or "").strip()),
        font_size=11,
    )


# ---------- the report ----------


def report_text(what: str, category: str, note: str, text: str) -> str:
    """Everything in a report. No account name, device or study history."""
    lines = [
        f"Type: {what}",
        f"Problem: {category}",
        f"Study language: {config.active_code()}",
        f"App version: {config.environment_identity().version}",
        f"Date (UTC): {datetime.now(timezone.utc):%Y-%m-%d %H:%M}",
    ]
    if note.strip():
        lines += ["", "Note:", note.strip()]
    return "\n".join([*lines, "", "AI text:", text])


def mail_link(report: str) -> tuple[str, bool]:
    """``(link, whole report is in it)``."""
    start = f"mailto:{REPORT_ADDRESS}?subject={quote(brand.NAME + ' AI report')}&body="
    link = start + quote(report.replace("\n", "\r\n"))
    if len(link) <= _MAX_LINK:
        return link, True
    paste = config.ui(
        "Hãy dán báo cáo vào đây (Ctrl+V).", "Please paste the report here (Ctrl+V)."
    )
    return start + quote(paste), False


def _copy(window: tk.Misc, report: str) -> None:
    window.clipboard_clear()
    window.clipboard_append(report)
    window.update_idletasks()


def _locked_guard(widget: tk.Misc):
    """The guard of the locked page behind ``widget``, or None."""
    while widget is not None:
        guard = getattr(widget, "_screen_guard", None)
        if guard is not None:
            return guard if guard.locks_the_user() else None
        widget = getattr(widget, "master", None)
    return None


def open_report(parent: tk.Misc, what: str, text: str) -> None:
    guard = _locked_guard(parent)
    if guard is None:
        _dialog(parent, what, text, locked=False)
        return
    with guard.enforcement_paused():
        _dialog(parent, what, text, locked=True)


def _dialog(parent: tk.Misc, what: str, text: str, *, locked: bool) -> None:
    title = config.ui("Báo cáo nội dung AI", "Report AI content")
    dialog = ui_common.open_owned_popup(
        parent.winfo_toplevel(), title=title, modal=False, topmost=locked
    )
    body = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(body, title, size=18, weight="bold").pack(anchor="w")

    names = dict(_categories())
    category = tk.StringVar(value=next(iter(names.values())))
    ui_foundation.ctk_label(
        body, config.ui("Có vấn đề gì?", "What is the problem?"), size=12, weight="bold"
    ).pack(anchor="w", pady=(12, 4))
    ui_foundation.ctk_option_menu(
        body, variable=category, values=tuple(names.values()), command=None, width=300
    ).pack(anchor="w")

    note = tk.StringVar()
    ui_foundation.ctk_label(
        body, config.ui("Ghi chú (không bắt buộc)", "Note (optional)"), size=12, weight="bold"
    ).pack(anchor="w", pady=(12, 4))
    ui_foundation.ctk_entry(body, textvariable=note, width=420, height=38).pack(fill=tk.X)

    ui_foundation.ctk_label(
        body, config.ui("Báo cáo gồm đúng phần này", "The report contains exactly this"),
        size=12, weight="bold",
    ).pack(anchor="w", pady=(12, 4))
    ctk = ui_foundation.init_ctk()
    preview = ctk.CTkTextbox(
        body, height=170, width=420, corner_radius=10, border_width=1,
        border_color=ui_foundation.COLOR_BORDER, fg_color=ui_foundation.COLOR_FIELD,
        text_color=ui_foundation.COLOR_TEXT, font=ui_foundation.ctk_font(12), wrap="word",
        state="disabled",
    )
    preview.pack(fill=tk.X)
    status = ui_foundation.ctk_label(body, "", size=12, muted=True, wraplength=420)

    def report() -> str:
        chosen = next(key for key, name in names.items() if name == category.get())
        return report_text(what, chosen, note.get(), text)

    def refresh(*_):
        ui_common.set_text(preview, report())

    category.trace_add("write", refresh)
    note.trace_add("write", refresh)
    refresh()

    def later():
        try:
            save_for_later(report())
        except OSError:
            say(config.ui("Chưa lưu được báo cáo.", "The report could not be saved."))
            return
        dialog.destroy()

    def say(message: str):
        status.configure(text=message)

    def copy():
        _copy(dialog, report())
        say(
            config.ui(
                f"Đã chép. Hãy dán vào email gửi {REPORT_ADDRESS}.",
                f"Copied. Paste it into an email to {REPORT_ADDRESS}.",
            )
        )

    if locked:
        status.configure(
            text=config.ui(
                "Màn hình đang khóa để học. App giữ báo cáo này trên máy. "
                "Khi học xong, gửi trong Cài đặt, mục AI và quyền riêng tư.",
                "The screen is locked for study. The app keeps this report on this PC. "
                "After studying, send it from Settings, under AI and privacy.",
            )
        )
        main_button = (config.ui("Lưu báo cáo", "Save the report"), later)
    else:
        status.configure(
            text=config.ui(
                "Nút dưới mở email của bạn với báo cáo này. Chỉ khi bạn bấm gửi, "
                f"báo cáo mới đến {REPORT_ADDRESS}, kèm địa chỉ email của bạn.",
                "The button below opens your email with this report. Only when you press "
                f"send does it go to {REPORT_ADDRESS}, with your email address.",
            )
        )
        main_button = (
            config.ui("Mở email", "Open my email"),
            lambda: send(dialog, report(), say),
        )
    status.pack(anchor="w", pady=(10, 0))
    ui_foundation.ctk_dialog_buttons(
        body, *main_button, config.ui("Đóng", "Close"), dialog.destroy
    )
    if not locked:
        ui_foundation.ctk_text_button(
            body, config.ui("Chép báo cáo", "Copy the report"), copy
        ).pack(pady=(8, 0))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    dialog.grab_set()
    dialog.wait_window()


def send(window: tk.Misc, report: str, say) -> bool:
    """Open the learner's own email program. True when Windows accepted it."""
    link, whole = mail_link(report)
    if not whole:
        _copy(window, report)
    try:
        os.startfile(link)
    except OSError:
        _copy(window, report)
        say(
            config.ui(
                "Máy này chưa có ứng dụng email. Báo cáo đã được chép, "
                f"hãy dán vào email gửi {REPORT_ADDRESS}.",
                "This PC has no email app set up. The report is copied, "
                f"paste it into an email to {REPORT_ADDRESS}.",
            )
        )
        return False
    if not whole:
        say(
            config.ui(
                "Báo cáo dài nên đã được chép. Hãy dán vào email bằng Ctrl+V.",
                "The report is long, so it is copied. Paste it into the email with Ctrl+V.",
            )
        )
    return True


# ---------- reports made while the screen was locked ----------


def _saved_path() -> str:
    return os.path.join(config.data_dir(), SAVED_FILE)


def saved_reports() -> list[str]:
    try:
        with open(_saved_path(), encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return []
    return [report for report in found if isinstance(report, str)] if isinstance(found, list) else []


def _write_saved(reports: list[str]) -> None:
    path = _saved_path()
    if not reports:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(reports, handle, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def save_for_later(report: str) -> None:
    _write_saved([*saved_reports(), report][-_MAX_SAVED:])


# ---------- Settings ----------


def open_privacy_policy() -> None:
    try:
        os.startfile(PRIVACY_URL)
    except OSError:
        pass


def add_settings(parent: tk.Misc) -> None:
    ui_foundation.ctk_label(
        parent,
        config.ui(
            "AI viết bài đọc, bài nghe, phần sửa câu và gợi ý từ. AI có thể sai. "
            "Để làm việc đó, từ hoặc câu của bạn được gửi qua langstudyguard.com đến OpenAI. "
            "Tên, email và mật khẩu của bạn không được gửi đến OpenAI.",
            "AI writes readings, listening exercises, sentence corrections and word "
            "suggestions. It can be wrong. For this, your words or sentence go through "
            "langstudyguard.com to OpenAI. Your name, email and password are not sent to OpenAI.",
        ),
        size=11,
        muted=True,
        wraplength=420,
    ).pack(anchor="w", pady=(0, 10))
    ui_foundation.ctk_secondary_button(
        parent,
        config.ui("Chính sách quyền riêng tư", "Privacy Policy"),
        open_privacy_policy,
        height=34,
        font_size=12,
    ).pack(anchor="w")
    if not saved_reports():
        return
    box = ui_foundation.init_ctk().CTkFrame(parent, fg_color="transparent", corner_radius=0)
    box.pack(fill=tk.X, pady=(12, 0))
    count = ui_foundation.ctk_label(box, "", size=12, wraplength=420)
    count.pack(anchor="w", pady=(0, 6))
    status = ui_foundation.ctk_label(box, "", size=11, muted=True, wraplength=420)

    def show():
        left = len(saved_reports())
        if not left:
            box.pack_forget()
            return
        count.configure(
            text=config.ui(
                f"Báo cáo AI chưa gửi: {left}", f"AI reports not sent yet: {left}"
            )
        )

    def drop_first():
        try:
            _write_saved(saved_reports()[1:])
        except OSError:
            pass
        show()

    def send_first():
        # Opening the email is not sending it, so the learner removes the report.
        send(box, saved_reports()[0], lambda message: status.configure(text=message))

    buttons = ui_foundation.init_ctk().CTkFrame(box, fg_color="transparent", corner_radius=0)
    buttons.pack(anchor="w")
    ui_foundation.ctk_secondary_button(
        buttons, config.ui("Mở email cho báo cáo đầu", "Open email for the first one"),
        send_first, height=34, font_size=12,
    ).pack(side=tk.LEFT)
    ui_foundation.ctk_text_button(
        buttons, config.ui("Xóa báo cáo đó", "Remove that one"), drop_first
    ).pack(side=tk.LEFT, padx=(8, 0))
    status.pack(anchor="w", pady=(6, 0))
    show()
