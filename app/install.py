"""Cài bản .exe lần đầu và từ chối ghi đè bản đã cài.

Chạy từ source (`python main.py`) thì prepare() không làm gì.
Bản đã cài mở bình thường và không tạo lại shortcut Startup.
Một file .exe khác không được ghi đè bản đã cài, không mở bản đó
và không tạo Startup. Shortcut Startup chỉ được tạo sau khi mã thoát
khẩn cấp cục bộ đã được xác nhận hoặc người học chọn không khóa màn hình,
và không sửa shortcut đã có.
"""

import os
import shutil
import subprocess
import sys

import brand
import config
import distribution
import single_instance


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def seed_vocab():
    """Tạo thư mục từng ngôn ngữ và chép bộ từ mẫu nếu chưa có."""
    config.ensure_language_data()


def _startup_dir() -> str:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return ""
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def _startup_link_name() -> str:
    return config.environment_identity().startup_link


def register_startup(exe_path: str):
    """Tạo shortcut Startup khi chưa có. Không sửa shortcut đã có hoặc shortcut khác.

    Staging/dev use a separate .lnk name and never touch the production
    ``langstudyguard.lnk`` (ADR-025).
    """
    if distribution.is_store():
        # A shortcut made by a package is real and would stay after an uninstall.
        raise OSError("The Store app does not use the Startup folder.")
    identity = config.environment_identity()
    # Non-production builds must not auto-register into Windows Startup.
    if identity.runtime_environment != "production":
        raise OSError(
            config.ui(
                "Bản staging/development không tự tạo shortcut Startup.",
                "Staging/development builds do not create a Startup shortcut.",
            )
        )
    startup = _startup_dir()
    if not startup:
        raise OSError("Không tìm thấy thư mục APPDATA.")

    os.makedirs(startup, exist_ok=True)
    link = os.path.join(startup, _startup_link_name())
    if os.path.isfile(link):
        raise OSError(
            config.ui(
                "Shortcut Startup đã có sẵn nên không thay đổi.",
                "A Startup shortcut already exists, so it was not changed.",
            )
        )
    try:
        descriptor = os.open(link, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        raise OSError(
            config.ui(
                "Shortcut Startup đã có sẵn nên không thay đổi.",
                "A Startup shortcut already exists, so it was not changed.",
            )
        ) from None
    os.close(descriptor)
    script = (
        "$shell = New-Object -ComObject WScript.Shell; "
        f"$sc = $shell.CreateShortcut({_ps_quote(link)}); "
        f"$sc.TargetPath = {_ps_quote(exe_path)}; "
        f"$sc.Arguments = '--lock'; "
        f"$sc.WorkingDirectory = {_ps_quote(os.path.dirname(exe_path))}; "
        "$sc.Description = 'langstudyguard'; "
        "$sc.WindowStyle = 1; "
        "$sc.Save()"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            check=True,
            creationflags=flags,
        )
    except Exception:
        try:
            os.remove(link)
        except OSError:
            pass
        raise


def _startup_link_path() -> str:
    startup = _startup_dir()
    if not startup:
        return ""
    return os.path.join(startup, _startup_link_name())


def _startup_link_exists() -> bool:
    link = _startup_link_path()
    return bool(link) and os.path.isfile(link)


def _notify_existing_installation() -> None:
    """Báo cho người dùng, không nêu mật khẩu hay dữ liệu cài đặt."""
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        messagebox.showinfo(
            brand.NAME,
            config.ui(
                "LangStudyGuard đã có sẵn trên máy này.\n"
                "\n"
                "Hãy mở bản đã cài. Bản bạn vừa mở sẽ không thay đổi gì.",
                "LangStudyGuard is already on this PC.\n"
                "\n"
                "Please open the installed copy. This one will not change anything.",
            ),
        )
    finally:
        root.destroy()


def _notify_existing_startup() -> None:
    """Dừng khi shortcut đã có. Không ghi đè và không nêu dữ liệu nhạy cảm."""
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        messagebox.showinfo(
            brand.NAME,
            config.ui(
                "LangStudyGuard đã được đặt để tự mở cùng Windows.\n"
                "\n"
                "Hãy mở bản đã cài. Bản bạn vừa mở sẽ không thay đổi gì.",
                "LangStudyGuard is already set to open with Windows.\n"
                "\n"
                "Please open the installed copy. This one will not change anything.",
            ),
        )
    finally:
        root.destroy()


def _copy_new_install(source: str, dest: str) -> None:
    """Tạo đúng một file mới. File đã có sẵn không bị xóa hay ghi đè."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    descriptor = None
    created = False
    committed = False
    try:
        descriptor = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        created = True
        with os.fdopen(descriptor, "wb") as target:
            descriptor = None
            with open(source, "rb") as incoming:
                shutil.copyfileobj(incoming, target)
            target.flush()
            os.fsync(target.fileno())
        source_size = os.path.getsize(source)
        if source_size <= 0 or os.path.getsize(dest) != source_size:
            raise OSError(
                config.ui(
                    "Cài đặt chưa xong. Hãy thử lại.",
                    "Installation did not finish. Please try again.",
                )
            )
        committed = True
    except FileExistsError:
        raise
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if created and not committed:
            try:
                os.remove(dest)
            except OSError:
                pass


def _discard_incomplete_install(dest: str, *, remove_startup_link: bool) -> None:
    try:
        os.remove(dest)
    except OSError:
        pass
    if not remove_startup_link:
        return
    startup = _startup_dir()
    if not startup:
        return
    try:
        os.remove(os.path.join(startup, _startup_link_name()))
    except OSError:
        pass


def register_startup_after_enrollment() -> bool:
    """Create a new Startup shortcut only after the emergency code is acknowledged,
    or after the learner chose to study without the screen lock.

    The shortcut always says ``--lock``. It locks only while the lock is on in Settings,
    so changing that setting never touches the shortcut. An existing shortcut is left unchanged. Source runs, RC smoke, and
    non-production builds do not register one.
    """
    import emergency_credential

    if not config.screen_lock_declined() and not emergency_credential.lock_allowed():
        return False
    if not config.is_frozen() or is_release_candidate_smoke() or distribution.is_store():
        return False
    identity = config.environment_identity()
    if identity.runtime_environment != "production":
        return False
    if _startup_link_exists():
        return False
    register_startup(config.installed_exe())
    return True


def is_release_candidate_smoke() -> bool:
    """True for isolated RC smoke — no install/Startup; isolated AppData.

    Detection lives in ``app_environment`` so RC identity is available before
    settings and data paths initialize. Genuine ``langstudyguard.exe`` without
    RC markers keeps production install semantics.
    """
    import app_environment

    return app_environment.is_release_candidate_smoke(frozen=config.is_frozen())


def prepare() -> bool:
    """Chuẩn bị bản .exe.

    Trả về False khi tiến trình này phải thoát: đã có bản cài,
    hoặc vừa cài lần đầu và đã mở bản đó.

    Staging/development: never install over production paths, never create the
    production Startup shortcut, and never auto-install into LOCALAPPDATA.
    Run in place from the staging EXE path instead.

    Production RC smoke (``langstudyguard-rc.exe`` / ``--rc-smoke`` / ``LG_RC_SMOKE=1``):
    run in place only — do not overwrite an existing install or register Startup.
    """
    if not config.is_frozen():
        return True

    if distribution.is_store():
        seed_vocab()  # Windows installs the Store app and updates it
        return True

    if is_release_candidate_smoke():
        seed_vocab()
        return True

    try:
        from local_candidate import is_local_candidate

        if is_local_candidate(frozen=True):
            # Phase 20.1 local candidate: run in place only.
            seed_vocab()
            return True
    except Exception:
        pass
    try:
        from learning_runtime import is_isolated_rc

        if is_isolated_rc(frozen=True):
            # Phase 20.2 isolated RC: run in place only — no install/Startup.
            seed_vocab()
            return True
    except Exception:
        pass

    identity = config.environment_identity()
    if getattr(identity, "local_candidate", False) or getattr(identity, "isolated_rc", False):
        seed_vocab()
        return True
    if identity.runtime_environment != "production":
        # Isolated side-by-side use — do not copy into install_dir or Startup.
        seed_vocab()
        return True

    dest = config.installed_exe()
    current = os.path.abspath(sys.executable)

    if _same_path(current, dest):
        seed_vocab()
        return True

    if os.path.lexists(dest):
        if os.path.isfile(dest):
            _notify_existing_installation()
            return False
        raise OSError(
            config.ui(
                "Không cài được vì có thư mục trùng tên với app. Hãy đổi tên thư mục đó "
                "rồi thử lại.",
                "A folder with the same name as the app is in the way. Rename it and try "
                "again.",
            )
        )

    if not _startup_dir():
        raise OSError("Không tìm thấy thư mục APPDATA.")
    shortcut_existed = _startup_link_exists()
    if shortcut_existed:
        _notify_existing_startup()
        return False

    try:
        _copy_new_install(current, dest)
    except FileExistsError:
        _notify_existing_installation()
        return False

    if _startup_link_exists():
        _discard_incomplete_install(dest, remove_startup_link=False)
        _notify_existing_startup()
        return False

    # Nothing is written after this: the installed copy becomes the owner of the data.
    single_instance.release()
    try:
        subprocess.Popen([dest], cwd=os.path.dirname(dest), close_fds=True)
    except OSError as error:
        _discard_incomplete_install(dest, remove_startup_link=False)
        raise OSError(
            config.ui(
                "Chưa cài xong vì ứng dụng không mở được.",
                "Installation did not finish because the application could not be started.",
            )
        ) from error
    return False
