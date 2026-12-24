"""Enrollment and recovery dialogs for the local emergency credential.

The secret is shown once in the dialog. It is not written to logs, settings,
or the window title.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

import brand
import config
import distribution
import emergency_credential
import install
import ui_foundation


def offer_at_start(parent: tk.Misc) -> None:
    """Ask a new learner whether the app may lock the screen, then set up what they chose.

    A PC that already has a code keeps the lock without a question, unless its choice was
    lost. The Store app always asks, because it never locks without a clear yes. Closing the question, or not finishing the code, decides nothing: the next start
    asks again. While the settings cannot be read, nothing is asked or changed.
    """
    try:
        saved = config.screen_lock_choice()
        ask = saved is None and (
            distribution.is_store()
            or emergency_credential.status() in ("missing", "unacknowledged")
        )
    except config.ChoiceInvalid:
        saved, ask = None, True
    except config.SettingsUnreadable:
        return
    if saved is False:
        return
    if not ask:
        offer(parent)
        return
    choice = _choose_lock(parent)
    try:
        if choice == "off":
            config.set_screen_lock(False)
            _register_startup(parent)
        elif choice == "on":
            turn_on(parent)
    except OSError:
        show_not_saved(parent)


def show_not_saved(parent: tk.Misc) -> None:
    _error(
        parent,
        config.ui(
            "App chưa lưu được lựa chọn khóa màn hình. Hãy thử lại sau.",
            "The app could not save your screen lock choice. Please try again later.",
        ),
    )


def turn_on(parent: tk.Misc) -> bool:
    """Turn the lock on. Without a usable code it stays as it was.

    Raises OSError when the choice cannot be saved.
    """
    config.settings_document()  # before the learner makes a code for nothing
    if not offer(parent):
        return False
    config.set_screen_lock(True)
    return True


def offer(parent: tk.Misc) -> bool:
    """Ask the user to enroll when no usable credential exists.

    Returns True when screen lock is allowed afterwards. Cancel leaves the
    application unlocked.
    """
    if emergency_credential.lock_allowed():
        return True
    state = emergency_credential.status()
    if state == "unreadable":
        return _offer_unreadable(parent)
    if state == "unacknowledged":
        return _confirm_pending(parent)
    return _enroll_new(parent)


def recover(parent: tk.Misc, *, lock_active: bool) -> None:
    """Reveal or replace the credential. Refused while screen lock is active."""
    if lock_active:
        _error(
            parent,
            config.ui(
                "Màn hình đang khóa nên chưa xem được mã. Hãy thử lại sau khi học xong.",
                "The screen is locked, so the code cannot be shown. Try again after you finish.",
            ),
        )
        return
    state = emergency_credential.status()
    if state == "acknowledged":
        _recover_enrolled(parent)
        return
    if state == "unreadable":
        _offer_unreadable(parent)
        return
    offer(parent)


def _recover_enrolled(parent: tk.Misc) -> None:
    choice = messagebox.askyesnocancel(
        brand.NAME,
        config.ui(
            "Có: xem lại mã hiện tại.\nKhông: tạo mã mới.\nHủy: giữ nguyên.",
            "Yes: show the current code.\nNo: create a new code.\nCancel: keep it unchanged.",
        ),
        parent=parent,
    )
    if choice is None:
        return
    if choice:
        try:
            secret = emergency_credential.reveal_outside_lock(lock_active=False)
        except emergency_credential.EmergencyCredentialError as error:
            _error(parent, str(error))
            return
        messagebox.showinfo(
            brand.NAME,
            config.ui("Mã thoát khẩn cấp hiện tại:\n\n", "Current emergency code:\n\n") + secret,
            parent=parent,
        )
        return
    _replace_with_choice(parent)


def _offer_unreadable(parent: tk.Misc) -> bool:
    replace = messagebox.askyesno(
        brand.NAME,
        config.ui(
            "App không đọc được mã thoát khẩn cấp đã lưu nên sẽ không khóa màn hình.\n\n"
            "Tạo mã mới trên máy này?",
            "The app cannot read your saved emergency code, so it will not lock the screen.\n\n"
            "Create a new code on this computer?",
        ),
        parent=parent,
    )
    if not replace:
        return False
    return _replace_with_choice(parent)


def _confirm_pending(parent: tk.Misc) -> bool:
    try:
        secret = emergency_credential.begin_or_resume()
    except emergency_credential.EmergencyCredentialError as error:
        _error(parent, str(error))
        return False
    return _acknowledge_shown(parent, secret)


def _enroll_new(parent: tk.Misc) -> bool:
    source = _choose_source(parent)
    if source == "random":
        try:
            secret = emergency_credential.begin_or_resume()
        except emergency_credential.EmergencyCredentialError as error:
            _error(parent, str(error))
            return False
        return _acknowledge_shown(parent, secret)
    if source == "own":
        chosen = _collect_own_code(parent)
        if not chosen:
            return False
        try:
            emergency_credential.begin_or_resume(chosen=chosen)
        except emergency_credential.EmergencyCredentialError as error:
            emergency_credential.cancel_enrollment()
            _error(parent, str(error))
            return False
        if not emergency_credential.acknowledge_current(chosen):
            emergency_credential.cancel_enrollment()
            _error(
                parent,
                config.ui(
                    "Mã chưa được lưu. Khóa màn hình vẫn tắt.",
                    "The code was not saved. Screen lock stays off.",
                ),
            )
            return False
        _register_startup(parent)
        return emergency_credential.lock_allowed()
    return False


def _acknowledge_shown(parent: tk.Misc, secret: str) -> bool:
    accepted = _confirm_dialog(
        parent,
        secret,
        intro=config.ui(
            "Hãy ghi lại mã này. App chỉ khóa màn hình sau khi bạn nhập lại mã.",
            "Write this code down. The app only locks the screen after you type it back.",
        ),
    )
    if not accepted:
        emergency_credential.cancel_enrollment()
        return False
    if not emergency_credential.acknowledge_current(accepted):
        _error(
            parent,
            config.ui(
                "Mã vừa nhập không khớp. Khóa màn hình vẫn tắt.",
                "That code did not match. Screen lock stays off.",
            ),
        )
        return False
    _register_startup(parent)
    return emergency_credential.lock_allowed()


def _replace_with_choice(parent: tk.Misc) -> bool:
    """Replace a credential only after the new code is confirmed."""
    source = _choose_source(parent)
    if source == "random":
        try:
            secret = emergency_credential.start_reenrollment(
                lock_active=False, replace_existing=True
            )
        except emergency_credential.EmergencyCredentialError as error:
            _error(parent, str(error))
            return False
        accepted = _confirm_dialog(
            parent,
            secret,
            intro=config.ui(
                "Mã cũ vẫn còn hiệu lực cho đến khi bạn xác nhận mã mới.",
                "The current code stays in place until you confirm this new one.",
            ),
        )
        if not accepted:
            emergency_credential.cancel_reenrollment()
            return False
        if not emergency_credential.commit_reenrollment(accepted):
            _error(
                parent,
                config.ui(
                    "Mã mới chưa được lưu. Mã cũ vẫn còn hiệu lực.",
                    "The new code was not saved. The current code is unchanged.",
                ),
            )
            return False
        _register_startup(parent)
        return emergency_credential.lock_allowed()
    if source == "own":
        chosen = _collect_own_code(parent)
        if not chosen:
            return False
        try:
            emergency_credential.start_reenrollment(
                lock_active=False, replace_existing=True, chosen=chosen
            )
        except emergency_credential.EmergencyCredentialError as error:
            emergency_credential.cancel_reenrollment()
            _error(parent, str(error))
            return False
        if not emergency_credential.commit_reenrollment(chosen):
            emergency_credential.cancel_reenrollment()
            _error(
                parent,
                config.ui(
                    "Mã mới chưa được lưu. Mã cũ vẫn còn hiệu lực.",
                    "The new code was not saved. The current code is unchanged.",
                ),
            )
            return False
        _register_startup(parent)
        return emergency_credential.lock_allowed()
    return False


def exit_without_code_note() -> str:
    """Only the Store app has this way out."""
    if not distribution.is_store():
        return ""
    return " " + config.ui(
        "Bạn luôn có thể thoát, kể cả khi không nhớ mã.",
        "You can always leave, even without the code.",
    )


def _choose_lock(parent: tk.Misc) -> str:
    """Return on, off, or an empty string when the question was closed."""
    if distribution.is_store():
        intro = config.ui(
            "Bạn đổi lại lúc nào cũng được trong Cài đặt.",
            "You can change this at any time in Settings.",
        )
    else:
        intro = config.ui(
            "Cả hai cách, app đều tự mở cùng Windows để nhắc bạn học. "
            "Bạn đổi lại lúc nào cũng được trong Cài đặt.",
            "Either way, the app opens with Windows to remind you to study. "
            "You can change this at any time in Settings.",
        )
    return choose(
        parent,
        config.ui("Khóa màn hình để học?", "Lock the screen to study?"),
        intro,
        (
            (
                "on",
                config.ui("Khóa màn hình", "Lock the screen"),
                config.ui(
                    "Bạn học xong thì màn hình mới mở. Có mã để thoát khi cần gấp.",
                    "The screen opens after you finish. A code lets you out in an emergency.",
                )
                + exit_without_code_note(),
            ),
            (
                "off",
                config.ui("Không khóa", "Do not lock"),
                config.ui(
                    "App mở như cửa sổ bình thường. Bạn học hoặc đóng lúc nào cũng được.",
                    "The app opens as a normal window. Study or close it whenever you like.",
                ),
            ),
        ),
    )


def choose(parent: tk.Misc, title: str, intro: str, options) -> str:
    """Equal buttons, one for each ``(value, label, detail)``. Empty when closed."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.resizable(False, False)
    dialog.transient(parent)
    result = {"value": ""}
    frame = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(frame, title, size=18, weight="bold").pack(anchor="w")
    ui_foundation.ctk_label(
        frame,
        intro,
        size=13,
        muted=True,
        wraplength=380,
    ).pack(anchor="w", pady=(4, 16))

    def pick(value: str):
        result["value"] = value
        dialog.destroy()

    for value, label, detail in options:
        ui_foundation.ctk_secondary_button(
            frame, label, lambda value=value: pick(value), height=42
        ).pack(fill=tk.X, pady=(0, 4))
        if detail:
            ui_foundation.ctk_label(
                frame, detail, size=12, muted=True, wraplength=380
            ).pack(anchor="w", pady=(0, 14))
    dialog.protocol("WM_DELETE_WINDOW", lambda: pick(""))
    dialog.grab_set()
    parent.wait_window(dialog)
    return result["value"]


def _choose_source(parent: tk.Misc) -> str:
    """Return own, random, or an empty string when cancelled."""
    dialog = tk.Toplevel(parent)
    dialog.title(config.ui("Mã thoát khẩn cấp", "Emergency code"))
    dialog.resizable(False, False)
    dialog.transient(parent)
    result = {"value": ""}
    frame = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(
        frame, config.ui("Mã thoát khẩn cấp", "Emergency code"), size=18, weight="bold"
    ).pack(anchor="w")
    ui_foundation.ctk_label(
        frame,
        config.ui(
            "Bạn dùng mã này để thoát ngay khi màn hình đang khóa để học. "
            "Bạn muốn tự đặt mã hay để app tạo giúp?",
            "This code lets you out right away while the screen is locked for study. "
            "Set your own, or let the app make one?",
        ),
        size=13,
        muted=True,
        wraplength=380,
    ).pack(anchor="w", pady=(4, 16))

    def pick(value: str):
        result["value"] = value
        dialog.destroy()

    ui_foundation.ctk_primary_button(
        frame, config.ui("Tự đặt mã", "Set my own code"), lambda: pick("own"), height=42
    ).pack(fill=tk.X)
    ui_foundation.ctk_secondary_button(
        frame,
        config.ui("Tạo mã giúp tôi", "Make a code for me"),
        lambda: pick("random"),
        height=42,
    ).pack(fill=tk.X, pady=(8, 0))
    ui_foundation.ctk_text_button(
        frame, config.ui("Để sau", "Not now"), lambda: pick("")
    ).pack(pady=(10, 0))
    dialog.protocol("WM_DELETE_WINDOW", lambda: pick(""))
    dialog.grab_set()
    parent.wait_window(dialog)
    return result["value"]


def _collect_own_code(parent: tk.Misc) -> str:
    """Return a confirmed chosen code, or an empty string when cancelled."""
    dialog = tk.Toplevel(parent)
    dialog.title(config.ui("Tự đặt mã", "Set my own emergency code"))
    dialog.resizable(False, False)
    dialog.transient(parent)
    result = {"value": ""}
    frame = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(
        frame, config.ui("Tự đặt mã", "Set my own code"), size=18, weight="bold"
    ).pack(anchor="w")
    ui_foundation.ctk_label(
        frame,
        config.ui(
            "Chọn mã bạn dễ nhớ nhưng người khác khó đoán.",
            "Pick a code that is easy for you and hard for others to guess.",
        ),
        size=13,
        muted=True,
        wraplength=380,
    ).pack(anchor="w", pady=(4, 0))
    first = tk.StringVar()
    second = tk.StringVar()

    def code_entry(label: str, variable: tk.StringVar):
        ui_foundation.ctk_label(frame, label, size=12, weight="bold").pack(
            anchor="w", pady=(12, 4)
        )
        widget = ui_foundation.ctk_entry(
            frame, textvariable=variable, width=380, height=40
        )
        widget.configure(show="*")
        widget.pack(fill=tk.X)
        return widget

    entry = code_entry(config.ui("Mã mới", "New code"), first)
    code_entry(config.ui("Nhập lại mã", "Type it again"), second)
    problem = ui_foundation.ctk_label(
        frame, "", size=12, color=ui_foundation.COLOR_ERROR_TEXT, wraplength=380
    )
    problem.pack(anchor="w", pady=(8, 0))

    def accept():
        left = first.get().strip()
        right = second.get().strip()
        if left != right:
            problem.configure(
                text=config.ui("Hai mã không khớp.", "The two codes do not match.")
            )
            return
        try:
            result["value"] = emergency_credential.normalize_chosen_code(left)
        except emergency_credential.WeakEmergencyCode as error:
            result["value"] = ""
            problem.configure(text=str(error))
            return
        dialog.destroy()

    def cancel():
        result["value"] = ""
        dialog.destroy()

    ui_foundation.ctk_dialog_buttons(
        frame,
        config.ui("Lưu mã", "Save code"),
        accept,
        config.ui("Hủy", "Cancel"),
        cancel,
    )
    dialog.protocol("WM_DELETE_WINDOW", cancel)
    entry.focus_set()
    dialog.grab_set()
    parent.wait_window(dialog)
    return result["value"]


def _confirm_dialog(parent: tk.Misc, secret: str, *, intro: str) -> str:
    """Return the typed confirmation, or an empty string when cancelled."""
    dialog = tk.Toplevel(parent)
    dialog.title(config.ui("Mã thoát khẩn cấp", "Emergency code"))
    dialog.resizable(False, False)
    dialog.transient(parent)
    result = {"value": ""}
    frame = ui_foundation.ctk_dialog_body(dialog)
    ui_foundation.ctk_label(
        frame, config.ui("Mã thoát khẩn cấp", "Emergency code"), size=18, weight="bold"
    ).pack(anchor="w")
    ui_foundation.ctk_label(frame, intro, size=13, muted=True, wraplength=380).pack(
        anchor="w", pady=(4, 12)
    )
    shown = ui_foundation.ctk_entry(frame, width=380, height=44)
    shown.insert(0, secret)
    shown.configure(state="readonly", justify="center")
    shown.pack(fill=tk.X)
    ui_foundation.ctk_label(
        frame,
        config.ui("Nhập lại mã để xác nhận", "Type the code again to confirm"),
        size=12,
        weight="bold",
    ).pack(anchor="w", pady=(14, 4))
    typed = tk.StringVar()
    entry = ui_foundation.ctk_entry(frame, textvariable=typed, width=380, height=40)
    entry.configure(show="*")
    entry.pack(fill=tk.X)

    def accept():
        result["value"] = typed.get()
        dialog.destroy()

    def cancel():
        result["value"] = ""
        dialog.destroy()

    ui_foundation.ctk_dialog_buttons(
        frame,
        config.ui("Lưu mã", "Save code"),
        accept,
        config.ui("Hủy", "Cancel"),
        cancel,
    )
    dialog.protocol("WM_DELETE_WINDOW", cancel)
    entry.focus_set()
    dialog.grab_set()
    parent.wait_window(dialog)
    return result["value"].strip()


def _register_startup(parent: tk.Misc) -> None:
    try:
        install.register_startup_after_enrollment()
    except OSError as error:
        _error(parent, str(error))


def _error(parent: tk.Misc, text: str) -> None:
    try:
        messagebox.showerror(brand.NAME, text, parent=parent)
    except tk.TclError:
        pass
