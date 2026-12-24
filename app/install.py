"""Cài bản .exe lần đầu và từ chối ghi đè bản đã cài.

Chạy từ source (`python main.py`) thì prepare() không làm gì.
Bản đã cài mở bình thường và không tạo lại shortcut Startup.
Một file .exe khác không được ghi đè bản đã cài, không mở bản đó
và không tạo Startup. Shortcut Startup chỉ được tạo sau khi mã thoát
khẩn cấp cục bộ đã được xác nhận hoặc người học chọn không khóa màn hình,
và không sửa shortcut đã có.

Chỉ file .exe đã cài mới cho biết app đã có trên máy. Một shortcut Startup còn sót lại
sau khi file đó bị xóa không chặn việc cài lại, và được giữ nguyên.

Lần cài đầu thêm app vào Start Menu và hỏi một lần về biểu tượng ngoài Desktop.
Bản đã cài cũng tự thêm vào Start Menu một lần, để người cập nhật từ bản cũ tìm được app.
"""

import logging
import os
import shutil
import subprocess
import sys
import tempfile

import app_shortcuts
import brand
import config
import owned_file
import single_instance

_LOGGER = logging.getLogger(__name__)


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
    # Windows writes a draft elsewhere. The finished shortcut then appears in one step, so
    # a failure leaves nothing in the Startup folder that would have to be removed.
    with tempfile.TemporaryDirectory() as folder:
        draft = os.path.join(folder, _startup_link_name())
        script = (
            "$shell = New-Object -ComObject WScript.Shell; "
            f"$sc = $shell.CreateShortcut({_ps_quote(draft)}); "
            f"$sc.TargetPath = {_ps_quote(exe_path)}; "
            f"$sc.Arguments = '--lock'; "
            f"$sc.WorkingDirectory = {_ps_quote(os.path.dirname(exe_path))}; "
            "$sc.Description = 'langstudyguard'; "
            "$sc.WindowStyle = 1; "
            "$sc.Save()"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        with open(draft, "rb") as file:
            content = file.read()
    try:
        owned_file.create(link, lambda file: file.write(content))
    except FileExistsError:
        raise OSError(
            config.ui(
                "Shortcut Startup đã có sẵn nên không thay đổi.",
                "A Startup shortcut already exists, so it was not changed.",
            )
        ) from None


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


def _wants_desktop_shortcut() -> bool:
    import tkinter as tk
    from tkinter import messagebox

    vi = "Bạn có muốn đặt biểu tượng app ngoài Desktop không?"
    en = "Would you like a LangStudyGuard icon on your desktop?"
    # The app asks for the learner's language only after it is installed.
    text = config.ui(vi, en) if config.native_chosen() else f"{vi}\n\n{en}"
    root = tk.Tk()
    root.withdraw()
    try:
        return bool(messagebox.askyesno(brand.NAME, text))
    finally:
        root.destroy()


def _add_shortcuts(exe: str) -> list[owned_file.OwnedFile]:
    """After a new install. Returns the files it made. A failure never stops the install."""
    made = []
    try:
        link = app_shortcuts.start_menu_link()
        if shortcut := app_shortcuts.create(link, exe):
            made.append(shortcut)
    except OSError:
        _LOGGER.exception("The Start Menu shortcut was not made")
    try:
        link = app_shortcuts.desktop_link()
        if not os.path.lexists(link) and _wants_desktop_shortcut():
            if shortcut := app_shortcuts.create(link, exe):
                made.append(shortcut)
    except Exception:  # noqa: BLE001 - also a question that could not be shown
        _LOGGER.exception("The desktop shortcut was not made")
    return made


def _copy_new_install(source: str, dest: str) -> owned_file.OwnedFile:
    """Tạo đúng một file mới. File đã có sẵn không bị xóa hay ghi đè."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    def copy(target) -> None:
        with open(source, "rb") as incoming:
            shutil.copyfileobj(incoming, target)
            source_size = os.fstat(incoming.fileno()).st_size
        if source_size <= 0 or target.tell() != source_size:
            raise OSError(
                config.ui(
                    "Cài đặt chưa xong. Hãy thử lại.",
                    "Installation did not finish. Please try again.",
                )
            )

    return owned_file.create(dest, copy)


def _discard_incomplete_install(made: list[owned_file.OwnedFile]) -> list[str]:
    """Remove only what this attempt made. Returns the paths that were left alone."""
    left = [file.path for file in made if not owned_file.remove(file)]
    if left:
        _LOGGER.warning("Rollback left %d file(s) that changed or are in use", len(left))
    return left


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
    if not config.is_frozen() or is_release_candidate_smoke():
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
        try:
            app_shortcuts.add_to_start_menu_once(dest)
        except OSError:
            _LOGGER.exception("The Start Menu shortcut was not made")  # the next start tries again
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
    try:
        installed = _copy_new_install(current, dest)
    except FileExistsError:
        _notify_existing_installation()
        return False

    made = [installed, *_add_shortcuts(dest)]

    # No data is written after this: the installed copy becomes the owner of the data.
    single_instance.release()
    try:
        subprocess.Popen([dest], cwd=os.path.dirname(dest), close_fds=True)
    except OSError as error:
        left = _discard_incomplete_install(made)
        text = config.ui(
            "Chưa cài xong vì ứng dụng không mở được.",
            "Installation did not finish because the application could not be started.",
        )
        if left:
            text += "\n\n" + config.ui(
                "Các file sau đã bị thay đổi hoặc đang được dùng nên được giữ nguyên:",
                "These files were changed or are in use, so they were left in place:",
            )
            text += "\n" + "\n".join(left)
        raise OSError(text) from error
    return False
