"""What the fox needs to know about Windows. Other systems get harmless answers."""

from __future__ import annotations

import logging
import sys
import tkinter as tk

_LOGGER = logging.getLogger(__name__)

_ACCEPTS_NOTIFICATIONS = 5  # QUNS_ACCEPTS_NOTIFICATIONS
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080  # no taskbar button, not in Alt+Tab
_WS_EX_NOACTIVATE = 0x08000000


def _user32():
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    return user32


def may_interrupt() -> bool:
    """False in a full-screen app, a presentation, or while Windows itself is locked."""
    if sys.platform != "win32":
        return True
    import ctypes

    state = ctypes.c_int(0)
    failed = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return not failed and state.value == _ACCEPTS_NOTIFICATIONS


def idle_seconds() -> float:
    """Time since the last key press or mouse movement in this Windows session."""
    if sys.platform != "win32":
        return 0.0
    import ctypes
    from ctypes import wintypes

    class LastInput(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    last = LastInput(ctypes.sizeof(LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
        return 0.0
    # Both clocks are 32 bit and start again after 49 days.
    now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
    return ((now - last.dwTime) & 0xFFFFFFFF) / 1000


def work_area(window: tk.Misc) -> tuple[int, int, int]:
    """Left, top and right of the main screen, without the taskbar."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        area = wintypes.RECT()
        get_work_area = 0x0030
        if ctypes.windll.user32.SystemParametersInfoW(get_work_area, 0, ctypes.byref(area), 0):
            return area.left, area.top, area.right
    return 0, 0, window.winfo_screenwidth()


def never_take_focus(window: tk.Toplevel) -> None:
    """Showing or clicking ``window`` leaves the keyboard where it is. Call while hidden."""
    if sys.platform != "win32":
        return
    user32 = _user32()
    handle = int(window.wm_frame(), 16)
    style = user32.GetWindowLongW(handle, _GWL_EXSTYLE)
    user32.SetWindowLongW(handle, _GWL_EXSTYLE, style | _WS_EX_NOACTIVATE | _WS_EX_TOOLWINDOW)


def foreground_window() -> int:
    """The window the learner is working in, or 0."""
    return int(_user32().GetForegroundWindow() or 0) if sys.platform == "win32" else 0


def return_to(handle: int) -> None:
    """Give the keyboard back to the window from ``foreground_window``."""
    if handle and sys.platform == "win32":
        _user32().SetForegroundWindow(handle)
