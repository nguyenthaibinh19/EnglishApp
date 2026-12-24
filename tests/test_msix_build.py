"""The Store package files (ADR-031). Builds nothing."""

from __future__ import annotations

import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "build_msix", ROOT / "packaging" / "msix" / "build_msix.py"
)
build_msix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_msix)
NS = "{http://schemas.microsoft.com/appx/manifest/foundation/windows10}"


def test_version():
    assert build_msix.package_version("1.8.0") == "1.8.0.0"
    for wrong in ("1.8", "1.8.0.0", "v1.8.0", "0.9.0", "1.70000.0", "1.08.0"):
        with pytest.raises(ValueError):
            build_msix.package_version(wrong)


def test_manifest_holds_the_identity_and_one_capability():
    identity = {"name": "A.App", "publisher": "CN=1", "publisher_display_name": 'B & "C"'}
    package = ET.fromstring(build_msix.manifest_text(identity, "1.8.0").encode())
    assert package.find(NS + "Identity").attrib == {
        "Name": "A.App", "Publisher": "CN=1", "Version": "1.8.0.0", "ProcessorArchitecture": "x64",
    }
    assert package.find(f"{NS}Properties/{NS}PublisherDisplayName").text == 'B & "C"'
    assert [c.get("Name") for c in package.find(NS + "Capabilities")] == ["runFullTrust"]
    assert len(package.find(NS + "Applications")) == 1


def test_start_with_windows_is_off_after_installation():
    import store_startup

    text = (ROOT / "packaging" / "msix" / "AppxManifest.xml").read_text(encoding="utf-8")
    tasks = ET.fromstring(text.encode()).findall(
        ".//{http://schemas.microsoft.com/appx/manifest/uap/windows10/5}StartupTask"
    )
    assert [(t.get("TaskId"), t.get("Enabled")) for t in tasks] == [(store_startup.TASK_ID, "false")]


def test_no_store_package_without_the_partner_center_identity(tmp_path):
    path = tmp_path / "identity.json"
    path.write_text(json.dumps({"name": "A.App", "publisher": "", "publisher_display_name": "B"}))
    with pytest.raises(ValueError, match="publisher is empty"):
        build_msix.read_identity(test=False, path=path)


def test_direct_build_does_not_get_the_store_packages():
    assert "winrt" not in (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "winrt" not in (ROOT / "DutchGuard.spec").read_text(encoding="utf-8").lower()
