"""The version number that the updater compares and the build writes into the EXE."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import app_environment
import config
import updater

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_VERSION = "1.8.0"  # the released version that must be offered the next one
# Read from the source: config.reload() replaces the value in memory with that of a build
# manifest, and other tests in this process do that with invented versions.
VERSION = re.search(
    r'^APP_VERSION = "([^"]+)"$', (ROOT / "app" / "config.py").read_text(encoding="utf-8"), re.M
).group(1)


@pytest.fixture
def check(monkeypatch):
    """Run the real update check with an invented GitHub answer. Nothing is downloaded."""

    def run(installed: str, latest: str):
        offers = []
        release = {
            "tag_name": latest,
            "assets": [
                {
                    "name": "langstudyguard.zip",
                    "browser_download_url": "https://example.invalid/langstudyguard.zip",
                    "size": 1,
                }
            ],
        }

        def run_now(_window, work, show, failed):
            try:
                found = work()
            except Exception as error:
                failed(error)
            else:
                show(found)

        monkeypatch.setattr(config, "APP_VERSION", installed)
        monkeypatch.setattr(updater, "updates_allowed", lambda: True)
        monkeypatch.setattr(updater, "_latest_release", lambda: release)
        monkeypatch.setattr(updater, "_offer", lambda _window, *found: offers.append(found[0]))
        monkeypatch.setattr(updater.ui_common, "run_async", run_now)
        updater.prompt_if_needed(SimpleNamespace(winfo_exists=lambda: True))
        return offers

    return run


def test_the_public_version_is_offered_this_one(check):
    tag = f"v{VERSION}"
    assert check(PUBLIC_VERSION, tag) == [tag]


def test_this_version_is_not_offered_again(check):
    assert check(VERSION, f"v{VERSION}") == []


def test_this_version_is_not_offered_the_public_one(check):
    assert check(VERSION, f"v{PUBLIC_VERSION}") == []


@pytest.mark.parametrize(
    ("remote", "local", "newer"),
    [
        ("v1.8.1", "1.8.0", True),
        ("v1.8.1", "1.6.1", True),
        ("v1.8.10", "1.8.9", True),
        ("v1.9.0", "1.8.1", True),
        ("v2.0", "1.8.1", True),
        ("v1.8.1", "1.8.1", False),
        ("1.8.1.0", "1.8.1", False),
        ("v1.8", "1.8.0", False),
        ("v1.8.0", "1.8.1", False),
        ("", "1.8.1", False),
        ("latest", "1.8.1", False),
    ],
)
def test_versions_are_compared_as_numbers(remote, local, newer):
    assert updater.is_newer(remote, local) is newer


def test_the_build_manifest_carries_this_version(tmp_path):
    output = tmp_path / "build_manifest.json"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools" / "write_build_manifest.py"),
            "--channel",
            "production",
            "--output",
            str(output),
        ],
        check=True,
        capture_output=True,
    )
    assert json.loads(output.read_text(encoding="utf-8"))["version"] == VERSION
    manifest = app_environment.load_build_manifest(str(output))
    identity = app_environment.resolve_identity(manifest=manifest, frozen=True, rc_smoke=False)
    assert not identity.identity_error
    assert (identity.version, identity.build_channel) == (VERSION, "production")
