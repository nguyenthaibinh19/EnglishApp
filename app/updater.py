"""Báo và cài bản mới từ GitHub Releases khi người dùng mở app.

Chỉ chạy trong file .exe. Máy dev (`python main.py`) không tự thay file.
"""

import json
import os
import subprocess
import sys
import tempfile
import urllib.request

import tkinter as tk
from tkinter import messagebox, ttk

import brand
import config
import ui_common

# Bản onefile thường ~28 MB. Nhỏ hơn mức này gần như chắc là HTML lỗi / tải dở.
_MIN_EXE_BYTES = 8 * 1024 * 1024
# Zip chứa exe; nhỏ hơn mức này gần như không phải bản phát hành thật.
_MIN_ZIP_BYTES = 5 * 1024 * 1024


def parse_version(value: str) -> tuple:
    numbers = []
    for piece in str(value or "").strip().lstrip("vV").split("."):
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        if digits:
            numbers.append(int(digits))
    return tuple(numbers)


def is_newer(remote: str, local: str) -> bool:
    left = parse_version(remote)
    right = parse_version(local)
    width = max(len(left), len(right))
    left = left + (0,) * (width - len(left))
    right = right + (0,) * (width - len(right))
    return left > right


def _latest_release() -> dict:
    url = f"https://api.github.com/repos/{config.UPDATE_REPO}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "langstudyguard",
        },
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Phản hồi không hợp lệ.")
    return payload


def _pick_asset(release: dict) -> tuple:
    """Trả về (download_url, expected_size, kind) — ưu tiên zip, rồi exe."""
    assets = release.get("assets") or []
    zip_preferred = None
    zip_fallback = None
    exe_preferred = None
    exe_fallback = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").lower()
        url = str(asset.get("browser_download_url") or "")
        if not url:
            continue
        size = int(asset.get("size") or 0)
        item = (url, size)
        if name.endswith(".zip"):
            if name == "langstudyguard.zip":
                zip_preferred = item
            elif zip_fallback is None:
                zip_fallback = item
        elif name.endswith(".exe"):
            if name == "langstudyguard.exe":
                exe_preferred = item
            elif exe_fallback is None:
                exe_fallback = item
    if zip_preferred or zip_fallback:
        url, size = zip_preferred or zip_fallback
        return url, size, "zip"
    if exe_preferred or exe_fallback:
        url, size = exe_preferred or exe_fallback
        return url, size, "exe"
    return "", 0, ""


def updates_allowed() -> bool:
    """RC smoke / local candidate must never trigger the production auto-updater."""
    import app_environment
    import distribution

    if distribution.is_store():
        return False  # the Store installs every update
    identity = config.environment_identity()
    if getattr(identity, "rc_smoke", False):
        return False
    if getattr(identity, "local_candidate", False):
        return False
    if getattr(identity, "isolated_rc", False):
        return False
    if app_environment.is_release_candidate_smoke(frozen=config.is_frozen()):
        return False
    try:
        from local_candidate import is_local_candidate

        if is_local_candidate(frozen=config.is_frozen()):
            return False
    except Exception:
        pass
    try:
        from learning_runtime import is_isolated_rc

        if is_isolated_rc(frozen=config.is_frozen()):
            return False
    except Exception:
        pass
    return True


# An update that was found or accepted while a session was locked. It waits here until
# the session ends; closing the app forgets it, and the next start looks again.
_deferred = None


def session_locked(window: tk.Misc) -> bool:
    """True while the locked study page is on this window, also behind a child window."""
    guard = getattr(window, "_screen_guard", None)
    return guard is not None and guard.locks_the_user()


def _defer(found) -> None:
    global _deferred
    _deferred = found


def offer_deferred(window: tk.Misc, on_closed=None) -> bool:
    """Offer an update that waited for a locked session. Call after the session ended.

    Returns False when nothing waits. Otherwise ``on_closed`` runs when the learner
    declines or the update fails; after a successful one the app closes by itself.
    """
    if _deferred is None or not updates_allowed() or session_locked(window):
        return False
    found = _deferred
    _defer(None)
    _offer(window, *found, on_closed=on_closed)
    return True


def prompt_if_needed(window: tk.Misc):
    """Hỏi cập nhật nếu GitHub có bản mới hơn bản đang chạy."""
    if not updates_allowed():
        return

    def work():
        release = _latest_release()
        tag = str(release.get("tag_name") or "")
        if not is_newer(tag, config.APP_VERSION):
            return None
        url, size, kind = _pick_asset(release)
        if not url:
            return None
        return tag, url, size, kind

    def show(found):
        if not found:
            return
        try:
            if not window.winfo_exists():
                return
        except tk.TclError:
            return
        tag, url, size, kind = found
        _offer(window, tag, url, size, kind)

    def failed(_error):
        return

    ui_common.run_async(window, work, show, failed)


def _set_topmost(window, enabled: bool):
    try:
        window.attributes("-topmost", enabled)
    except tk.TclError:
        pass


def _offer(window, tag: str, url: str, expected_size: int = 0, kind: str = "exe", on_closed=None):
    found = (tag, url, expected_size, kind)
    if session_locked(window):
        _defer(found)
        return
    _set_topmost(window, False)

    agreed = False
    try:
        agreed = bool(
            messagebox.askyesno(
                brand.NAME,
                config.ui(
                    f"Đã có phiên bản mới {tag}.\n\n"
                    "Bấm Có để cập nhật. App sẽ tự mở lại khi xong.",
                    f"A new version, {tag}, is available.\n"
                    "\n"
                    "Choose Yes to update. The app reopens when it is done.",
                ),
                parent=window,
            )
        )
    except tk.TclError:
        agreed = False

    if session_locked(window):
        # A session was locked while the question was open.
        if agreed:
            _defer(found)
        return
    if not agreed:
        _set_topmost(window, True)
        if on_closed is not None:
            on_closed()
        return
    _download_and_restart(window, found, on_closed)


def _assert_exe(path: str) -> None:
    if not os.path.isfile(path) or os.path.getsize(path) < _MIN_EXE_BYTES:
        raise OSError(
            config.ui(
                "Bản cập nhật tải về bị lỗi. Hãy thử lại sau.",
                "The update did not download correctly. Please try again later.",
            )
        )
    with open(path, "rb") as handle:
        if handle.read(2) != b"MZ":
            raise OSError(
                config.ui(
                    "Bản cập nhật tải về bị lỗi. Hãy thử lại sau.",
                    "The update did not download correctly. Please try again later.",
                )
            )


def _extract_exe_from_zip(zip_path: str, dest_exe: str) -> str:
    import zipfile

    with zipfile.ZipFile(zip_path, "r") as archive:
        names = [name for name in archive.namelist() if name.lower().endswith(".exe")]
        if not names:
            raise OSError(
                config.ui(
                    "Bản cập nhật tải về bị lỗi. Hãy thử lại sau.",
                    "The update did not download correctly. Please try again later.",
                )
            )
        preferred = next(
            (name for name in names if os.path.basename(name).lower() == "langstudyguard.exe"),
            names[0],
        )
        if os.path.isfile(dest_exe):
            try:
                os.remove(dest_exe)
            except OSError:
                pass
        with archive.open(preferred) as source, open(dest_exe, "wb") as target:
            while True:
                chunk = source.read(1024 * 256)
                if not chunk:
                    break
                target.write(chunk)
            target.flush()
            os.fsync(target.fileno())
    _assert_exe(dest_exe)
    return dest_exe


def _download_release(url: str, expected_size: int = 0, kind: str = "exe") -> str:
    """Tải zip hoặc exe về thư mục tạm; luôn trả về đường dẫn file .exe sẵn sàng cài."""
    folder = tempfile.gettempdir()
    kind = (kind or "exe").lower()
    suffix = ".zip" if kind == "zip" else ".exe"
    final_path = os.path.join(folder, f"langstudyguard-update{suffix}")
    partial_path = final_path + ".partial"
    if os.path.isfile(partial_path):
        try:
            os.remove(partial_path)
        except OSError:
            pass

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "langstudyguard",
            "Accept": "application/octet-stream",
        },
    )
    with urllib.request.urlopen(request, timeout=180) as response, open(partial_path, "wb") as handle:
        header_size = response.headers.get("Content-Length")
        declared = expected_size or (int(header_size) if header_size and header_size.isdigit() else 0)
        written = 0
        while True:
            chunk = response.read(1024 * 256)
            if not chunk:
                break
            handle.write(chunk)
            written += len(chunk)
        handle.flush()
        os.fsync(handle.fileno())

    minimum = _MIN_ZIP_BYTES if kind == "zip" else _MIN_EXE_BYTES
    if written < minimum:
        try:
            os.remove(partial_path)
        except OSError:
            pass
        raise OSError(
            config.ui(
                "Tải bản cập nhật chưa xong. Hãy kiểm tra mạng rồi thử lại.",
                "The update did not finish downloading. Check your internet and try "
                "again.",
            )
        )
    if declared and abs(written - declared) > 1024:
        try:
            os.remove(partial_path)
        except OSError:
            pass
        raise OSError(
            config.ui(
                "Tải bản cập nhật chưa xong. Hãy kiểm tra mạng rồi thử lại.",
                "The update did not finish downloading. Check your internet and try "
                "again.",
            )
        )

    if os.path.isfile(final_path):
        try:
            os.remove(final_path)
        except OSError:
            pass
    os.replace(partial_path, final_path)

    if kind == "zip":
        exe_path = os.path.join(folder, "langstudyguard-update.exe")
        return _extract_exe_from_zip(final_path, exe_path)

    _assert_exe(final_path)
    return final_path


def _download_and_restart(window, found: tuple, on_closed=None):
    _tag, url, expected_size, kind = found
    dialog = tk.Toplevel(window)
    dialog.title(brand.NAME)
    dialog.resizable(False, False)
    dialog.transient(window)
    try:
        dialog.attributes("-topmost", True)
    except tk.TclError:
        pass
    frame = ttk.Frame(dialog, padding=16)
    frame.pack()
    label = ttk.Label(frame, text=config.ui("Đang tải bản mới…", "Downloading the new version…"))
    label.pack(anchor="w")
    bar = ttk.Progressbar(frame, mode="indeterminate", length=320)
    bar.pack(fill=tk.X, pady=(8, 0))
    bar.start(12)
    dialog.update_idletasks()
    cancelled = []

    def cancel():
        cancelled.append(True)
        dialog.destroy()
        if on_closed is not None:
            on_closed()

    dialog.protocol("WM_DELETE_WINDOW", cancel)

    def interrupted() -> bool:
        """True when the result must not be used now: cancelled, or a session was locked."""
        if cancelled:
            return True
        # Opening the study page clears the window, so the dialog can be gone already.
        cleared = not dialog.winfo_exists()
        if not cleared:
            dialog.destroy()
        if not cleared and not session_locked(window):
            return False
        _defer(found)  # installing closes the app, so ask again after the session
        offer_deferred(window, on_closed)
        return True

    def work():
        return _download_release(url, expected_size, kind)

    def ok(path):
        if interrupted():
            return
        try:
            _swap_and_restart(path)
        except OSError as error:
            messagebox.showerror(
                brand.NAME,
                config.ui(f"Không cài được bản mới:\n{error}", f"Couldn't install the update:\n{error}"),
                parent=window,
            )
            _set_topmost(window, True)
            if on_closed is not None:
                on_closed()
            return
        window.destroy()

    def failed(error):
        if interrupted():
            return
        messagebox.showerror(
            brand.NAME,
            config.ui(f"Không tải được bản mới:\n{error}", f"Couldn't download the update:\n{error}"),
            parent=window,
        )
        _set_topmost(window, True)
        if on_closed is not None:
            on_closed()

    ui_common.run_async(window, work, ok, failed)


def _swap_and_restart(downloaded: str):
    """Thoát app, rồi để PowerShell ghi đè file exe đang chạy và mở lại."""
    if not updates_allowed():
        raise OSError(
            config.ui(
                "Bản RC không được ghi đè bản production qua updater.",
                "RC smoke must not replace the production install via the updater.",
            )
        )
    destination = config.installed_exe() if config.is_frozen() else os.path.abspath(sys.executable)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    if not os.path.isfile(downloaded) or os.path.getsize(downloaded) < _MIN_EXE_BYTES:
        raise OSError(
            config.ui(
                "Bản cập nhật tải về bị lỗi. Hãy thử lại sau.",
                "The update did not download correctly. Please try again later.",
            )
        )
    script = os.path.join(tempfile.gettempdir(), "langstudyguard-update.ps1")
    with open(script, "w", encoding="utf-8") as handle:
        handle.write(
            "$processId = [int]$args[0]\n"
            "$source = $args[1]\n"
            "$destination = $args[2]\n"
            "Wait-Process -Id $processId -ErrorAction SilentlyContinue\n"
            "Start-Sleep -Milliseconds 800\n"
            "$deadline = (Get-Date).AddSeconds(45)\n"
            "$copied = $false\n"
            "do {\n"
            "  try {\n"
            "    Copy-Item -LiteralPath $source -Destination $destination -Force -ErrorAction Stop\n"
            "    $copied = $true\n"
            "    break\n"
            "  } catch {\n"
            "    if ((Get-Date) -gt $deadline) { throw }\n"
            "    Start-Sleep -Milliseconds 500\n"
            "  }\n"
            "} while ($true)\n"
            "if (-not $copied) { throw 'Copy failed' }\n"
            "$destSize = (Get-Item -LiteralPath $destination).Length\n"
            "$srcSize = (Get-Item -LiteralPath $source).Length\n"
            "if ($destSize -ne $srcSize) { throw \"Size mismatch: $destSize vs $srcSize\" }\n"
            "Unblock-File -LiteralPath $destination -ErrorAction SilentlyContinue\n"
            "# Chờ Defender / antivirus nhả file trước khi mở.\n"
            "Start-Sleep -Seconds 2\n"
            "# Without this the new exe looks for the old one's deleted temp folder.\n"
            "$env:PYINSTALLER_RESET_ENVIRONMENT = '1'\n"
            "$started = $false\n"
            "foreach ($delay in 0, 1500, 3000) {\n"
            "  if ($delay -gt 0) { Start-Sleep -Milliseconds $delay }\n"
            "  try {\n"
            "    Start-Process -FilePath $destination -ErrorAction Stop\n"
            "    $started = $true\n"
            "    break\n"
            "  } catch {\n"
            "    continue\n"
            "  }\n"
            "}\n"
            "if (-not $started) { throw 'Could not start updated app' }\n"
            "Remove-Item -LiteralPath $source -Force -ErrorAction SilentlyContinue\n"
            "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue\n"
        )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            script,
            str(os.getpid()),
            downloaded,
            destination,
        ],
        creationflags=flags,
        close_fds=True,
    )
