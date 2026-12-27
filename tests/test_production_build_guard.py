"""A production build takes only the production server, and stops at everything else.

Nothing is contacted: the addresses are only compared. Secrets are invented.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import bundle_secrets

ROOT = Path(__file__).resolve().parents[1]
SERVER = "https://langstudyguard.com"
PRODUCTION_SPECS = ("DutchGuard.spec", "LangStudyGuard20d3Rc.spec")
SECRET = "synthetic-secret-1234567890"

REFUSED = {
    "empty": "",
    "blank": "   ",
    "localhost": "http://localhost:8765",
    "loopback": "http://127.0.0.1:8765",
    "loopback with https": "https://127.0.0.1",
    "loopback IPv6": "http://[::1]:8765",
    "every interface": "http://0.0.0.0:8765",
    "private network": "https://192.168.1.10",
    "staging": "https://staging.langstudyguard.com",
    "other known host": "https://www.langstudyguard.com",
    "api host": "https://api.langstudyguard.com",
    "other host": "https://example.com",
    "name as a prefix": "https://langstudyguard.com.example.com",
    "name as a suffix": "https://notlangstudyguard.com",
    "name in the path": "https://example.com/https://langstudyguard.com",
    "name in the login": "https://langstudyguard.com@example.com",
    "http": "http://langstudyguard.com",
    "no scheme": "langstudyguard.com",
    "other scheme": "ftp://langstudyguard.com",
    "port": "https://langstudyguard.com:8443",
    "default port": "https://langstudyguard.com:443",
    "login": f"https://user:{SECRET}@langstudyguard.com",
    "query": f"https://langstudyguard.com?key={SECRET}",
    "fragment": "https://langstudyguard.com#part",
    "path": "https://langstudyguard.com/api",
    "slash": "https://langstudyguard.com/",
    "dot after the host": "https://langstudyguard.com.",
    "similar letter": "https://l\u0430ngstudyguard.com",
}


def _run(folder: Path, monkeypatch, env: str | None, channel: str = "production") -> tuple:
    monkeypatch.chdir(folder)
    if env is not None:
        (folder / ".env").write_text(env, encoding="utf-8")
    output = folder / "bundled_secrets.json"
    return bundle_secrets.main(["--channel", channel, "--output", str(output)]), output


@pytest.mark.parametrize("url", REFUSED.values(), ids=REFUSED.keys())
def test_production_refuses_every_other_address(url, tmp_path, monkeypatch, capsys):
    stale = tmp_path / "bundled_secrets.json"
    stale.write_text(json.dumps({"account_server_url": SERVER}), encoding="utf-8")

    code, output = _run(
        tmp_path, monkeypatch, f"OPENAI_API_KEY={SECRET}\nACCOUNT_SERVER_URL='{url}'\n"
    )

    assert code != 0
    assert not output.exists(), "the file of an earlier build must not stay"
    shown = capsys.readouterr()
    assert SECRET not in shown.out + shown.err


@pytest.mark.parametrize("env", [None, "", f"OPENAI_API_KEY={SECRET}\n", "ACCOUNT_SERVER_URL\n"])
def test_production_refuses_a_missing_address(env, tmp_path, monkeypatch):
    code, output = _run(tmp_path, monkeypatch, env)
    assert code != 0
    assert not output.exists()


def test_an_address_of_the_shell_does_not_replace_the_missing_one(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCOUNT_SERVER_URL", SERVER)
    code, output = _run(tmp_path, monkeypatch, "")
    assert code != 0
    assert not output.exists()


def test_an_unreadable_env_file_stops_the_build(tmp_path, monkeypatch, capsys):
    (tmp_path / ".env").write_bytes(b"ACCOUNT_SERVER_URL=\xff\xfe" + SECRET.encode())
    code, output = _run(tmp_path, monkeypatch, None)
    assert code != 0
    assert not output.exists()
    assert SECRET not in capsys.readouterr().out


def test_production_takes_only_the_production_address(tmp_path, monkeypatch):
    env = (
        f"ACCOUNT_SERVER_URL={SERVER}\nOPENAI_API_KEY={SECRET}\nACCOUNT_TOKEN={SECRET}\n"
        f"EMERGENCY_PASSWORD={SECRET}\n"
    )
    code, output = _run(tmp_path, monkeypatch, env)
    assert code == 0
    assert json.loads(output.read_text(encoding="utf-8")) == {"account_server_url": SERVER}


@pytest.mark.parametrize("channel", ["staging", "development"])
@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("", "http://127.0.0.1:8765"),
        (SERVER, "http://127.0.0.1:8765"),
        ("https://example.com", "http://127.0.0.1:8765"),
        ("http://localhost:9000", "http://localhost:9000"),
    ],
)
def test_other_channels_still_use_only_this_computer(channel, url, expected):
    payload = bundle_secrets.release_payload({"ACCOUNT_SERVER_URL": url}, channel)
    assert payload == {"account_server_url": expected}


# --- the last check, inside the .spec files ---


class _Packaging(Exception):
    """The spec got as far as collecting files for the EXE."""


def _package(spec: str, folder: Path) -> None:
    """Run a real .spec file up to the point where PyInstaller would start."""
    pytest.importorskip("customtkinter")
    hooks = type(sys)("PyInstaller.utils.hooks")
    hooks.collect_data_files = lambda _name: []
    modules = {
        "PyInstaller": type(sys)("PyInstaller"),
        "PyInstaller.utils": type(sys)("PyInstaller.utils"),
        "PyInstaller.utils.hooks": hooks,
    }

    def analysis(*_args, **_kwargs):
        raise _Packaging

    (folder / "app").mkdir(exist_ok=True)
    shutil.copy2(ROOT / "app" / "bundle_secrets.py", folder / "app")
    source = (ROOT / spec).read_text(encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        for name, module in modules.items():
            patch.setitem(sys.modules, name, module)
        exec(compile(source, spec, "exec"), {"SPECPATH": str(folder), "Analysis": analysis})


def _write_bundle(folder: Path, secrets, manifest) -> None:
    for name, value in (("bundled_secrets.json", secrets), ("build_manifest.json", manifest)):
        if value is not None:
            (folder / name).write_text(json.dumps(value), encoding="utf-8")


GOOD_SECRETS = {"account_server_url": SERVER}
GOOD_MANIFEST = {"channel": "production", "version": "0.0.0", "commit_sha": "0" * 40}


@pytest.mark.parametrize("spec", PRODUCTION_SPECS)
def test_a_valid_production_bundle_is_packaged(spec, tmp_path):
    _write_bundle(tmp_path, GOOD_SECRETS, GOOD_MANIFEST)
    path_before = list(sys.path)
    with pytest.raises(_Packaging):
        _package(spec, tmp_path)
    assert sys.path == path_before


@pytest.mark.parametrize("spec", PRODUCTION_SPECS)
@pytest.mark.parametrize(
    ("secrets", "manifest"),
    [
        (None, GOOD_MANIFEST),
        ({}, GOOD_MANIFEST),
        ([], GOOD_MANIFEST),
        ({"account_server_url": "http://127.0.0.1:8765"}, GOOD_MANIFEST),
        ({"account_server_url": f"{SERVER}/"}, GOOD_MANIFEST),
        ({"account_server_url": [SERVER]}, GOOD_MANIFEST),
        ({**GOOD_SECRETS, "openai_api_key": SECRET}, GOOD_MANIFEST),
        (GOOD_SECRETS, None),
        (GOOD_SECRETS, []),
        (GOOD_SECRETS, {**GOOD_MANIFEST, "channel": "staging"}),
        (GOOD_SECRETS, {**GOOD_MANIFEST, "commit_sha": "unknown"}),
    ],
)
def test_an_old_or_wrong_file_is_not_packaged(spec, secrets, manifest, tmp_path):
    _write_bundle(tmp_path, secrets, manifest)
    with pytest.raises(ValueError) as refusal:
        _package(spec, tmp_path)
    assert SECRET not in str(refusal.value)


# --- the real build script ---


@pytest.mark.skipif(sys.platform != "win32", reason="Runs build_exe.bat, which needs Windows.")
@pytest.mark.parametrize("url", [None, "http://127.0.0.1:8765", f"{SERVER}/"])
def test_the_build_script_stops_and_leaves_no_file_that_looks_new(url, tmp_path, monkeypatch):
    (tmp_path / "app").mkdir()
    (tmp_path / "dist").mkdir()
    shutil.copy2(ROOT / "build_exe.bat", tmp_path)
    shutil.copy2(ROOT / "app" / "bundle_secrets.py", tmp_path / "app")
    (tmp_path / ".env").write_text(
        "" if url is None else f"ACCOUNT_SERVER_URL={url}\n", encoding="utf-8"
    )
    for name in ("langstudyguard.exe", "langstudyguard.zip"):
        (tmp_path / "dist" / name).write_text("earlier build", encoding="utf-8")
    _write_bundle(tmp_path, GOOD_SECRETS, GOOD_MANIFEST)
    # Without Miniconda in this invented profile, the script takes python from PATH.
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("PATH", str(Path(sys.executable).parent), prepend=";")

    result = subprocess.run(
        ["cmd", "/d", "/c", str(tmp_path / "build_exe.bat")],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=120,
    )

    assert result.returncode == 1
    assert sorted(path.name for path in (tmp_path / "dist").iterdir()) == [
        "langstudyguard.previous.exe",
        "langstudyguard.previous.zip",
    ]
    assert not (tmp_path / "bundled_secrets.json").exists()
    assert not (tmp_path / "build_manifest.json").exists()
