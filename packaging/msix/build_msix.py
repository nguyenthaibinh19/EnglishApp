"""Build the Microsoft Store package (ADR-031). Never installs, signs, uploads or submits.

    python -m pip install -r requirements.txt -r packaging/msix/requirements-store.txt
    python packaging/msix/build_msix.py --version 1.8.0

Needs ACCOUNT_SERVER_URL in ``.env``, as build_exe.bat does, and the Windows SDK. The result is unsigned:
the Store signs it. ``--test-identity`` builds a package that the Store would refuse, for
tests on a throwaway machine.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IMAGES = {"StoreLogo": 50, "Square44x44Logo": 44, "Square150x150Logo": 150}
TEST_IDENTITY = {
    "name": "LangStudyGuard.Test",
    # The part after the comma is how Windows marks a package that may be unsigned.
    "publisher": "CN=LangStudyGuard Test, OID.2.25.311729368913984317654407730594956997722=1",
    "publisher_display_name": "Test only",
}


def read_identity(*, test: bool, path: Path = HERE / "identity.json") -> dict:
    if test:
        return dict(TEST_IDENTITY)
    identity = json.loads(path.read_text(encoding="utf-8"))
    for key in ("name", "publisher", "publisher_display_name"):
        if not str(identity.get(key) or "").strip():
            raise ValueError(f"{path.name}: {key} is empty. Copy it from Partner Center.")
    return identity


def package_version(version: str) -> str:
    """Three numbers become four. The Store needs the last one to be 0."""
    if not re.fullmatch(r"(0|[1-9]\d{0,4})(\.(0|[1-9]\d{0,4})){2}", version):
        raise ValueError(f"not a version like 1.8.0: {version!r}")
    if any(int(part) > 65535 for part in version.split(".")) or version.startswith("0."):
        raise ValueError(f"the Store refuses version {version}")
    return version + ".0"


def manifest_text(identity: dict, version: str) -> str:
    text = (HERE / "AppxManifest.xml").read_text(encoding="utf-8")
    for token, value in {
        "@NAME@": identity["name"],
        "@PUBLISHER@": identity["publisher"],
        "@PUBLISHER_DISPLAY_NAME@": identity["publisher_display_name"],
        "@VERSION@": package_version(version),
    }.items():
        text = text.replace(token, escape(value, {'"': "&quot;"}))
    return text


def write_images(folder: Path) -> None:
    from PIL import Image

    folder.mkdir(parents=True)
    with Image.open(ROOT / "data" / "assets" / "icon.png") as file:
        icon = file.convert("RGBA")

    def save(name: str, side: int) -> None:
        # Pixel art: whole-number scaling keeps it sharp, the rest is empty border.
        factor = side // icon.width
        picture = (
            icon.resize((icon.width * factor,) * 2, Image.Resampling.NEAREST)
            if factor
            else icon.resize((side, side), Image.Resampling.LANCZOS)
        )
        canvas = Image.new("RGBA", (side, side))
        canvas.paste(picture, ((side - picture.width) // 2,) * 2)
        canvas.save(folder / f"{name}.png")

    for name, size in IMAGES.items():
        for scale in (100, 200, 400):
            save(f"{name}.scale-{scale}", size * scale // 100)
    for side in (16, 24, 32, 48, 256):  # taskbar and Start, without a coloured plate
        save(f"Square44x44Logo.targetsize-{side}_altform-unplated", side)


def find_tool(name: str) -> str:
    found = glob.glob(rf"C:\Program Files (x86)\Windows Kits\10\bin\*\x64\{name}")
    if not found:
        raise FileNotFoundError(f"{name} not found. Install the Windows SDK or pass its path.")
    return max(found, key=lambda path: [int(n) for n in re.findall(r"\d+", path.split("bin")[1])])


def sha256(path: Path) -> str:
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def run(*command) -> None:
    subprocess.run([str(part) for part in command], cwd=ROOT, check=True)


def git(*arguments) -> str:
    return subprocess.check_output(["git", *arguments], cwd=ROOT, text=True).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="for example 1.8.0")
    parser.add_argument("--test-identity", action="store_true")
    parser.add_argument("--makeappx", help="path to makeappx.exe")
    parser.add_argument("--output", default=str(ROOT / "dist-store"))
    args = parser.parse_args()

    identity = read_identity(test=args.test_identity)
    manifest = manifest_text(identity, args.version)
    dirty = git("status", "--porcelain")
    if dirty and not args.test_identity:
        raise SystemExit("Commit first: the package records the commit it was built from.\n" + dirty)
    makeappx = args.makeappx or find_tool("makeappx.exe")
    output = Path(args.output).resolve()
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    run(sys.executable, "tools/write_build_manifest.py", "--channel", "production",
        "--version", args.version, "--package-name", identity["name"],
        "--output", ROOT / "build_manifest.json")
    run(sys.executable, "app/bundle_secrets.py", "--channel", "production")
    settings = json.loads((ROOT / "bundled_secrets.json").read_text(encoding="utf-8"))
    if not str(settings.get("account_server_url") or "").startswith("https://"):
        if not args.test_identity:
            raise SystemExit("ACCOUNT_SERVER_URL is missing, so nobody could sign in.")
    run(sys.executable, "-m", "PyInstaller", HERE / "store.spec", "--noconfirm",
        "--distpath", output, "--workpath", output / "work")

    content = output / "langstudyguard-store"
    look = output / "look"
    write_images(look / "Images")
    (look / "AppxManifest.xml").write_text(manifest, encoding="utf-8")
    # The scaled pictures are found through an index.
    makepri = Path(makeappx).with_name("makepri.exe")
    run(makepri, "createconfig", "/cf", output / "priconfig.xml", "/dq", "en-US", "/o")
    run(makepri, "new", "/pr", look, "/cf", output / "priconfig.xml",
        "/of", look / "resources.pri", "/mn", look / "AppxManifest.xml", "/o")
    shutil.copytree(look, content, dirs_exist_ok=True)
    package = output / f"LangStudyGuard_{package_version(args.version)}_x64.msix"
    run(makeappx, "pack", "/o", "/d", content, "/p", package)

    record = {
        "file": package.name,
        "bytes": package.stat().st_size,
        "sha256": sha256(package),
        "exe_sha256": sha256(content / "langstudyguard.exe"),
        "package_name": identity["name"],
        "package_version": package_version(args.version),
        "store_ready_identity": not args.test_identity,
        "commit": git("rev-parse", "HEAD"),
        "source_changed_since_commit": bool(dirty),
        "python": sys.version.split()[0],
        "makeappx": makeappx,
    }
    (output / "package-record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
