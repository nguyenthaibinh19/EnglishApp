"""The online translation notice, its Settings section, and lookups that may need it."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import messagebox

import config
import dictionary
import online_translation
import ui_common
import ui_foundation

PRIVACY_URL = "https://langstudyguard.com/privacy"
TERMS_URL = "https://mymemory.translated.net/terms-and-conditions"


def _unavailable_text() -> str:
    return config.ui(
        "Dịch trực tuyến tạm thời chưa dùng được. Hiện app không gửi gì tới MyMemory.",
        "Online translation is temporarily unavailable. The app sends nothing to MyMemory now.",
    )


def _not_saved_text(allowed: bool) -> str:
    if allowed:
        return config.ui(
            "Chưa lưu được lựa chọn, nên dịch trực tuyến vẫn tắt. Hãy thử lại sau.",
            "Your choice could not be saved, so online translation stays off. Try again later.",
        )
    return config.ui(
        "Dịch trực tuyến đã tắt cho đến khi bạn đóng app, nhưng chưa lưu được lựa chọn. "
        "Hãy thử lại sau.",
        "Online translation is off until you close the app, but your choice could not be "
        "saved. Try again later.",
    )


def _screen_is_locked(widget: tk.Misc) -> bool:
    while widget is not None:
        guard = getattr(widget, "_screen_guard", None)
        if guard is not None and guard.locks_the_user():
            return True
        widget = getattr(widget, "master", None)
    return False


# ---------- the notice ----------


def _person(who: str) -> str:
    if who == online_translation.GUEST:
        return config.ui("chế độ Khách", "Guest")
    return config.ui("tài khoản này", "this account")


def _paragraphs(who: str) -> tuple:
    person = _person(who)
    return (
        config.ui(
            "MyMemory là dịch vụ dịch trực tuyến của một công ty khác. App chỉ dùng dịch vụ "
            "này khi bạn tra một từ hoặc câu chưa có sẵn trên máy.",
            "MyMemory is an online translation service from another company. The app uses it "
            "only when you look up a word or sentence that is not saved on this PC.",
        ),
        config.ui(
            "Khi đó, máy của bạn gửi cho MyMemory từ hoặc câu cần dịch và cặp ngôn ngữ. "
            "MyMemory cũng nhận được địa chỉ IP của bạn.",
            "Your PC then sends MyMemory the word or sentence and the language pair. "
            "MyMemory also receives your IP address.",
        ),
        # This text and the last one were approved word for word by the Tech Lead.
        config.ui(
            "Theo điều khoản của MyMemory, nội dung gửi đến dịch vụ có thể được lưu giữ lâu "
            "dài và sử dụng để cải thiện dịch vụ.",
            "Under MyMemory’s terms, submitted content may be stored long-term and used to "
            "improve services.",
        ),
        config.ui(
            "Tránh gửi thông tin cá nhân hoặc nhạy cảm.",
            "Avoid sending personal or sensitive information.",
        ),
        config.ui(
            "Bạn có thể từ chối và vẫn tiếp tục học offline.",
            "You can say no and keep studying offline.",
        ),
        config.ui(
            "Bạn có thể rút lại quyền này bất cứ lúc nào trong Cài đặt. Lựa chọn chỉ áp dụng "
            f"cho {person} trên máy này.",
            "You can withdraw this permission at any time in Settings. Your choice applies "
            f"only to {person} on this PC.",
        ),
        config.ui(
            "Việc rút lại quyền sẽ ngăn các yêu cầu dịch trực tuyến mới. Thao tác này không "
            "tự động xóa nội dung đã gửi cho MyMemory hoặc các bản dịch đã lưu trên máy.",
            "Withdrawing permission prevents new online translation requests. It does not "
            "automatically delete content previously sent to MyMemory or translations saved on "
            "your device.",
        ),
    )


def open_notice(parent: tk.Misc, on_done=None) -> tk.Toplevel:
    """Explain MyMemory and, when it is switched on, ask for permission.

    ``on_done`` runs once after the learner closes the notice. Only the "allow" button
    grants anything: closing the window or pressing Escape decides nothing. The answer
    counts only for the person and the sign-in that the notice was opened for.
    """
    root = parent.nametowidget(".")
    asked = online_translation.context()
    current = getattr(root, "_online_notice", None)
    if current is not None and current.winfo_exists():
        if current._asked == asked:
            current.lift()
            return current
        current._close()  # it asked somebody else

    who = asked.owner
    held = parent.grab_current()
    title = config.ui("Dịch trực tuyến với MyMemory", "Online translation with MyMemory")
    dialog = root._online_notice = ui_common.open_owned_popup(
        parent.winfo_toplevel(), title=title
    )
    frame = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(frame, title, size=18, weight="bold", wraplength=440).pack(anchor="w")
    if not dictionary.ONLINE_LOOKUP_ENABLED:
        ui_foundation.ctk_label(
            frame, _unavailable_text(), size=13, weight="bold", wraplength=440
        ).pack(anchor="w", pady=(10, 0))
    for text in _paragraphs(who):
        ui_foundation.ctk_label(frame, text, size=13, wraplength=440).pack(
            anchor="w", pady=(8, 0)
        )
    for label, url in (
        (
            config.ui(
                "Chính sách quyền riêng tư của LangStudyGuard", "LangStudyGuard Privacy Policy"
            ),
            PRIVACY_URL,
        ),
        (config.ui("Điều khoản của MyMemory", "MyMemory Terms"), TERMS_URL),
    ):
        ui_foundation.ctk_text_button(
            frame, label, lambda url=url: webbrowser.open(url)
        ).pack(anchor="w", pady=(6, 0))
    problem = ui_foundation.ctk_label(
        frame, "", size=12, color=ui_foundation.COLOR_ERROR_TEXT, wraplength=440
    )

    def close(_event=None):
        if not dialog.winfo_exists():
            return
        dialog.destroy()
        root._online_notice = None
        if held is not None and held.winfo_exists():
            held.grab_set()
        if on_done is not None:
            on_done()

    def answer(allowed: bool):
        if online_translation.context() != asked:
            close()
            return
        try:
            online_translation.decide(who, allowed)
        except online_translation.OwnerChanged:
            pass  # the person who was asked is gone: nothing is granted
        except OSError:
            problem.configure(text=_not_saved_text(allowed))
            problem.pack(anchor="w", pady=(10, 0))
            return
        close()

    dialog._asked, dialog._close = asked, close

    # The two answers look the same and neither has the keyboard, so Enter chooses nothing.
    if dictionary.ONLINE_LOOKUP_ENABLED:
        buttons = (
            (config.ui("Cho phép dịch trực tuyến", "Allow online translation"), lambda: answer(True)),
            (config.ui("Để sau", "Not now"), lambda: answer(False)),
        )
    else:
        buttons = ((config.ui("Đóng", "Close"), close),)
    row = ui_foundation.init_ctk().CTkFrame(frame, fg_color="transparent", corner_radius=0)
    row.pack(side=tk.BOTTOM, fill=tk.X, pady=(16, 0))
    for label, command in buttons:
        ui_foundation.ctk_secondary_button(row, label, command, height=42).pack(
            fill=tk.X, pady=(8, 0)
        )
    dialog.protocol("WM_DELETE_WINDOW", close)
    dialog.bind("<Escape>", close)
    dialog.update_idletasks()
    left = (dialog.winfo_screenwidth() - dialog.winfo_reqwidth()) // 2
    top = max(0, (dialog.winfo_screenheight() - dialog.winfo_reqheight()) // 3)
    dialog.geometry(f"+{left}+{top}")
    dialog.lift()
    try:
        dialog.grab_set()
    except tk.TclError:
        pass  # not visible yet; the notice works without it
    return dialog


# ---------- lookups ----------


def run_lookup(widget: tk.Misc, work, on_success, on_error, still_wanted=lambda: True):
    """Run ``work(permit)`` in the background. The first online lookup asks for permission.

    ``work`` looks on this PC first. The lookup belongs to the person and the sign-in of
    this click: after a change of either, nothing is asked, sent or shown for it. After a
    withdrawal, only a result that was found on this PC is still shown.
    """
    asked_by, clicked = online_translation.context(), online_translation.moment()

    def start(permit, may_ask: bool):
        def succeeded(value):
            changed = online_translation.context() != asked_by
            online = permit is not None and permit.used
            if changed or (online and not online_translation.is_valid(permit)):
                on_error(dictionary.permission_error(asked_by))
            else:
                on_success(value)

        def failed(error):
            if online_translation.context() != asked_by:
                on_error(dictionary.permission_error(asked_by))
            elif (
                may_ask
                and isinstance(error, dictionary.OnlineLookupNeedsPermission)
                and online_translation.state() == online_translation.UNDECIDED
                and still_wanted()
                and not _screen_is_locked(widget)
            ):
                open_notice(widget, lambda: answered(error))
            else:
                on_error(error)

        ui_common.run_async(widget, lambda: work(permit), succeeded, failed)

    def answered(error):
        if not widget.winfo_exists():
            return
        permit = online_translation.permit(asked_by, clicked)
        if permit is not None and still_wanted():
            start(permit, False)
        elif online_translation.context() != asked_by:
            on_error(dictionary.permission_error(asked_by))
        else:
            on_error(error)

    start(online_translation.permit(asked_by, clicked), True)


# ---------- Settings ----------


def add_settings(parent: tk.Misc) -> None:
    """The content of the Online translation section."""
    who = online_translation.owner()
    ctk = ui_foundation.init_ctk()
    body = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
    body.pack(fill=tk.X)
    problem = ui_foundation.ctk_label(
        parent, "", size=12, color=ui_foundation.COLOR_ERROR_TEXT, wraplength=420
    )

    def withdraw():
        text = ""
        try:
            online_translation.decide(who, False)
        except online_translation.OwnerChanged:
            pass
        except OSError:
            text = _not_saved_text(False)
        draw(text)

    def clear(asked_by, question: str, delete):
        if not messagebox.askyesno(
            config.ui("Xóa bản dịch", "Delete translations"), question, parent=body
        ):
            return
        text = ""
        try:
            delete(asked_by)
        except dictionary.DictionaryError:
            text = config.ui(
                "Tài khoản đang dùng đã thay đổi, nên app chưa xóa gì.",
                "The account in use has changed, so nothing was deleted.",
            )
        except OSError:
            text = config.ui(
                "Chưa xóa được hết các bản dịch. Hãy thử lại sau.",
                "Not all translations could be deleted. Try again later.",
            )
        draw(text)

    def clear_own():
        asked_by = online_translation.context()
        person = _person(asked_by.owner)
        clear(
            asked_by,
            config.ui(
                f"Xóa các bản dịch đã lưu của {person} trên máy này?\n\nTừ vựng và tiến độ học "
                "vẫn còn. Bạn có thể không lấy lại được các bản dịch. Nội dung đã gửi cho "
                "MyMemory không bị xóa.",
                f"Delete the translations saved for {person} on this PC?\n\nYour words and "
                "progress stay. You may not be able to get the translations back. Text already "
                "sent to MyMemory is not deleted.",
            ),
            dictionary.clear_own_translations,
        )

    def clear_shared():
        clear(
            online_translation.context(),
            config.ui(
                "Xóa các bản dịch từ phiên bản cũ cho mọi người dùng app trên máy này?\n\n"
                "Từ vựng và tiến độ học vẫn còn. Có thể không lấy lại được các bản dịch. Nội "
                "dung đã gửi cho MyMemory không bị xóa.",
                "Delete the translations of older versions for everybody who uses the app on "
                "this PC?\n\nWords and progress stay. You may not be able to get the "
                "translations back. Text already sent to MyMemory is not deleted.",
            ),
            dictionary.clear_shared_translations,
        )

    def draw(trouble: str = ""):
        if not body.winfo_exists():
            return
        for child in body.winfo_children():
            child.destroy()
        state = online_translation.state()
        allowed = state == online_translation.ALLOWED
        enabled = dictionary.ONLINE_LOOKUP_ENABLED

        def note(text):
            ui_foundation.ctk_label(body, text, size=11, muted=True, wraplength=420).pack(
                anchor="w", pady=(6, 0)
            )

        def button(label, command):
            ui_foundation.ctk_secondary_button(
                body, label, command, height=34, font_size=12
            ).pack(anchor="w", pady=(8, 0))

        if enabled:
            chosen = tk.BooleanVar(value=allowed)

            def toggle():
                if chosen.get():
                    chosen.set(False)  # only the notice can turn it on
                    open_notice(body, draw)
                else:
                    withdraw()

            box = ui_foundation.ctk_checkbox(
                body,
                config.ui("Cho phép dịch trực tuyến", "Allow online translation"),
                variable=chosen,
                command=toggle,
            )
            box.pack(anchor="w")
            body._chosen = chosen  # Tk forgets a variable nobody holds
        else:
            note(_unavailable_text())
        if state == online_translation.UNREADABLE:
            note(
                config.ui(
                    "App chưa đọc được lựa chọn của bạn nên không dịch trực tuyến.",
                    "The app cannot read your choice, so it does not translate online.",
                )
            )
        note(
            config.ui(
                "Các bản dịch đã lưu trên máy vẫn dùng được. Lựa chọn này và các bản dịch mới "
                "chỉ lưu trên máy này, riêng cho chế độ Khách và từng tài khoản.",
                "Translations saved on this PC keep working. This choice and new translations "
                "stay on this PC, separately for Guest and for each account.",
            )
        )
        if allowed and not enabled:
            note(config.ui("Bạn đã cho phép trước đây.", "You gave permission earlier."))
            button(config.ui("Rút lại quyền", "Withdraw permission"), withdraw)
        if dictionary.has_own_translations():
            button(config.ui("Xóa bản dịch của tôi", "Delete my translations"), clear_own)
        if dictionary.has_shared_translations():
            note(
                config.ui(
                    "Các bản dịch từ phiên bản cũ được dùng chung cho mọi người trên máy này.",
                    "Translations of older versions are shared by everybody on this PC.",
                )
            )
            button(config.ui("Xóa bản dịch cũ", "Delete old translations"), clear_shared)
        ui_foundation.ctk_text_button(
            body,
            config.ui("Về dịch trực tuyến", "About online translation"),
            lambda: open_notice(body, draw),
        ).pack(anchor="w", pady=(6, 0))
        problem.configure(text=trouble)
        if trouble:
            problem.pack(anchor="w", pady=(8, 0))
        else:
            problem.pack_forget()

    draw()
