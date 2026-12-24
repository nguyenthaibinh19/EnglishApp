"""EXPERIMENT (v1.8.0 MSIX spike). Which distribution this process is: direct or store.

Two independent facts have to agree: what the build says (``distribution`` in
build_manifest.json) and what Windows says (the package identity of this process).
Imported before ``config``. Changes nothing except, in the Store build, where
``APPDATA`` points for this process.
"""

from __future__ import annotations

import json
import os
import sys

DIRECT, STORE = "direct", "store"
STORE_PACKAGE_NAMES = ("LangStudyGuard.Spike",)  # Partner Center gives the real one
_APPMODEL_ERROR_NO_PACKAGE = 15700
_direct_appdata = ""


class DistributionMismatch(RuntimeError):
    pass


def package_family_name() -> str:
    """The identity Windows gave this process, or empty."""
    if os.name != "nt":
        return ""
    import ctypes

    size = ctypes.c_uint32(0)
    call = ctypes.windll.kernel32.GetCurrentPackageFamilyName
    if call(ctypes.byref(size), None) == _APPMODEL_ERROR_NO_PACKAGE:
        return ""
    text = ctypes.create_unicode_buffer(size.value)
    if call(ctypes.byref(size), text):
        raise DistributionMismatch("Windows did not give the package identity")
    return text.value


def declared() -> str:
    """What the build says. A build without the field is a direct one, as v1.7.0 is."""
    if not getattr(sys, "frozen", False):
        return DIRECT
    path = os.path.join(getattr(sys, "_MEIPASS", ""), "build_manifest.json")
    try:
        with open(path, encoding="utf-8") as handle:
            value = json.load(handle).get("distribution", DIRECT)
    except (OSError, ValueError, AttributeError) as error:
        raise DistributionMismatch("the build manifest cannot be read") from error
    if value not in (DIRECT, STORE):
        raise DistributionMismatch(f"unknown distribution {value!r}")
    return value


def decide(says: str, family: str) -> str:
    """Pure rule, tested without Windows. Any disagreement stops the app."""
    if says == DIRECT and not family:
        return DIRECT
    if says == STORE and family.rpartition("_")[0] in STORE_PACKAGE_NAMES:
        return STORE
    raise DistributionMismatch(f"build says {says}, Windows says {family or 'no package'}")


_current = None


def current() -> str:
    global _current
    if _current is None:
        _current = decide(declared(), package_family_name())
    return _current


def is_store() -> bool:
    return current() == STORE


def local_state() -> str:
    """The supported per-package folder. Not redirected, removed by an uninstall."""
    from winrt.windows.storage import ApplicationData

    return ApplicationData.current.local_folder.path


def enter() -> str:
    """Call first. In the Store build every existing path rule then works unchanged,
    because "production AppData" itself is the package's own folder."""
    global _direct_appdata
    if is_store():
        _direct_appdata = os.environ.get("APPDATA") or ""
        os.environ["APPDATA"] = local_state()
    return current()


def direct_data_root() -> str:
    """Where the direct app of this Windows user keeps its data. Read only."""
    return os.path.join(_direct_appdata, "langstudyguard") if _direct_appdata else ""


def direct_app_running() -> bool:
    """v1.7.0 and later hold a mutex named after their data folder."""
    if not is_store() or not direct_data_root():
        return False
    import ctypes

    import single_instance

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenMutexW.restype = ctypes.c_void_p
    kernel.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    name = single_instance.object_name(direct_data_root())
    handle = kernel.OpenMutexW(0x00100000, False, name)
    if handle:
        kernel.CloseHandle(handle)
        return True
    return ctypes.get_last_error() != 2  # anything but "not found" counts as running


_direct_mutex = None


def take_direct_place() -> bool:
    """Hold the direct app's name while the Store app runs. False: a direct app has it.

    v1.7.0 then finds an owner and does not open a second lock or study window.
    """
    global _direct_mutex
    if not is_store() or not direct_data_root():
        return True
    import ctypes

    import single_instance

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.CreateMutexW(None, False, single_instance.object_name(direct_data_root()))
    if not handle:
        return False
    if kernel.WaitForSingleObject(handle, 0) not in (0, 0x80):  # got it, or its owner died
        kernel.CloseHandle(handle)
        return False
    _direct_mutex = handle
    return True
