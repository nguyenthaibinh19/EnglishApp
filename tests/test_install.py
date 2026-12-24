"""Installation safety. Temporary paths and mocks only; no real executable launch."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

import app_shortcuts
import install
import owned_file
import updater


class _Record:
    def __init__(self) -> None:
        self.seeds = 0
        self.notices = 0
        self.questions = 0
        self.wants_desktop = False
        self.startup: list[str] = []
        self.launches: list[tuple[list[str], str | None]] = []


def _production_identity():
    """Production identity so install.prepare() exercises real install paths in tests."""
    from app_environment import EnvironmentIdentity

    return EnvironmentIdentity(
        build_channel="production",
        runtime_environment="production",
        version="test",
        commit_sha="test",
        data_folder="langstudyguard",
        install_folder="langstudyguard",
        exe_basename="langstudyguard.exe",
        startup_link="langstudyguard.lnk",
        network_writes_allowed=True,
        identity_error="",
    )


def _bind(monkeypatch, tmp_path: Path, *, frozen: bool, executable: Path, installed: Path) -> _Record:
    record = _Record()
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.delenv("LG_RC_SMOKE", raising=False)
    monkeypatch.setattr(install.config, "is_frozen", lambda: frozen)
    monkeypatch.setattr(install.config, "installed_exe", lambda: str(installed))
    monkeypatch.setattr(install.config, "environment_identity", _production_identity)
    monkeypatch.setattr(sys, "executable", str(executable), raising=False)
    # Avoid leftover pytest argv markers leaking into RC detection.
    if "--rc-smoke" in sys.argv:
        monkeypatch.setattr(sys, "argv", [a for a in sys.argv if a != "--rc-smoke"])

    def seed() -> None:
        record.seeds += 1

    def notify() -> None:
        record.notices += 1

    def ask() -> bool:
        record.questions += 1
        return record.wants_desktop

    def save_link(path: str, target: str) -> None:
        Path(path).write_text(f"link to {target}", encoding="utf-8")

    def register(path: str) -> None:
        record.startup.append(path)

    def popen(args, cwd=None, close_fds=False):
        record.launches.append((list(args), cwd))
        return object()

    monkeypatch.setattr(install, "seed_vocab", seed)
    monkeypatch.setattr(install, "_notify_existing_installation", notify)
    monkeypatch.setattr(install, "_wants_desktop_shortcut", ask)
    # Never the real Start Menu or desktop of this PC.
    monkeypatch.setattr(app_shortcuts, "start_menu_link", lambda: str(_start_menu(tmp_path)))
    monkeypatch.setattr(app_shortcuts, "desktop_link", lambda: str(_desktop(tmp_path)))
    monkeypatch.setattr(app_shortcuts, "_save_link", save_link)
    monkeypatch.setattr(install, "register_startup", register)
    monkeypatch.setattr(install.subprocess, "Popen", popen)
    return record


def _start_menu(tmp_path: Path) -> Path:
    return tmp_path / "Programs" / "LangStudyGuard.lnk"


def _desktop(tmp_path: Path) -> Path:
    return tmp_path / "Desktop" / "LangStudyGuard.lnk"


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


@pytest.mark.parametrize("argv", [["langstudyguard.exe"], ["langstudyguard.exe", "--lock"]])
def test_installed_launch_does_not_rewrite_startup(tmp_path, monkeypatch, argv):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    _write(installed, b"installed-build")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=installed, installed=installed)
    monkeypatch.setattr(sys, "argv", argv)

    assert install.prepare() is True

    assert installed.read_bytes() == b"installed-build"
    assert record.seeds == 1
    assert record.startup == []
    assert record.launches == []
    assert record.notices == 0
    assert not (tmp_path / "AppData").exists()


def test_external_executable_cannot_overwrite_installed_executable(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "dist" / "langstudyguard.exe"
    _write(installed, b"newer-installed")
    _write(external, b"old-external")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)

    assert install.prepare() is False

    assert installed.read_bytes() == b"newer-installed"
    assert external.read_bytes() == b"old-external"
    assert record.notices == 1
    assert record.startup == []
    assert record.launches == []
    assert record.seeds == 0


def test_external_executable_does_not_launch_installed_application(tmp_path, monkeypatch):
    installed = tmp_path / "installed.exe"
    external = tmp_path / "other.exe"
    _write(installed, b"kept")
    _write(external, b"other")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)

    assert install.prepare() is False

    assert record.launches == []
    assert installed.read_bytes() == b"kept"


def test_first_installation_copies_registers_startup_and_launches(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first" / "langstudyguard.exe"
    payload = b"first-install-bytes"
    _write(external, payload)
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)

    assert install.prepare() is False

    assert installed.read_bytes() == payload
    assert record.startup == []
    assert record.launches == [([str(installed)], str(installed.parent))]
    assert record.notices == 0
    assert record.seeds == 0


def test_startup_shortcut_is_created_only_after_enrollment():
    import inspect

    startup = inspect.getsource(install.register_startup)
    prepare_source = inspect.getsource(install.prepare)
    after = inspect.getsource(install.register_startup_after_enrollment)
    installed_body, remainder = prepare_source.split("if _same_path(current, dest):", 1)[1].split(
        "if os.path.lexists(dest):", 1
    )
    assert "$sc.Arguments = '--lock';" in startup
    assert "Dutch Guard.lnk" not in startup
    assert "seed_vocab()" in installed_body
    assert "register_startup" not in installed_body
    assert "register_startup(" not in remainder
    assert "lock_allowed" in after
    assert "register_startup(" in after


def test_incomplete_copy_leaves_no_installed_file(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "partial.exe"
    _write(external, b"complete-source")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)

    def fail_mid_copy(_source, target) -> None:
        target.write(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(install.shutil, "copyfileobj", fail_mid_copy)

    with pytest.raises(OSError, match="disk full"):
        install.prepare()

    assert not installed.exists()
    assert record.startup == []
    assert record.launches == []


def _startup_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "AppData" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def test_startup_registration_failure_does_not_remove_the_installed_app(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    _write(installed, b"already-installed")
    real_register = install.register_startup
    monkeypatch.setattr(install, "register_startup", real_register)
    legacy = _startup_folder(tmp_path) / "Dutch Guard.lnk"
    unrelated = legacy.with_name("unrelated.lnk")
    legacy.write_bytes(b"legacy-bytes")
    unrelated.write_bytes(b"unrelated-bytes")
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setattr(install.config, "environment_identity", _production_identity)

    def fail_run(args, check=False, creationflags=0):
        raise OSError("startup failed")

    monkeypatch.setattr(install.subprocess, "run", fail_run)

    with pytest.raises(OSError, match="startup failed"):
        install.register_startup(str(installed))

    assert installed.read_bytes() == b"already-installed"
    assert not (legacy.parent / "langstudyguard.lnk").exists()
    assert legacy.read_bytes() == b"legacy-bytes"
    assert unrelated.read_bytes() == b"unrelated-bytes"


def test_leftover_startup_shortcut_does_not_stop_a_new_install(tmp_path, monkeypatch):
    """The learner deleted the app file only. In v1.7.0 the app could not be installed again."""
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first.exe"
    _write(external, b"first")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)
    existing = _startup_folder(tmp_path) / "langstudyguard.lnk"
    unrelated = existing.with_name("unrelated.lnk")
    existing.write_text("keep", encoding="utf-8")
    unrelated.write_text("leave", encoding="utf-8")

    assert install.prepare() is False

    assert installed.read_bytes() == b"first"
    assert record.launches == [([str(installed)], str(installed.parent))]
    assert record.notices == 0
    assert record.startup == []
    assert existing.read_text(encoding="utf-8") == "keep"
    assert unrelated.read_text(encoding="utf-8") == "leave"


def test_new_install_adds_the_app_to_the_start_menu_and_asks_about_the_desktop(
    tmp_path, monkeypatch
):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first.exe"
    _write(external, b"first")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)

    assert install.prepare() is False
    assert record.questions == 1
    assert _start_menu(tmp_path).read_text(encoding="utf-8") == f"link to {installed}"
    assert not _desktop(tmp_path).exists()

    installed.unlink()
    record.wants_desktop = True
    assert install.prepare() is False
    assert record.questions == 2
    assert _desktop(tmp_path).read_text(encoding="utf-8") == f"link to {installed}"

    installed.unlink()
    assert install.prepare() is False
    assert record.questions == 2  # it is already there
    assert len(record.launches) == 3


def test_shortcut_problems_do_not_stop_a_new_install(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first.exe"
    _write(external, b"first")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)

    def fail(*_args):
        raise OSError("no shortcuts here")

    monkeypatch.setattr(app_shortcuts, "_save_link", fail)
    monkeypatch.setattr(install, "_wants_desktop_shortcut", fail)

    assert install.prepare() is False

    assert installed.read_bytes() == b"first"
    assert len(record.launches) == 1
    assert not _start_menu(tmp_path).exists()


def test_installed_app_adds_itself_to_the_start_menu_once(tmp_path, monkeypatch):
    """An update from an older version also gets the shortcut. A deleted one stays away."""
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    _write(installed, b"updated")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=installed, installed=installed)

    assert install.prepare() is True
    assert _start_menu(tmp_path).read_text(encoding="utf-8") == f"link to {installed}"
    assert record.questions == 0
    assert not _desktop(tmp_path).exists()

    _start_menu(tmp_path).unlink()
    assert install.prepare() is True
    assert not _start_menu(tmp_path).exists()


def test_start_menu_shortcut_is_tried_again_after_a_failure(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    _write(installed, b"updated")
    _bind(monkeypatch, tmp_path, frozen=True, executable=installed, installed=installed)
    save = app_shortcuts._save_link

    def fail(*_args):
        raise OSError("not now")

    monkeypatch.setattr(app_shortcuts, "_save_link", fail)
    assert install.prepare() is True
    assert not _start_menu(tmp_path).exists()

    monkeypatch.setattr(app_shortcuts, "_save_link", save)
    assert install.prepare() is True
    assert _start_menu(tmp_path).exists()


def test_existing_start_menu_file_is_left_unchanged(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    _write(installed, b"updated")
    _write(_start_menu(tmp_path), b"the learner's own")
    _bind(monkeypatch, tmp_path, frozen=True, executable=installed, installed=installed)

    assert install.prepare() is True
    assert _start_menu(tmp_path).read_bytes() == b"the learner's own"


@pytest.mark.parametrize("chosen", [False, True])
def test_desktop_question_uses_both_languages_until_one_is_chosen(monkeypatch, chosen):
    from tkinter import messagebox

    texts = []
    monkeypatch.setattr("tkinter.Tk", lambda: type("Root", (), {"withdraw": lambda s: None, "destroy": lambda s: None})())
    monkeypatch.setattr(messagebox, "askyesno", lambda _title, text: texts.append(text) or True)
    monkeypatch.setattr(install.config, "native_chosen", lambda: chosen)
    monkeypatch.setattr(install.config, "ui", lambda _vi, en: en)

    assert install._wants_desktop_shortcut() is True
    assert ("biểu tượng" in texts[0]) is not chosen
    assert "on your desktop?" in texts[0]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shell links")
def test_real_shortcut_points_to_the_app_without_the_lock(tmp_path):
    """Real Windows calls, in a temporary folder with letters outside the code page."""
    exe = tmp_path / "Nguyễn Thái" / "langstudyguard.exe"
    _write(exe, b"exe")
    link = tmp_path / "Programs" / "LangStudyGuard.lnk"

    assert app_shortcuts.create(str(link), str(exe)) is not None

    content = link.read_bytes()
    assert "Nguyễn Thái\\langstudyguard.exe".encode("utf-16-le") in content
    assert "--lock".encode("utf-16-le") not in content
    assert app_shortcuts.create(str(link), str(tmp_path / "other.exe")) is None
    assert link.read_bytes() == content


def test_successful_first_install_preserves_preexisting_shortcuts(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first.exe"
    _write(external, b"first-install-bytes")
    real_register = install.register_startup
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)
    monkeypatch.setattr(install, "register_startup", real_register)
    folder = _startup_folder(tmp_path)
    legacy = folder / "Dutch Guard.lnk"
    unrelated = folder / "unrelated.lnk"
    legacy.write_bytes(b"legacy-bytes")
    unrelated.write_bytes(b"unrelated-bytes")

    def allow_run(args, check=False, creationflags=0):
        return install.subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(install.subprocess, "run", allow_run)

    assert install.prepare() is False

    assert installed.read_bytes() == b"first-install-bytes"
    assert legacy.read_bytes() == b"legacy-bytes"
    assert unrelated.read_bytes() == b"unrelated-bytes"
    assert not (folder / "langstudyguard.lnk").exists()
    assert record.launches == [([str(installed)], str(installed.parent))]


def test_failed_registration_leaves_preexisting_shortcut_bytes_unchanged(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first.exe"
    _write(external, b"first")
    real_register = install.register_startup
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)
    monkeypatch.setattr(install, "register_startup", real_register)
    monkeypatch.setattr(install.config, "ui", lambda _vi, en: en)
    folder = _startup_folder(tmp_path)
    existing = folder / "langstudyguard.lnk"
    legacy = folder / "Dutch Guard.lnk"
    existing.write_bytes(b"original-link")
    legacy.write_bytes(b"legacy-bytes")

    def refuse_run(args, check=False, creationflags=0):
        raise AssertionError("registration must not launch PowerShell")

    monkeypatch.setattr(install.subprocess, "run", refuse_run)

    assert install.prepare() is False
    with pytest.raises(OSError, match="was not changed"):
        install.register_startup(str(installed))

    assert installed.read_bytes() == b"first"
    assert existing.read_bytes() == b"original-link"
    assert legacy.read_bytes() == b"legacy-bytes"
    assert len(record.launches) == 1


def test_failed_launch_rolls_back_and_preserves_preexisting_shortcuts(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first.exe"
    _write(external, b"first")
    real_register = install.register_startup
    _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)
    monkeypatch.setattr(install, "register_startup", real_register)
    monkeypatch.setattr(install.config, "ui", lambda _vi, en: en)
    folder = _startup_folder(tmp_path)
    legacy = folder / "Dutch Guard.lnk"
    unrelated = folder / "unrelated.lnk"
    legacy.write_bytes(b"legacy-bytes")
    unrelated.write_bytes(b"unrelated-bytes")

    def allow_run(args, check=False, creationflags=0):
        return install.subprocess.CompletedProcess(args, 0)

    def fail_popen(_args, cwd=None, close_fds=False):
        raise OSError("start blocked")

    monkeypatch.setattr(install.subprocess, "run", allow_run)
    monkeypatch.setattr(install.subprocess, "Popen", fail_popen)

    with pytest.raises(OSError, match="could not be started") as caught:
        install.prepare()

    assert isinstance(caught.value.__cause__, OSError)
    assert "start blocked" in str(caught.value.__cause__)
    assert not installed.exists()
    assert not (folder / "langstudyguard.lnk").exists()
    assert legacy.read_bytes() == b"legacy-bytes"
    assert not _start_menu(tmp_path).exists()
    assert unrelated.read_bytes() == b"unrelated-bytes"


def test_source_launch_does_not_install_or_touch_startup(tmp_path, monkeypatch):
    installed = tmp_path / "installed.exe"
    external = tmp_path / "python.exe"
    _write(installed, b"installed")
    _write(external, b"python")
    record = _bind(monkeypatch, tmp_path, frozen=False, executable=external, installed=installed)

    assert install.prepare() is True

    assert installed.read_bytes() == b"installed"
    assert record.seeds == 0
    assert record.startup == []
    assert record.launches == []
    assert record.notices == 0


def test_rc_basename_runs_in_place_without_install_or_startup(tmp_path, monkeypatch):
    """langstudyguard-rc.exe must not overwrite production install or Startup."""
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    rc = tmp_path / "dist-rc" / "langstudyguard-rc.exe"
    _write(installed, b"production-installed")
    _write(rc, b"rc-smoke-bytes")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=rc, installed=installed)
    monkeypatch.setattr(sys, "argv", [str(rc)])
    monkeypatch.delenv("LG_RC_SMOKE", raising=False)

    assert install.is_release_candidate_smoke() is True
    assert install.prepare() is True

    assert installed.read_bytes() == b"production-installed"
    assert rc.read_bytes() == b"rc-smoke-bytes"
    assert record.seeds == 1
    assert record.startup == []
    assert record.launches == []
    assert record.notices == 0


def test_rc_smoke_flag_and_env_skip_install(tmp_path, monkeypatch):
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "download" / "langstudyguard.exe"
    _write(installed, b"keep-me")
    _write(external, b"would-install")
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)

    monkeypatch.setattr(sys, "argv", [str(external), "--rc-smoke"])
    assert install.is_release_candidate_smoke() is True
    assert install.prepare() is True
    assert installed.read_bytes() == b"keep-me"
    assert record.startup == []
    assert record.launches == []

    record2 = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)
    monkeypatch.setattr(sys, "argv", [str(external)])
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    assert install.is_release_candidate_smoke() is True
    assert install.prepare() is True
    assert installed.read_bytes() == b"keep-me"
    assert record2.startup == []
    assert record2.launches == []


def test_production_exe_without_rc_markers_still_installs(tmp_path, monkeypatch):
    """Genuine langstudyguard.exe still copies itself and launches the installed copy."""
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first" / "langstudyguard.exe"
    payload = b"first-install-bytes"
    _write(external, payload)
    record = _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)
    monkeypatch.setattr(sys, "argv", [str(external)])
    monkeypatch.delenv("LG_RC_SMOKE", raising=False)
    assert install.is_release_candidate_smoke() is False
    assert install.prepare() is False
    assert installed.read_bytes() == payload
    assert record.startup == []
    assert record.launches == [([str(installed)], str(installed.parent))]


def test_updater_still_replaces_installed_executable_directly(tmp_path, monkeypatch):
    destination = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    downloaded = tmp_path / "download.exe"
    script_dir = tmp_path / "temp"
    script_dir.mkdir()
    downloaded.write_bytes(b"MZ-update")
    monkeypatch.setattr(updater.config, "is_frozen", lambda: True)
    monkeypatch.setattr(updater.config, "installed_exe", lambda: str(destination))
    monkeypatch.setattr(updater, "_MIN_EXE_BYTES", 1)
    monkeypatch.setattr(updater.tempfile, "gettempdir", lambda: str(script_dir))

    calls: list[list[str]] = []

    def popen(args, creationflags=0, close_fds=False):
        calls.append(list(args))
        return object()

    monkeypatch.setattr(updater.subprocess, "Popen", popen)

    def forbid_prepare():
        raise AssertionError("updater must not call install.prepare")

    monkeypatch.setattr(install, "prepare", forbid_prepare)

    updater._swap_and_restart(str(downloaded))

    script = (script_dir / "langstudyguard-update.ps1").read_text(encoding="utf-8")
    assert "Copy-Item -LiteralPath $source -Destination $destination -Force" in script
    assert "install.prepare" not in script
    # The restarted exe must not inherit this process's PyInstaller state.
    reset = script.index("$env:PYINSTALLER_RESET_ENVIRONMENT = '1'")
    assert reset < script.index("Start-Process -FilePath $destination")
    assert calls
    assert calls[0][0] == "powershell"
    assert calls[0][-2] == str(downloaded)
    assert calls[0][-1] == str(destination)
    assert not destination.exists()


# Rollback of a failed first install (Tech Lead review of PR 65, F1).


def _fail_launch(monkeypatch, during_question=lambda: None, wants_desktop=True):
    """Something happens while the desktop question is open. Then the app cannot start."""

    def ask() -> bool:
        during_question()
        return wants_desktop

    def popen(*_args, **_kwargs):
        raise OSError("synthetic launch failure")

    monkeypatch.setattr(install, "_wants_desktop_shortcut", ask)
    monkeypatch.setattr(install.subprocess, "Popen", popen)


def _first_install(monkeypatch, tmp_path: Path) -> Path:
    installed = tmp_path / "Local" / "langstudyguard" / "langstudyguard.exe"
    external = tmp_path / "first.exe"
    _write(external, b"first")
    _bind(monkeypatch, tmp_path, frozen=True, executable=external, installed=installed)
    return installed


def _replace(path: Path, payload: bytes) -> None:
    other = path.with_name("other.tmp")
    other.write_bytes(payload)
    other.replace(path)


def test_rollback_keeps_a_replaced_start_menu_shortcut(tmp_path, monkeypatch):
    installed = _first_install(monkeypatch, tmp_path)
    menu = _start_menu(tmp_path)
    _fail_launch(monkeypatch, lambda: _replace(menu, b"someone else's"))

    with pytest.raises(OSError) as error:
        install.prepare()

    assert menu.read_bytes() == b"someone else's"
    assert str(menu) in str(error.value)
    assert not installed.exists()
    assert not _desktop(tmp_path).exists()


def test_rollback_keeps_a_replacement_with_the_same_content(tmp_path, monkeypatch):
    _first_install(monkeypatch, tmp_path)
    menu = _start_menu(tmp_path)
    _fail_launch(monkeypatch, lambda: _replace(menu, menu.read_bytes()))

    with pytest.raises(OSError):
        install.prepare()

    assert menu.exists()


def test_rollback_keeps_a_modified_start_menu_shortcut(tmp_path, monkeypatch):
    installed = _first_install(monkeypatch, tmp_path)
    menu = _start_menu(tmp_path)

    def edit() -> None:  # same file, same length and same time
        before = menu.stat()
        with open(menu, "r+b") as file:
            file.write(b"LINK")
        os.utime(menu, ns=(before.st_atime_ns, before.st_mtime_ns))

    _fail_launch(monkeypatch, edit)

    with pytest.raises(OSError) as error:
        install.prepare()

    assert menu.read_bytes().startswith(b"LINK")
    assert str(menu) in str(error.value)
    assert not installed.exists()


def test_rollback_keeps_a_replaced_desktop_shortcut(tmp_path, monkeypatch):
    installed = _first_install(monkeypatch, tmp_path)
    desktop = _desktop(tmp_path)
    _fail_launch(monkeypatch)

    def popen(*_args, **_kwargs):
        _replace(desktop, b"someone else's")
        raise OSError("synthetic launch failure")

    monkeypatch.setattr(install.subprocess, "Popen", popen)

    with pytest.raises(OSError) as error:
        install.prepare()

    assert desktop.read_bytes() == b"someone else's"
    assert str(desktop) in str(error.value)
    assert not installed.exists()
    assert not _start_menu(tmp_path).exists()


def test_rollback_keeps_a_replaced_installed_executable(tmp_path, monkeypatch):
    installed = _first_install(monkeypatch, tmp_path)
    _fail_launch(monkeypatch, lambda: _replace(installed, b"another version"))

    with pytest.raises(OSError) as error:
        install.prepare()

    assert installed.read_bytes() == b"another version"
    assert str(installed) in str(error.value)
    assert not _start_menu(tmp_path).exists()
    assert not _desktop(tmp_path).exists()


def test_rollback_removes_every_unchanged_file_it_made(tmp_path, monkeypatch):
    installed = _first_install(monkeypatch, tmp_path)
    _fail_launch(monkeypatch)

    with pytest.raises(OSError) as error:
        install.prepare()

    assert not installed.exists()
    assert not _start_menu(tmp_path).exists()
    assert not _desktop(tmp_path).exists()
    assert str(tmp_path) not in str(error.value)


def test_rollback_leaves_files_that_were_there_before(tmp_path, monkeypatch):
    installed = _first_install(monkeypatch, tmp_path)
    startup = _startup_folder(tmp_path) / "langstudyguard.lnk"
    neighbour = installed.with_name("notes.txt")
    for path in (_start_menu(tmp_path), _desktop(tmp_path), startup, neighbour):
        _write(path, b"the learner's own")
    _fail_launch(monkeypatch)

    with pytest.raises(OSError) as error:
        install.prepare()

    assert not installed.exists()
    for path in (_start_menu(tmp_path), _desktop(tmp_path), startup, neighbour):
        assert path.read_bytes() == b"the learner's own"
        assert str(path) not in str(error.value)


def test_failed_startup_registration_keeps_a_file_that_replaced_the_shortcut(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setattr(install.config, "environment_identity", _production_identity)
    link = _startup_folder(tmp_path) / "langstudyguard.lnk"

    def powershell(*_args, **_kwargs):
        _write(link.with_name("other.tmp"), b"someone else's")
        link.with_name("other.tmp").replace(link)
        raise install.subprocess.CalledProcessError(1, "powershell")

    monkeypatch.setattr(install.subprocess, "run", powershell)

    with pytest.raises(install.subprocess.CalledProcessError):
        install.register_startup(str(tmp_path / "langstudyguard.exe"))

    assert link.read_bytes() == b"someone else's"


def test_nobody_can_replace_a_file_between_the_check_and_the_removal(tmp_path, monkeypatch):
    path = tmp_path / "ours.lnk"
    owned = owned_file.create(str(path), lambda file: file.write(b"ours"))
    delete = owned_file._delete
    refused = []

    def attack(file) -> None:  # the check has passed; the file is not deleted yet
        other = tmp_path / "other.tmp"
        other.write_bytes(b"someone else's")
        for action in (
            lambda: other.replace(path),
            lambda: path.rename(tmp_path / "moved.lnk"),
            lambda: path.write_bytes(b"edited"),
            path.unlink,
        ):
            with pytest.raises(PermissionError):
                action()
            refused.append(action)
        delete(file)

    monkeypatch.setattr(owned_file, "_delete", attack)

    assert owned_file.remove(owned) is True
    assert len(refused) == 4
    assert not path.exists()


def test_a_file_in_use_is_left_alone_and_a_missing_one_is_fine(tmp_path):
    path = tmp_path / "ours.lnk"
    owned = owned_file.create(str(path), lambda file: file.write(b"ours"))
    with open(path, "r+b"):
        assert owned_file.remove(owned) is False
    assert path.read_bytes() == b"ours"
    assert owned_file.remove(owned) is True
    assert owned_file.remove(owned) is True


def test_an_incomplete_file_cannot_be_replaced_before_it_is_deleted(tmp_path):
    path = tmp_path / "ours.exe"

    def write(file) -> None:
        file.write(b"part")
        other = tmp_path / "other.tmp"
        other.write_bytes(b"someone else's")
        with pytest.raises(PermissionError):
            other.replace(path)
        raise OSError("disk full")

    with pytest.raises(OSError, match="disk full"):
        owned_file.create(str(path), write)
    assert not path.exists()

    path.write_bytes(b"someone else's")
    with pytest.raises(FileExistsError):
        owned_file.create(str(path), write)
    assert path.read_bytes() == b"someone else's"


def test_startup_shortcut_appearing_meanwhile_is_left_unchanged(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setattr(install.config, "environment_identity", _production_identity)
    monkeypatch.setattr(install.config, "ui", lambda _vi, en: en)
    link = _startup_folder(tmp_path) / "langstudyguard.lnk"
    run = install.subprocess.run

    def powershell(*args, **kwargs):
        result = run(*args, **kwargs)
        link.write_bytes(b"someone else's")
        return result

    monkeypatch.setattr(install.subprocess, "run", powershell)

    with pytest.raises(OSError, match="was not changed"):
        install.register_startup(str(tmp_path / "langstudyguard.exe"))

    assert link.read_bytes() == b"someone else's"


def test_real_startup_shortcut_still_opens_the_app_with_lock(tmp_path, monkeypatch):
    """Real PowerShell, in a temporary Startup folder."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    monkeypatch.setattr(install.config, "environment_identity", _production_identity)
    exe = tmp_path / "app folder" / "langstudyguard.exe"
    _write(exe, b"exe")

    install.register_startup(str(exe))

    content = (_startup_folder(tmp_path) / "langstudyguard.lnk").read_bytes()
    for text in ("--lock", str(exe.parent), "langstudyguard.exe"):
        assert text.encode("utf-16-le") in content
    assert [item.name for item in _startup_folder(tmp_path).iterdir()] == ["langstudyguard.lnk"]
