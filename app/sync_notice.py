"""Tells the learner what an account syncs, before anything is sent (ADR-035).

The sign-in form shows the text above its button. A session that was saved earlier, for
example before an update, is asked to read it once: until then
``account_sync_bootstrap`` starts no sync. The learner can also put it off. Nothing is
lost then, because new work waits in the account's own database on this PC.

A window belongs to the sign-in it was opened for (``account_session.session_stamp``).
When the account has changed meanwhile, Continue and Sign out do nothing.

This is information, not consent, so it has no checkbox and there is no sync switch.
"""

from __future__ import annotations

import tkinter as tk
import webbrowser

import config
import street_scene
import ui_common
import ui_foundation

# Raise this when the text changes in a way that every learner has to read again.
VERSION = 1

# The sentence on online translation is true only with the permission check of PR #73
# (decision D3). Do not release this text without it.

PRIVACY_URL = "https://langstudyguard.com/privacy"
_SEEN_KEY = "sync_notice_seen"  # settings.json: {account id: version that was read}

_VI = (
    "Khi bạn đăng nhập ứng dụng Windows bằng tài khoản có quyền đồng bộ, ứng dụng tự động "
    "đồng bộ từ vựng, ghi chú, tiến độ, tùy chọn học và lịch sử làm bài từ vựng, kể cả "
    "nguyên văn câu trả lời đúng và sai. Nhờ vậy bạn có thể xem lại lỗi trên máy khác. "
    "Dữ liệu đang chờ có thể được gửi khi có mạng trở lại. Để học trên máy mà không đồng bộ "
    "tài khoản, hãy dùng chế độ Khách. Dịch trực tuyến hoạt động độc lập với Đồng bộ. Nội "
    "dung chỉ được gửi đến nhà cung cấp dịch khi dịch vụ khả dụng và bạn đã cho phép trên "
    "thiết bị này. Tránh nhập thông tin cá nhân hoặc nhạy cảm."
)
_EN = (
    "When you sign in to the Windows app with sync access, your vocabulary, notes, progress, "
    "study preferences and vocabulary attempt history sync automatically, including your "
    "exact right and wrong answers. This lets you review mistakes on another device. Pending "
    "changes can upload when you reconnect. Use Guest to study locally without account sync. "
    "Online translation works independently of sync. Text is sent to the translation provider "
    "only when the service is available and you have given permission on this device. Avoid "
    "entering personal or sensitive information."
)

CONTINUE, LATER, GUEST = "continue", "later", "guest"
OUTDATED = "outdated"  # the account changed while the window was open


def text() -> str:
    return config.ui(_VI, _EN)


# ---------- who has read it ----------


def due(user_id: int = None) -> bool:
    """This account has not seen the current text on this PC, so nothing may be sent."""
    user_id = config.account_user_id() if user_id is None else int(user_id)
    if user_id < 1:
        return False  # guest: there is no account to sync
    seen = config._read_settings().get(_SEEN_KEY)
    version = seen.get(str(user_id)) if isinstance(seen, dict) else None
    # type(): JSON true is an int for isinstance, and equals 1.
    return not (type(version) is int and version >= VERSION)


def mark_seen(user_id: int) -> None:
    if not due(user_id):
        return  # guest, or read already, perhaps in a newer version of the app
    try:
        with config.edit_readable_settings() as payload:
            seen = payload.get(_SEEN_KEY)
            seen = dict(seen) if isinstance(seen, dict) else {}
            seen[str(int(user_id))] = VERSION
            payload[_SEEN_KEY] = seen
    except OSError:
        pass  # not saved, so the text comes again and sync still waits


# ---------- drawing ----------


def add_policy_link(parent: tk.Misc, *, locked: bool = False, **pack) -> None:
    """A link, or only the address while the screen is locked for study."""
    label = config.ui("Chính sách quyền riêng tư", "Privacy Policy")
    if locked:
        widget = ui_foundation.ctk_label(
            parent, f"{label}: {PRIVACY_URL.removeprefix('https://')}", size=12, muted=True
        )
    else:
        widget = ui_foundation.ctk_text_button(parent, label, open_privacy_policy)
    widget.pack(**pack)


def open_privacy_policy() -> None:
    webbrowser.open(PRIVACY_URL)


def _page(parent: tk.Misc, finish, *, waiting: bool) -> None:
    """The text with its buttons. ``finish`` gets CONTINUE, LATER or GUEST."""
    ui_foundation.ctk_label(
        parent,
        config.ui("Dữ liệu học được đồng bộ thế nào", "How your study data syncs"),
        size=18,
        weight="bold",
        wraplength=420,
    ).pack(anchor="w")
    ui_foundation.ctk_label(parent, text(), size=13, wraplength=420).pack(
        anchor="w", pady=(10, 0)
    )
    add_policy_link(parent, anchor="w", pady=(6, 0))
    if not waiting:
        ui_foundation.ctk_primary_button(
            parent, config.ui("Đóng", "Close"), lambda: finish(LATER), height=38, width=120
        ).pack(anchor="e", pady=(14, 0))
        return
    ui_foundation.ctk_label(
        parent,
        config.ui(
            "Đồng bộ đang chờ bạn đọc thông báo này. Nếu bạn chọn Để sau, bài học vẫn lưu "
            "trên máy này và app sẽ nhắc lại ở lần mở sau.",
            "Sync is waiting for you to read this. If you choose Not now, your work stays on "
            "this PC and the app shows this again next time.",
        ),
        size=12,
        muted=True,
        wraplength=420,
    ).pack(anchor="w", pady=(8, 0))
    ui_foundation.ctk_dialog_buttons(
        parent,
        config.ui("Tiếp tục", "Continue"),
        lambda: finish(CONTINUE),
        config.ui("Để sau", "Not now"),
        lambda: finish(LATER),
    )
    ui_foundation.ctk_text_button(
        parent,
        config.ui("Đăng xuất và dùng chế độ Khách", "Sign out and use Guest"),
        lambda: finish(GUEST),
    ).pack(anchor="e", pady=(6, 0))


# ---------- a session that was saved earlier ----------


def _apply(choice: str, parent: tk.Misc, opened_for: tuple) -> str | None:
    """Carry out a choice for the sign-in that the window was opened for.

    Returns the choice, OUTDATED when another sign-in is active now, or None when the
    learner went back to the text.
    """
    import account_session

    def outdated() -> bool:
        return account_session.session_stamp() != opened_for

    if choice == CONTINUE:
        # No sign-in can be saved between the comparison and the note.
        with config._settings_access():
            if outdated():
                return OUTDATED
            mark_seen(opened_for[1])
        # Not under the lock: starting waits for the previous sync worker.
        if outdated():
            return OUTDATED
        account_session.start_sync_engine()
    elif choice == GUEST:
        if outdated():
            return OUTDATED
        agreed = account_session.confirm_leave_account(parent)
        if outdated():
            return OUTDATED
        if not agreed:
            return None
        account_session.logout_session()
    return choice


def show_at_start(root: tk.Tk) -> None:
    """Before the first screen, on the app's own window. Closing it means Not now.

    After an account change it comes again for the account that is signed in now.
    """
    import account_session

    while account_session.is_signed_in() and due():
        if _show_once(root) != OUTDATED:
            return


def _show_once(root: tk.Tk) -> str:
    import account_session

    opened_for = account_session.session_stamp()
    result = {"choice": LATER}
    ui_common.reset_window(root)
    root.title(ui_foundation.window_title(config.environment_identity()))
    root.resizable(False, False)
    root.withdraw()
    shell = ui_foundation.ctk_shell(root, padx=22, pady=20)
    card = ui_foundation.ctk_card(shell)
    card.pack(fill=tk.X)
    street_scene.pack_street(shell.master, content=1000, low=176, high=176)
    body = ui_foundation.init_ctk().CTkFrame(card, fg_color="transparent", corner_radius=0)
    body.pack(fill=tk.BOTH, expand=True, padx=22, pady=20)

    def finish(choice: str) -> None:
        applied = _apply(choice, root, opened_for)
        if applied is not None:
            result["choice"] = applied
            root.quit()

    _page(body, finish, waiting=True)
    ui_common.center_window(root, 480, 460)
    root.deiconify()
    root.protocol("WM_DELETE_WINDOW", lambda: finish(LATER))
    root.mainloop()
    return result["choice"]


def open_dialog(parent: tk.Misc) -> str:
    """The same text from the account panel. Returns what was done, or OUTDATED."""
    import account_session

    opened_for = account_session.session_stamp()
    dialog = ui_common.open_owned_popup(
        parent.winfo_toplevel(), title=config.ui("Về đồng bộ", "About sync")
    )
    result = {"choice": LATER}

    def finish(choice: str) -> None:
        applied = _apply(choice, dialog, opened_for)
        if applied is not None:
            result["choice"] = applied
            dialog.destroy()

    _page(ui_foundation.ctk_dialog_body(dialog), finish, waiting=due())
    dialog.protocol("WM_DELETE_WINDOW", lambda: finish(LATER))
    dialog.bind("<Escape>", lambda _event: finish(LATER))
    dialog.grab_set()
    dialog.wait_window()
    return result["choice"]
