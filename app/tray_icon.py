"""The fox in the Windows notification area. Elsewhere ``add`` returns None.

Windows sends clicks to a hidden window that belongs to the Tk thread, so Tk's own loop
delivers them. The window procedure must not call Tk: it can run while Tk holds its lock.
It only notes the event, and a Tk timer acts on it.
"""

from __future__ import annotations

import logging
import os
import sys
import tkinter as tk
from collections import deque

import brand

_LOGGER = logging.getLogger(__name__)

POLL_MS = 100
_WM_TRAY = 0x8000 + 1  # WM_APP + 1
_CLICKS = {0x0202: "open", 0x0205: "menu"}  # left and right button up


def add(root: tk.Misc, tooltip: str, on_open, on_menu):
    """Show the icon. ``on_menu`` gets the pointer's place. None when Windows refuses."""
    if sys.platform != "win32":
        return None
    try:
        return TrayIcon(root, tooltip, on_open, on_menu)
    except (OSError, AttributeError) as error:
        _LOGGER.warning("Notification icon was not added: %s", error)
        return None


class TrayIcon:
    def __init__(self, root: tk.Misc, tooltip: str, on_open, on_menu):
        import ctypes
        from ctypes import wintypes

        self._root = root
        self._actions = {"open": on_open, "menu": on_menu}
        self._events = deque()
        self._job = None
        self._ctypes = ctypes
        self._window = self._icon = None
        self._user32 = user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._shell32 = ctypes.WinDLL("shell32", use_last_error=True)

        result = ctypes.c_ssize_t
        procedure = ctypes.WINFUNCTYPE(
            result, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        )

        class WindowClass(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", procedure),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        class IconData(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128),
                ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256),
                ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16),
                ("hBalloonIcon", wintypes.HICON),
            ]

        for function, returns, arguments in (
            (kernel32.GetModuleHandleW, wintypes.HMODULE, [wintypes.LPCWSTR]),
            (user32.RegisterClassW, wintypes.ATOM, [ctypes.POINTER(WindowClass)]),
            (user32.UnregisterClassW, wintypes.BOOL, [wintypes.LPCWSTR, wintypes.HINSTANCE]),
            (
                user32.CreateWindowExW,
                wintypes.HWND,
                [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
                + [ctypes.c_int] * 4
                + [wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID],
            ),
            (
                user32.DefWindowProcW,
                result,
                [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM],
            ),
            (user32.DestroyWindow, wintypes.BOOL, [wintypes.HWND]),
            (user32.RegisterWindowMessageW, wintypes.UINT, [wintypes.LPCWSTR]),
            (user32.SetForegroundWindow, wintypes.BOOL, [wintypes.HWND]),
            (
                user32.CreateIconFromResourceEx,
                wintypes.HICON,
                [ctypes.c_char_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                + [ctypes.c_int] * 2
                + [wintypes.UINT],
            ),
            (user32.DestroyIcon, wintypes.BOOL, [wintypes.HICON]),
            (
                self._shell32.Shell_NotifyIconW,
                wintypes.BOOL,
                [wintypes.DWORD, ctypes.POINTER(IconData)],
            ),
        ):
            function.restype, function.argtypes = returns, arguments

        # Explorer sends this when it starts again and has forgotten every icon.
        taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")

        def on_message(window, message, wparam, lparam):
            if message == _WM_TRAY:
                event = _CLICKS.get(lparam & 0xFFFF)
                if event:
                    self._events.append(event)
                return 0
            if message == taskbar_created:
                self._events.append("again")
            return user32.DefWindowProcW(window, message, wparam, lparam)

        self._procedure = procedure(on_message)  # Windows keeps no reference to it
        self._module = kernel32.GetModuleHandleW(None)
        self._class_name = f"LangStudyGuardTray{os.getpid()}"
        window_class = WindowClass(
            lpfnWndProc=self._procedure,
            hInstance=self._module,
            lpszClassName=self._class_name,
        )
        if not user32.RegisterClassW(ctypes.byref(window_class)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self._window = user32.CreateWindowExW(
                0, self._class_name, brand.NAME, 0, 0, 0, 0, 0, None, None, self._module, None
            )
            if not self._window:
                raise ctypes.WinError(ctypes.get_last_error())
            self._icon = self._load_icon()
            self._data = IconData(
                cbSize=ctypes.sizeof(IconData),
                hWnd=self._window,
                uID=1,
                uFlags=0x1 | 0x2 | 0x4,  # message, icon, tip
                uCallbackMessage=_WM_TRAY,
                hIcon=self._icon,
                szTip=tooltip[:127],
            )
            if not self._notify(0):  # NIM_ADD
                raise OSError("the notification area did not accept the icon")
        except OSError:
            self._release()
            raise
        root.bind("<Destroy>", self._on_destroy, add="+")
        self._job = root.after(POLL_MS, self._poll)

    def _load_icon(self):
        with open(brand.asset_path("icon.png"), "rb") as file:
            picture = file.read()
        # Since Vista an icon resource may be a PNG file as it is.
        icon = self._user32.CreateIconFromResourceEx(
            picture, len(picture), True, 0x00030000, 0, 0, 0
        )
        if not icon:
            raise self._ctypes.WinError(self._ctypes.get_last_error())
        return icon

    def _notify(self, action: int) -> bool:
        return bool(self._shell32.Shell_NotifyIconW(action, self._ctypes.byref(self._data)))

    def say(self, title: str, text: str) -> None:
        """One Windows notification from the icon."""
        self._data.uFlags |= 0x10  # NIF_INFO
        self._data.szInfoTitle, self._data.szInfo = title[:63], text[:255]
        self._notify(1)  # NIM_MODIFY
        self._data.uFlags &= ~0x10

    def take_foreground(self) -> None:
        """A menu closes on an outside click only if this program is in the foreground."""
        self._user32.SetForegroundWindow(self._window)

    def _poll(self) -> None:
        self._job = self._root.after(POLL_MS, self._poll)
        while self._events:
            event = self._events.popleft()
            if event == "again":
                self._notify(0)
            elif event == "menu":
                self._actions[event](self._root.winfo_pointerx(), self._root.winfo_pointery())
            else:
                self._actions[event]()

    def _on_destroy(self, event) -> None:
        if event.widget is self._root:
            self.remove()

    def remove(self) -> None:
        if self._window is None:
            return
        if self._job is not None:
            try:
                self._root.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self._notify(2)  # NIM_DELETE
        self._release()

    def _release(self) -> None:
        if self._window:
            self._user32.DestroyWindow(self._window)
        if self._icon:
            self._user32.DestroyIcon(self._icon)
        self._window = self._icon = None
        self._user32.UnregisterClassW(self._class_name, self._module)
