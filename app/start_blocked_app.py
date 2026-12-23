"""What a start shows when another running copy keeps the data folder.

This process does not own the data here: it only reads the settings and the emergency
code, and it never ends the other copy.
"""

import tkinter as tk
from tkinter import messagebox

import brand
import config
import single_instance
import ui_common
import ui_foundation

# After this long without an answer the page opens up, so nobody can get stuck behind it.
LOCKED_SECONDS = 60
RETRY_MS = 500


def message(problem: str) -> str:
    if problem == single_instance.DENIED:
        return config.ui(
            f"{brand.NAME} đang mở bằng một tài khoản Windows khác hoặc bằng quyền quản trị.\n\n"
            "Hãy đóng bản đó rồi mở lại.",
            f"{brand.NAME} is open under another Windows account or as administrator.\n\n"
            "Close that one, then open it again.",
        )
    if problem == single_instance.OTHER_SESSION:
        return config.ui(
            f"{brand.NAME} đang mở trong một phiên Windows khác của bạn.\n\n"
            "Hãy đóng app ở phiên đó rồi mở lại.",
            f"{brand.NAME} is open in another Windows session of yours.\n\n"
            "Close it there, then open it again.",
        )
    return config.ui(
        f"{brand.NAME} đang mở nhưng không phản hồi.\n\n"
        "Hãy đóng app trong Task Manager rồi mở lại.",
        f"{brand.NAME} is already open but is not responding.\n\n"
        "Close it in Task Manager, then open it again.",
    )


def resolve(instance, *, lock: bool) -> bool:
    """Deal with a blocked start. True: this process owns the data now and can go on."""
    root = tk.Tk()
    try:
        if lock and instance.problem == single_instance.SILENT:
            return LockedWait(root, instance).run()
        instance.withdraw()  # nothing may happen later in the other copy
        root.withdraw()
        messagebox.showwarning(brand.NAME, message(instance.problem), parent=root)
        return False
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


class LockedWait:
    """Covers the screen for a ``--lock`` start while the running copy does not answer.

    The emergency exit works from the first moment. The page ends as soon as the other copy
    has locked its own page or has closed. After an emergency exit, or once the page has
    opened up, the request is withdrawn: the other copy must not lock later.
    """

    def __init__(self, root: tk.Tk, instance):
        self.root = root
        self.instance = instance
        self.owner = False
        ui_foundation.init_ctk()
        root.title(brand.NAME)
        ui_foundation.paint_root(root)
        self.guard = ui_common.ScreenGuard(
            root, enabled=True, on_close_attempt=self._emergency, on_unlocked_close=root.quit
        )
        body = ui_foundation.ctk_card(root)
        body.place(relx=0.5, rely=0.5, anchor="center")
        ui_foundation.ctk_label(
            body, message(instance.problem), size=16, wraplength=520, justify="left"
        ).pack(padx=32, pady=(28, 12))
        self.button = ui_foundation.ctk_secondary_button(
            body, config.ui("Thoát khẩn cấp", "Emergency exit"), self._emergency
        )
        self.button.pack(padx=32, pady=(8, 28))
        self._retry_job = root.after(RETRY_MS, self._retry)
        self._open_up_job = root.after(LOCKED_SECONDS * 1000, self._open_up)

    def run(self) -> bool:
        self.root.mainloop()
        return self.owner

    def _emergency(self) -> None:
        if self.guard.confirm_emergency_exit():
            self._give_up()
            self.root.quit()

    def _give_up(self) -> None:
        self.owner = False
        self.root.after_cancel(self._retry_job)
        self.root.after_cancel(self._open_up_job)
        self.instance.withdraw()

    def _retry(self) -> None:
        if self.instance.wait_for_answer(0) and not self.instance.owner:
            self._retry_job = self.root.after(RETRY_MS, self._retry)
            return
        self.root.after_cancel(self._open_up_job)
        self.owner = self.instance.owner
        for child in self.root.winfo_children():
            child.destroy()  # also ends a code question that is still open
        self.root.quit()

    def _open_up(self) -> None:
        """The other copy stays silent: stop covering the screen and allow closing."""
        self._give_up()
        self.guard.enabled = False
        for attribute in ("-fullscreen", "-topmost"):
            self.root.attributes(attribute, False)
        self.root.protocol("WM_DELETE_WINDOW", self.root.quit)
        self.button.configure(text=config.ui("Đóng", "Close"), command=self.root.quit)
