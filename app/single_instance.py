"""One running copy of the app for each data folder (Windows).

Two copies would each rewrite settings.json from what they read earlier, and a signed-out
account could come back. ``app/main.py`` calls ``claim`` before it imports ``config``,
because importing ``config`` can already copy data from the old DutchGuard folder. So this
module imports only the standard library, ``dotenv`` and ``app_environment``.

The owner holds a named Windows mutex. Windows frees it when the process ends, also after
a crash, so nothing stays behind. The name comes from the resolved data folder: production,
staging and RC builds do not block each other, and two paths to one folder do. A later start
asks the owner through named events to come forward, to lock its page, or to close.
Closing is asked later, by ``main()``, and only when the screen lock is on.

A request and its answer belong to one start. Three more mutexes see to that:

- The turn: only the start that holds it may ask.
- The desk: a start holds it while it clears what is left of earlier requests and sends its
  own. The owner holds it from taking a request until the answer is out. So a new request
  never meets an old event, and an old answer never comes after a new request.
- The sender: the start holds it from sending until it has the answer or gives up. Windows
  frees it after a crash. When it is free, the owner drops the request.

Nobody waits for the desk without a limit, and giving up does not need it.

Other systems have no installed app; there every process counts as the owner.
"""

import hashlib
import os
import sys
import time
import tkinter as tk

import app_environment

# How long a start waits for the running copy to answer, or for a closing one to end.
ANSWER_SECONDS = 15.0
POLL_MS = 250

SHOW = "show"
LOCK = "lock"
CLOSE = "close"

# Why this process may not open the data. The window for it is in start_blocked_app.
DENIED = "denied"
SILENT = "silent"
OTHER_SESSION = "other session"


class AccessDenied(OSError):
    pass


class WindowsSystem:
    """The few Win32 calls needed here. Tests replace this with a double."""

    _SYNCHRONIZE = 0x00100000
    _TIMEOUT = 0x102
    _ERROR_ACCESS_DENIED = 5

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self._ctypes = ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, result, arguments in (
            ("CreateMutexW", wintypes.HANDLE, [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]),
            (
                "CreateEventW",
                wintypes.HANDLE,
                [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR],
            ),
            ("OpenEventW", wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]),
            ("SetEvent", wintypes.BOOL, [wintypes.HANDLE]),
            ("ReleaseMutex", wintypes.BOOL, [wintypes.HANDLE]),
            ("CloseHandle", wintypes.BOOL, [wintypes.HANDLE]),
            (
                "WaitForMultipleObjects",
                wintypes.DWORD,
                [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL, wintypes.DWORD],
            ),
            ("ProcessIdToSessionId", wintypes.BOOL, [wintypes.DWORD, wintypes.LPDWORD]),
        ):
            function = getattr(kernel, name)
            function.restype, function.argtypes = result, arguments
        self._kernel = kernel
        self._handle = wintypes.HANDLE
        self._dword = wintypes.DWORD

    def _checked(self, handle):
        if handle:
            return handle
        code = self._ctypes.get_last_error()
        if code == self._ERROR_ACCESS_DENIED:
            raise AccessDenied(code, "the running copy belongs to another user")
        raise self._ctypes.WinError(code)

    def mutex(self, name: str):
        return self._checked(self._kernel.CreateMutexW(None, False, name))

    def event(self, name: str):
        """An event that a successful wait resets."""
        return self._checked(self._kernel.CreateEventW(None, False, False, name))

    def event_exists(self, name: str) -> bool:
        handle = self._kernel.OpenEventW(self._SYNCHRONIZE, False, name)
        if handle:
            self._kernel.CloseHandle(handle)
        return bool(handle)

    def set(self, event) -> None:
        self._kernel.SetEvent(event)

    def wait(self, handles: list, seconds: float):
        """Index of the first handle that is free or set, or None after ``seconds``."""
        array = (self._handle * len(handles))(*handles)
        result = self._kernel.WaitForMultipleObjects(
            len(handles), array, False, int(seconds * 1000)
        )
        # 0x80 and up: the earlier owner ended without releasing. The mutex is ours now.
        for base in (0, 0x80):
            if base <= result < base + len(handles):
                return result - base
        if result == self._TIMEOUT:
            return None
        raise self._ctypes.WinError(self._ctypes.get_last_error())

    def release(self, mutex) -> None:
        """Only the thread that got the mutex can do this."""
        self._kernel.ReleaseMutex(mutex)

    def session(self) -> int:
        """The Windows session: it differs after Switch user or over Remote Desktop."""
        number = self._dword()
        self._kernel.ProcessIdToSessionId(os.getpid(), self._ctypes.byref(number))
        return number.value

    def let_others_take_the_foreground(self) -> None:
        """Only the program the learner just started may bring a window forward."""
        self._ctypes.windll.user32.AllowSetForegroundWindow(self._dword(0xFFFFFFFF))


def data_root() -> str:
    """The folder that ``config.data_dir()`` uses, without creating or copying anything.

    It does not check whether this build may use the folder. ``config`` does that later and
    then refuses to start.
    """
    frozen = app_environment.is_frozen()
    if not frozen:
        try:
            from dotenv import load_dotenv

            load_dotenv()  # as config does; it only fills in environment variables
        except ImportError:
            pass
    explicit = (os.environ.get("LG_DATA_DIR") or "").strip()
    if explicit:
        return explicit
    development = app_environment.ENV_DEVELOPMENT
    if frozen:
        manifest = app_environment.load_build_manifest()
        # An incomplete build uses the staging folder, as in resolve_identity.
        channel = manifest.channel if manifest else app_environment.ENV_STAGING
        folder = app_environment.DATA_FOLDER[channel]
        if channel == app_environment.ENV_PRODUCTION and (
            app_environment.is_release_candidate_smoke(frozen=True)
        ):
            folder = app_environment.RC_DATA_FOLDER
    else:
        channel = app_environment._runtime_from_environ() or development
        if channel != app_environment.ENV_STAGING:
            return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        folder = app_environment.DATA_FOLDER[channel]
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), folder)


def object_name(folder: str) -> str:
    """The same name for every path to one folder: case, short names, links, drives."""
    resolved = os.path.normcase(os.path.realpath(folder))
    digest = hashlib.sha256(resolved.encode("utf-8", "surrogatepass")).hexdigest()
    # Global: also seen from another Windows session of the same user.
    return f"Global\\langstudyguard-{digest[:32]}"


def _left(deadline: float) -> float:
    return max(0.0, deadline - time.monotonic())


class Instance:
    """This process and the named objects of its data folder."""

    def __init__(self, system, name: str):
        self._system = system
        self._name = name
        self._mutex = None
        self._turn = self._desk = self._sender = None
        self._has_turn = False
        self._asked = False  # the request is out, and this process holds the sender mutex
        self._events = {}
        self._session_mark = None
        self.owner = False
        self.problem = ""
        self.request = SHOW

    def claim(self, argv) -> bool:
        """Become the owner, or ask the owner to act. False: this process has to end.

        When this returns True without ownership, ``problem`` says why, or this is a
        ``--check`` start, which only reads.
        """
        try:
            self._mutex = self._system.mutex(self._name)
            self._turn = self._system.mutex(self._name + "-turn")
            self._desk = self._system.mutex(self._name + "-desk")
            self._sender = self._system.mutex(self._name + "-sender")
            if self._system.wait([self._mutex], 0) is not None:
                self._become_owner()
                return True
            if "--check" in argv:
                return True
            self.request = LOCK if "--lock" in argv else SHOW
            if not self._owner_in_this_session():
                if not self.owner:
                    self.problem = OTHER_SESSION
                return True
            self._system.let_others_take_the_foreground()
            return self.wait_for_answer(ANSWER_SECONDS)
        except AccessDenied:
            self.problem = DENIED
            return True

    def ask_to_close(self) -> None:
        """Take the data over from another Windows session: its window cannot lock this one.

        Only for a start that really locks. ``claim`` cannot know that, because the setting
        may be read only after the checks in ``main()``. Afterwards this process is the
        owner, or ``problem`` says why not.
        """
        self.request = CLOSE
        try:
            self._system.let_others_take_the_foreground()
            self.wait_for_answer(ANSWER_SECONDS)
        except AccessDenied:
            self.problem = DENIED

    def wait_for_answer(self, seconds: float) -> bool:
        """Send the request, once, and wait. False: the owner did it, so this process ends.

        Without an answer the request stays open. Call this again to go on waiting, or
        ``withdraw`` to give up.
        """
        deadline = time.monotonic() + seconds
        if not self._asked and not self._ask(deadline):
            return True
        done = self._event(self.request + " done")
        # The answer counts first: the owner may have ended right after it.
        answer = self._system.wait([done, self._mutex], _left(deadline))
        if answer is None:
            self.problem = SILENT
            return True
        self.withdraw()
        if answer == 1:
            self._become_owner()
        elif self.request == CLOSE:
            self.problem = OTHER_SESSION  # it stays open, because its page is locked
        else:
            return False
        return True

    def _get(self, mutex, deadline: float) -> bool:
        """Wait for ``mutex``. False: nobody answered, or this process is the owner now."""
        free = self._system.wait([self._mutex, mutex], _left(deadline))
        if free == 0:
            self.withdraw()
            self._become_owner()
        elif free is None:
            self.problem = SILENT
        return free == 1

    def _ask(self, deadline: float) -> bool:
        """Send the request. False: became the owner, or another request is still busy."""
        if not self._has_turn:
            if not self._get(self._turn, deadline):
                return False
            self._has_turn = True
        if not self._get(self._desk, deadline):
            return False
        try:
            for kind in (SHOW, LOCK, CLOSE):
                self._system.wait([self._event(kind)], 0)
                self._system.wait([self._event(kind + " done")], 0)
            # Free: its last holder had the turn before, and the owner needs the desk.
            self._system.wait([self._sender], 0)
            self._asked = True
            self._system.set(self._event(self.request))
        finally:
            self._system.release(self._desk)
        return True

    def withdraw(self) -> None:
        """Take back a request that the owner has not accepted yet. Never waits."""
        if self._asked:
            self._asked = False
            self._system.wait([self._event(self.request)], 0)
            self._system.release(self._sender)
        if self._has_turn:
            self._has_turn = False
            self._system.release(self._turn)

    def _answer(self, kind: str, action) -> None:
        """Do what a waiting start asked for, if it did, and tell it."""
        if self._system.wait([self._desk], 0) is None:
            return  # a start is just sending: next time
        try:
            if self._system.wait([self._event(kind)], 0) is None:
                return
            if self._system.wait([self._sender], 0) is not None:
                self._system.release(self._sender)
                return  # that start gave up or crashed
            if action():
                self._system.set(self._event(kind + " done"))
        finally:
            self._system.release(self._desk)

    def _owner_in_this_session(self) -> bool:
        mark = f"{self._name}-session-{self._system.session()}"
        for _ in range(20):
            if self._system.event_exists(mark):
                return True
            # The owner may have started this very moment, or may be closing.
            if self._system.wait([self._mutex], 0.1) is not None:
                self._become_owner()
                return False
        return False

    def _become_owner(self) -> None:
        self.owner = True
        self.problem = ""
        self._session_mark = self._system.event(f"{self._name}-session-{self._system.session()}")
        for kind in (SHOW, LOCK, CLOSE):
            self._event(kind)

    def _event(self, kind: str):
        if kind not in self._events:
            self._events[kind] = self._system.event(f"{self._name}-{kind}")
        return self._events[kind]

    def release(self) -> None:
        """Give up ownership early. After this the process must not write any data."""
        if self.owner:
            self.owner = False
            self._system.release(self._mutex)
            self._mutex = None

    def serve(self, root, *, show, lock, close) -> None:
        """Answer later starts from the window's own thread, until the window closes.

        ``lock`` and ``close`` return True when they are done, so the other process can
        end. After False this app is closing, and the other process becomes the owner.
        """
        if not self.owner:
            return
        actions = {SHOW: show, LOCK: lock, CLOSE: close}
        jobs = []

        def poll():
            jobs.clear()
            for kind, action in actions.items():
                self._answer(kind, action)
            try:
                jobs.append(root.after(POLL_MS, poll))
            except tk.TclError:
                pass  # the action closed the window

        def stop(event):
            if event.widget is root and jobs:
                root.after_cancel(jobs.pop())

        root.bind("<Destroy>", stop, add="+")
        jobs.append(root.after(POLL_MS, poll))


# None: not started through app/main.py (tests, scripts, server) or not on Windows.
_current = None


def claim() -> None:
    """Call first in ``app/main.py``. Ends the process when another copy took over."""
    global _current
    if os.name != "nt":
        return
    instance = Instance(WindowsSystem(), object_name(data_root()))
    _current = instance
    if not instance.claim(sys.argv):
        raise SystemExit(0)


def current():
    return _current


def may_change_data() -> bool:
    return _current is None or _current.owner


def release() -> None:
    if _current is not None:
        _current.release()
