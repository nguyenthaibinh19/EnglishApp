"""Shortcuts that let the learner find the app: Start Menu (Windows search) and desktop.

They open the app normally, without ``--lock``. The Startup shortcut is something else and
stays in ``install.register_startup``. An existing file is never replaced or removed here.

The link is written with the Windows shell interfaces, not with PowerShell: that is fast
enough for every start, and WScript.Shell loses letters of a user name such as "Nguyễn"
that are not in the Windows code page.
"""

from __future__ import annotations

import ctypes
import os
import tempfile
import uuid

import brand

_FILE_NAME = brand.NAME + ".lnk"
# In the install folder. The learner may delete the Start Menu shortcut; then it stays away.
_DONE_NAME = "start-menu-shortcut.done"

_CLSID_SHELL_LINK = "00021401-0000-0000-c000-000000000046"
_IID_SHELL_LINK = "000214f9-0000-0000-c000-000000000046"
_IID_PERSIST_FILE = "0000010b-0000-0000-c000-000000000046"
_FOLDER_DESKTOP = "b4bfcc3a-db2c-424c-b029-7fe99a87c641"
_FOLDER_PROGRAMS = "a77f5d77-2e2b-44c3-a6a2-aba601054a51"


def _guid(text: str):
    return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)


def _folder(folder_id: str) -> str:
    """Ask Windows: the desktop may be in OneDrive or on another drive."""
    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    get = shell32.SHGetKnownFolderPath
    get.restype = ctypes.HRESULT
    get.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
    free = ole32.CoTaskMemFree
    free.restype, free.argtypes = None, [ctypes.c_void_p]
    pointer = ctypes.c_void_p()
    try:
        get(_guid(folder_id), 0, None, ctypes.byref(pointer))
        return ctypes.wstring_at(pointer.value)
    finally:
        free(pointer)


def desktop_link() -> str:
    return os.path.join(_folder(_FOLDER_DESKTOP), _FILE_NAME)


def start_menu_link() -> str:
    return os.path.join(_folder(_FOLDER_PROGRAMS), _FILE_NAME)


def _save_link(path: str, target: str) -> None:
    """Write a .lnk file with IShellLinkW and IPersistFile. Raises OSError."""
    ole32 = ctypes.WinDLL("ole32")
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    create = ole32.CoCreateInstance
    create.restype = ctypes.HRESULT
    create.argtypes = [
        ctypes.c_char_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_char_p,
        ctypes.c_void_p,
    ]

    def method(index: int, name: str, *types):
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, *types)(index, name)

    query = method(0, "QueryInterface", ctypes.c_char_p, ctypes.c_void_p)
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong)(2, "Release")
    set_description = method(7, "SetDescription", ctypes.c_wchar_p)
    set_folder = method(9, "SetWorkingDirectory", ctypes.c_wchar_p)
    set_path = method(20, "SetPath", ctypes.c_wchar_p)
    save = method(6, "Save", ctypes.c_wchar_p, ctypes.c_int)

    # Negative when this thread already uses COM in another way, which is fine too.
    ready = ole32.CoInitializeEx(None, 2) >= 0
    link, file = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        create(
            _guid(_CLSID_SHELL_LINK), None, 1, _guid(_IID_SHELL_LINK), ctypes.byref(link)
        )
        set_path(link, target)
        set_folder(link, os.path.dirname(target))
        set_description(link, brand.NAME)
        query(link, _guid(_IID_PERSIST_FILE), ctypes.byref(file))
        save(file, path, 1)
    finally:
        for pointer in (file, link):
            if pointer:
                release(pointer)
        if ready:
            ole32.CoUninitialize()


def create(link: str, target: str) -> bool:
    """Make ``link`` when that name is free. False: something was there and is unchanged."""
    if os.path.lexists(link):
        return False
    with tempfile.TemporaryDirectory() as folder:
        draft = os.path.join(folder, _FILE_NAME)
        _save_link(draft, target)
        with open(draft, "rb") as file:
            content = file.read()
    os.makedirs(os.path.dirname(link), exist_ok=True)
    try:
        file = open(link, "xb")
    except FileExistsError:
        return False
    try:
        with file:
            file.write(content)
    except OSError:
        os.remove(link)  # ours, and incomplete
        raise
    return True


def add_to_start_menu_once(exe: str) -> None:
    """For an installed copy, also one that was updated from an older version."""
    done = os.path.join(os.path.dirname(exe), _DONE_NAME)
    if os.path.exists(done):
        return
    create(start_menu_link(), exe)
    with open(done, "w", encoding="utf-8"):
        pass
