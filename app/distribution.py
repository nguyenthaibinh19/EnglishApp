"""Which distribution this process is: the direct download or the Microsoft Store (ADR-031).

Two independent facts have to agree: what the build says (``distribution`` and
``package_name`` in build_manifest.json) and what Windows says (the package that holds this
EXE). Imported before ``config``. Other modules ask this one and never look for a package
themselves.
"""

from __future__ import annotations

import json
import os
import sys

DIRECT, STORE = "direct", "store"

_NO_PACKAGE = 15700  # APPMODEL_ERROR_NO_PACKAGE
_BUFFER_TOO_SMALL = 122

_current = None
_direct_appdata = ""


class DistributionMismatch(RuntimeError):
    """The build and Windows disagree. Nothing may be opened, updated or registered."""


def _ask_windows(function: str) -> str:
    """One text fact about the package of this process, or empty without a package."""
    import ctypes

    call = getattr(ctypes.WinDLL("kernel32"), function)
    call.argtypes = [ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p]
    call.restype = ctypes.c_long
    size = ctypes.c_uint32(0)
    code = call(ctypes.byref(size), None)
    if code == _NO_PACKAGE:
        return ""
    if code != _BUFFER_TOO_SMALL:
        raise DistributionMismatch(f"{function} failed ({code})")
    text = ctypes.create_unicode_buffer(size.value)
    code = call(ctypes.byref(size), text)
    if code:
        raise DistributionMismatch(f"{function} failed ({code})")
    return text.value


def installed_package() -> str:
    """The name of the package that contains this EXE, or empty.

    A direct EXE that some other packaged program started is still a direct one.
    """
    if os.name != "nt":
        return ""
    family = _ask_windows("GetCurrentPackageFamilyName")
    if not family:
        return ""
    folder = os.path.normcase(_ask_windows("GetCurrentPackagePath")).rstrip("\\") + "\\"
    if not os.path.normcase(os.path.abspath(sys.executable)).startswith(folder):
        return ""
    return family.rpartition("_")[0]


def declared() -> tuple[str, str]:
    """What the build says: the distribution and, for the Store, the package name.

    A build that says nothing is a direct one, as every version up to v1.7.0 is.
    """
    if not getattr(sys, "frozen", False):
        return DIRECT, ""
    try:
        with open(
            os.path.join(getattr(sys, "_MEIPASS", ""), "build_manifest.json"), encoding="utf-8"
        ) as handle:
            manifest = json.load(handle)
        return (
            str(manifest.get("distribution") or DIRECT),
            str(manifest.get("package_name") or ""),
        )
    except (OSError, ValueError, AttributeError):
        return DIRECT, ""


def decide(says: str, expected_package: str, package: str) -> str:
    """The rule itself. Every disagreement stops the app."""
    if says == DIRECT and not package:
        return DIRECT
    if says == STORE and expected_package and package == expected_package:
        return STORE
    raise DistributionMismatch(f"build: {says}, Windows: {package or 'no package'}")


def current() -> str:
    global _current
    if _current is None:
        _current = decide(*declared(), installed_package())
    return _current


def is_store() -> bool:
    return current() == STORE


def _local_state() -> str:
    from winrt.windows.storage import ApplicationData

    return ApplicationData.current.local_folder.path


def enter() -> None:
    """Call before anything reads a data path.

    The Store app keeps everything in its own ``LocalState`` folder. ``APPDATA`` of this
    process points there, so each rule about the production folder protects it unchanged.
    The folder of the direct app is never a data folder of the Store app: Windows would let
    a package write into it when it exists.
    """
    global _direct_appdata
    if is_store() and not _direct_appdata:
        _direct_appdata = os.environ.get("APPDATA") or ""
        os.environ["APPDATA"] = _local_state()


def direct_data_root() -> str:
    """Where the direct app of this Windows user keeps its data. For the Store app only."""
    return os.path.join(_direct_appdata, "langstudyguard") if _direct_appdata else ""


def enter_or_stop() -> None:
    try:
        enter()
    except (DistributionMismatch, ImportError, OSError) as error:
        import ctypes

        # config cannot be read yet, so the language is not known.
        ctypes.windll.user32.MessageBoxW(
            None,
            "Bản cài LangStudyGuard này không đầy đủ. Hãy cài lại app.\n\n"
            "This copy of LangStudyGuard is not complete. Please install it again.\n\n"
            f"({error})",
            "LangStudyGuard",
            0x10,
        )
        raise SystemExit(2) from error
