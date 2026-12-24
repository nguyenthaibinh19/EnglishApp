"""Files made by an installation attempt, and their safe removal when it fails (ADR-023).

A path does not say whose file it is: another program or the learner may replace or edit
the file in the meantime. So the file itself is remembered, by its Windows file ID and its
content. ``remove`` checks both and deletes through one open handle. While that handle is
open nobody else can write, rename or replace the file, so nothing can change between the
check and the removal.
"""

from __future__ import annotations

import ctypes
import hashlib
import os
from typing import BinaryIO, Callable, NamedTuple

_READ = 0x80000000
_WRITE = 0x40000000
_DELETE = 0x00010000
_SHARE_READ = 1  # others may read, but not write, rename or delete
_CREATE_NEW = 1
_OPEN_EXISTING = 3
_OPEN_REPARSE_POINT = 0x00200000  # a link is never followed to another file
_FILE_DISPOSITION_INFO = 4


class OwnedFile(NamedTuple):
    path: str
    file_id: tuple[int, int]
    sha256: str


def _open(path: str, access: int, how: int) -> BinaryIO:
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.restype = ctypes.c_void_p
    create_file.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    handle = create_file(path, access, _SHARE_READ, None, how, _OPEN_REPARSE_POINT, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    descriptor = msvcrt.open_osfhandle(handle, os.O_BINARY)
    return os.fdopen(descriptor, "w+b" if access & _WRITE else "rb")


def _delete(file: BinaryIO) -> None:
    """Delete the open file itself, whatever its path says by now."""
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    set_information = kernel32.SetFileInformationByHandle
    set_information.restype = ctypes.c_int
    set_information.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32,
    ]
    yes = ctypes.c_ubyte(1)
    if not set_information(
        msvcrt.get_osfhandle(file.fileno()), _FILE_DISPOSITION_INFO, ctypes.byref(yes), 1
    ):
        raise ctypes.WinError(ctypes.get_last_error())


def _describe(path: str, file: BinaryIO) -> OwnedFile:
    status = os.fstat(file.fileno())
    file.seek(0)
    return OwnedFile(
        path, (status.st_dev, status.st_ino), hashlib.file_digest(file, "sha256").hexdigest()
    )


def create(path: str, write: Callable[[BinaryIO], None]) -> OwnedFile:
    """Make a new file. FileExistsError when the name is taken; that file is unchanged.

    When writing fails, the incomplete file is deleted before anyone else can change it.
    """
    with _open(path, _READ | _WRITE | _DELETE, _CREATE_NEW) as file:
        try:
            write(file)
            file.flush()
            os.fsync(file.fileno())
            return _describe(path, file)
        except BaseException:
            _delete(file)
            raise


def remove(owned: OwnedFile) -> bool:
    """Delete the file if it is still the one that was made. False: something is left there.

    A file that is in use or cannot be read counts as not ours.
    """
    try:
        with _open(owned.path, _READ | _DELETE, _OPEN_EXISTING) as file:
            if _describe(owned.path, file) != owned:
                return False
            _delete(file)
            return True
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False
