"""Direct or Microsoft Store (ADR-031). No package and no Windows call is needed."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

import config
import distribution
import install
import updater

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(distribution, "_current", distribution.STORE)
    monkeypatch.setattr(distribution, "_direct_appdata", "")


@pytest.mark.parametrize(
    "says, expected, package, result",
    [
        ("direct", "", "", "direct"),
        ("store", "A.App", "A.App", "store"),
        ("store", "A.App", "", None),
        ("store", "A.App", "B.App", None),
        ("store", "", "", None),
        ("store", "", "A.App", None),
        ("direct", "", "A.App", None),
        ("other", "A.App", "A.App", None),
    ],
)
def test_build_and_windows_must_agree(says, expected, package, result):
    if result:
        assert distribution.decide(says, expected, package) == result
        return
    with pytest.raises(distribution.DistributionMismatch):
        distribution.decide(says, expected, package)


@pytest.mark.parametrize(
    "text, result",
    [
        (None, ("direct", "")),
        ("{broken", ("direct", "")),
        ("[]", ("direct", "")),
        ('{"channel": "production"}', ("direct", "")),
        ('{"distribution": "store", "package_name": "A.App"}', ("store", "A.App")),
    ],
)
def test_what_the_build_says(monkeypatch, tmp_path, text, result):
    if text is not None:
        (tmp_path / "build_manifest.json").write_text(text, encoding="utf-8")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert distribution.declared() == result


def test_source_run_is_direct():
    assert distribution.current() == distribution.DIRECT


@pytest.mark.parametrize("inside", [True, False])
def test_only_the_exe_inside_the_package_counts(monkeypatch, tmp_path, inside):
    """A direct EXE started by some other packaged program has that program's identity."""
    folder = tmp_path / "A.App_1.0.0.0_x64__abc"
    exe = (folder if inside else tmp_path / "A.App_1.0.0.0_x64__abcd") / "langstudyguard.exe"
    answers = {
        "GetCurrentPackageFamilyName": "A.App_abc",
        "GetCurrentPackagePath": str(folder),
    }
    monkeypatch.setattr(distribution, "_ask_windows", answers.get)
    monkeypatch.setattr(sys, "executable", str(exe))
    if os.name != "nt":
        pytest.skip("Windows paths")
    assert distribution.installed_package() == ("A.App" if inside else "")


def test_store_data_is_never_in_the_folder_of_the_direct_app(monkeypatch, tmp_path, store):
    roaming, state = tmp_path / "Roaming", tmp_path / "LocalState"
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setattr(distribution, "_local_state", lambda: str(state))
    distribution.enter()
    distribution.enter()  # a second call keeps the real folder
    assert os.environ["APPDATA"] == str(state)
    assert distribution.direct_data_root() == str(roaming / "langstudyguard")


def test_direct_app_keeps_its_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    distribution.enter()
    assert os.environ["APPDATA"] == str(tmp_path)
    assert distribution.direct_data_root() == ""


def test_store_app_never_installs_itself(monkeypatch, store):
    called = []
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(install, "seed_vocab", lambda: called.append("vocabulary"))
    for name in ("Popen", "run"):
        monkeypatch.setattr(install.subprocess, name, lambda *a, **k: called.append("process"))
    assert install.prepare() is True
    assert install.register_startup_after_enrollment() is False
    with pytest.raises(OSError):
        install.register_startup("langstudyguard.exe")
    assert called == ["vocabulary"]


def test_store_app_never_updates_itself(store):
    assert updater.updates_allowed() is False
    with pytest.raises(OSError):
        updater._swap_and_restart("anything.exe")


@pytest.mark.parametrize("package", ["", "A.App"])
def test_manifest_tool(tmp_path, package):
    output = tmp_path / "build_manifest.json"
    command = [sys.executable, os.path.join(ROOT, "tools", "write_build_manifest.py"),
               "--channel", "production", "--output", str(output)]
    subprocess.run(command + (["--package-name", package] if package else []), check=True)
    manifest = json.loads(output.read_text(encoding="utf-8"))
    assert manifest.get("distribution") == ("store" if package else None)
    assert manifest.get("package_name") == (package or None)
