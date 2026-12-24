"""Keeps the fox and its notification icon going, also after the window is closed.

Nothing here runs before the learner has said yes: no visit, no icon, no hidden window.

While the fox is on, closing the last page hides the window instead of ending the app.
The icon is then the way back and the way out, so without an icon the app never hides.
Callers use the functions at the end; they also work when no fox was started.
"""

from __future__ import annotations

import logging
import tkinter as tk
from tkinter import messagebox

import brand
import config
import fox_question
import fox_reminder
import fox_window
import tray_icon
import windows_desktop

_LOGGER = logging.getLogger(__name__)

WATCH_MS = 1000
QUESTION_MS = 600  # after Home is on the screen
RETRY_MS = 60 * 1000  # settings that cannot be read now may be readable later


class FoxCompanion:
    def __init__(self, root: tk.Tk, quit_app):
        self._root = root
        self._quit_app = quit_app
        self._bag = fox_reminder.Bag()
        self._visit = None
        self._source = None  # the account session and language of the visit
        self._bag_epoch = None
        self._timer = self._watch_job = None
        self._icon = None
        self._question = self._question_job = None
        self._asked = False
        root.bind("<Destroy>", self._on_destroy, add="+")
        self.apply_settings()
        if self._on_home():
            self._question_job = root.after(QUESTION_MS, self._ask_on_home)

    # ---------- may the fox come at all? ----------

    def _ask_on_home(self) -> None:
        self._question_job = None
        if self._on_home() and self.question_open():
            self.ask()

    def question_open(self) -> bool:
        """Not answered yet, and not asked since this start."""
        return not self._asked and fox_reminder.read_settings().unanswered

    def ask(self) -> None:
        self._asked = True
        self._question = dialog = fox_question.show(self._root)

        def closed(event):
            if event.widget is dialog:
                self._question = None
                # Not now: the whole app may be closing.
                self._question_job = self._root.after_idle(self._question_closed)

        dialog.bind("<Destroy>", closed, add="+")

    def _question_closed(self) -> None:
        self._question_job = None
        self.apply_settings()
        if self._root.state() == "withdrawn":
            close_window(self._root)  # asked after a locked session, with Home hidden

    # ---------- when the fox comes ----------

    def apply_settings(self) -> None:
        """Follow the choices in Settings. The next visit is planned again."""
        self._cancel("_timer")
        settings = fox_reminder.read_settings()
        if not settings.readable:
            self._send_away()
            self._timer = self._root.after(RETRY_MS, self.apply_settings)
            return
        if self._question is not None and not settings.unanswered:
            self._question.destroy()  # answered in Settings
        if settings.enabled:
            if self._icon is None:
                self._icon = tray_icon.add(self._root, brand.NAME, self.show_window, self.open_menu)
            self._plan()
            return
        self._send_away()
        if self._icon is not None:
            self._icon.remove()
            self._icon = None

    def _plan(self) -> None:
        self._cancel("_timer")
        seconds = fox_reminder.delay_seconds(fox_reminder.read_settings().minutes)
        self._timer = self._root.after(int(seconds * 1000), self._due)

    def _due(self) -> None:
        self._timer = None
        # A visit that does not fit is dropped, not saved up for later.
        self.apply_settings()
        if (
            not fox_reminder.read_settings().resting
            and not self._in_app()
            and windows_desktop.idle_seconds() < fox_reminder.AWAY_SECONDS
        ):
            self.call()

    def call(self, *, ask: bool | None = None) -> bool:
        """Send the fox out now. False when it must stay away or has no word."""
        if self._visit is not None or not self._may_come():
            return False
        try:
            from study_data import open_study_data

            source = epoch, code = self._current_source()
            if epoch != self._bag_epoch:
                self._bag, self._bag_epoch = fox_reminder.Bag(), epoch
            visit = self._bag.draw(open_study_data(code).vocab.all(), code, ask=ask)
            # A worker may have ended the session while the words were read.
            if visit is None or self._current_source() != source:
                return False
            self._source = source
            self._visit = fox_window.FoxVisit(
                self._root,
                visit,
                on_done=self._visit_done,
                on_menu=self.open_menu,
                still_valid=lambda: config.account_auth_epoch() == epoch,
            )
            if self._visit.phase == "done":  # the session ended while it was drawn
                self._visit_done()
                return False
        except config.SettingsUnreadable:
            return False
        except Exception:  # noqa: BLE001 - a reminder must not disturb the app
            _LOGGER.exception("The fox could not come")
            self._send_away()
            return False
        self._watch_job = self._root.after(WATCH_MS, self._watch)
        return True

    @staticmethod
    def _current_source() -> tuple[int, str]:
        """Raises when it cannot be read: then nobody knows whose words these would be."""
        config.settings_document()
        # The epoch also changes when the same account signs in again.
        return config.account_auth_epoch(), config.active_code()

    def drop_stale_visit(self) -> None:
        if self._visit is None:
            return
        try:
            same = self._current_source() == self._source
        except config.SettingsUnreadable:
            same = False
        if not same:
            self._send_away()

    def account_changed(self) -> None:
        """Nothing of the previous account stays: no visit, no memory, no pending timer."""
        self._send_away()
        self._bag, self._bag_epoch = fox_reminder.Bag(), None
        if self._timer is not None:
            self._plan()

    def _may_come(self) -> bool:
        return (
            fox_reminder.read_settings().enabled
            and self._on_home()
            and windows_desktop.may_interrupt()
        )

    def _on_home(self) -> bool:
        """False on a study page, locked or not, and during setup."""
        return getattr(self._root, "_free_home", None) is not None

    def _in_app(self) -> bool:
        return bool(str(self._root.tk.call("focus", "-displayof", self._root)))

    def _watch(self) -> None:
        self._watch_job = None
        self.drop_stale_visit()
        if self._visit is None:
            return
        if self._may_come():
            self._watch_job = self._root.after(WATCH_MS, self._watch)
        else:
            self._send_away()

    def _visit_done(self) -> None:
        self._visit = self._source = None
        self._cancel("_watch_job")

    def _send_away(self) -> None:
        if self._visit is not None:
            self._visit.close()

    # ---------- the icon ----------

    def open_menu(self, x: int, y: int) -> None:
        if self._locked():
            return
        resting = fox_reminder.read_settings().resting
        menu = tk.Menu(self._root, tearoff=False)
        menu.add_command(label=config.ui("Mở app", "Open the app"), command=self.show_window)
        menu.add_command(
            label=config.ui("Gọi cáo ra ngay", "Call the fox now"),
            command=self.call,
            state="normal" if self._on_home() else "disabled",
        )
        if resting:
            menu.add_command(
                label=config.ui("Cho cáo chạy lại", "Let the fox run again"),
                command=lambda: self._rest(False),
            )
        else:
            menu.add_command(
                label=config.ui("Cho cáo nghỉ hôm nay", "Give the fox the day off"),
                command=lambda: self._rest(True),
            )
        menu.add_separator()
        menu.add_command(label=config.ui("Thoát hẳn app", "Quit the app"), command=self._quit)
        if self._icon is not None:
            self._icon.take_foreground()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _rest(self, resting: bool) -> None:
        if resting and self._visit is not None:
            self._visit.leave()
        try:
            if resting:
                fox_reminder.rest_today()
            else:
                fox_reminder.set_enabled(True)
        except OSError:
            messagebox.showerror(brand.NAME, fox_reminder.not_saved_text())

    def _quit(self) -> None:
        if not self._locked():
            self._quit_app()

    def _locked(self) -> bool:
        import updater

        return updater.session_locked(self._root)

    # ---------- the window ----------

    def can_hide(self) -> bool:
        return self._icon is not None and fox_reminder.read_settings().enabled

    def hide_window(self) -> None:
        for child in self._root.winfo_children():
            if isinstance(child, tk.Toplevel) and child.winfo_exists():
                child.destroy()
        self._root.withdraw()

    def show_window(self) -> None:
        if self._locked():
            return
        if self._root.state() in ("withdrawn", "iconic"):
            self._root.deiconify()
            home = getattr(self._root, "_free_home", None)
            if home is not None:
                home.refresh()  # it may have been hidden for days
        self._root.lift()
        self._root.focus_force()

    # ---------- the end ----------

    def _cancel(self, name: str) -> None:
        job = getattr(self, name)
        setattr(self, name, None)
        if job is not None:
            try:
                self._root.after_cancel(job)
            except tk.TclError:
                pass

    def _on_destroy(self, event) -> None:
        if event.widget is self._root:
            self._cancel("_timer")
            self._cancel("_watch_job")
            self._cancel("_question_job")


def start(root: tk.Tk, quit_app) -> None:
    """Call once, when the first page is open. ``quit_app`` saves and ends the app."""
    try:
        root._fox_companion = FoxCompanion(root, quit_app)
    except Exception:  # noqa: BLE001 - the app works without the fox
        _LOGGER.exception("The fox was not started")


def _of(root: tk.Misc) -> FoxCompanion | None:
    return getattr(root, "_fox_companion", None)


def settings_changed(root: tk.Misc) -> None:
    companion = _of(root)
    if companion is not None:
        companion.apply_settings()


def account_changed(root: tk.Misc) -> None:
    companion = _of(root)
    if companion is not None:
        companion.account_changed()


def drop_stale_visit(root: tk.Misc) -> None:
    """Call when the study language may have changed."""
    companion = _of(root)
    if companion is not None:
        companion.drop_stale_visit()


def needs_home_after_study(root: tk.Misc) -> bool:
    """A locked session is over: stay for the fox, or to ask about it?"""
    companion = _of(root)
    return companion is not None and (companion.can_hide() or companion.question_open())


def ask_after_study(root: tk.Misc) -> bool:
    """A locked session never shows the question, so it comes when the screen is free.

    True when it is open now. Home must be hidden; the answer decides what happens next.
    """
    companion = _of(root)
    if companion is None or not companion.question_open():
        return False
    companion.ask()
    return True


def close_window(root: tk.Misc) -> None:
    """The learner closed Home: hide it when the fox stays, otherwise end the app."""
    companion = _of(root)
    if companion is not None and companion.can_hide():
        companion.hide_window()
    else:
        root.destroy()


def show_hidden(root: tk.Misc) -> None:
    """The app was opened again while its window was hidden."""
    companion = _of(root)
    if companion is not None and root.state() == "withdrawn":
        companion.show_window()
