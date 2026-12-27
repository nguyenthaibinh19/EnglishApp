# -*- mode: python ; coding: utf-8 -*-
"""Đóng gói langstudyguard thành một file langstudyguard.exe.

Chạy: python -m PyInstaller DutchGuard.spec --noconfirm
"""

import os
import sys

from PyInstaller.utils.hooks import collect_data_files

# Stops the build unless the two bundled files are those of a valid production build.
sys.path.insert(0, os.path.join(SPECPATH, "app"))
import bundle_secrets

sys.path.pop(0)

bundle_secrets.assert_production_bundle(SPECPATH)

_ctk_datas = collect_data_files("customtkinter")
_ctk_dist = os.path.join(
    os.path.dirname(os.path.dirname(__import__("customtkinter").__file__)),
    "customtkinter-5.2.2.dist-info",
    "LICENSE",
)
if os.path.isfile(_ctk_dist):
    _ctk_datas.append((_ctk_dist, "customtkinter"))
_ctk_datas.append(("licenses/customtkinter.MIT.txt", "customtkinter"))
_ctk_datas.append(("licenses/BeVietnamPro.OFL.txt", "licenses"))
_ctk_datas.append(("licenses/BricolageGrotesque.OFL.txt", "licenses"))

# Miniconda để DLL ở Library\bin, PyInstaller không tự tìm thấy.
_conda_bin = os.path.join(os.path.expanduser("~"), "miniconda3", "Library", "bin")
_dll_names = (
    "tcl86t.dll",
    "tk86t.dll",
    "ffi.dll",
    "libssl-3-x64.dll",
    "libcrypto-3-x64.dll",
    "libexpat.dll",
    "liblzma.dll",
    "libbz2.dll",
    "libmpdec-4.dll",
    "zlib.dll",
    "sqlite3.dll",
)
_binaries = [
    (os.path.join(_conda_bin, name), ".")
    for name in _dll_names
    if os.path.isfile(os.path.join(_conda_bin, name))
]

a = Analysis(
    ["app/main.py"],
    pathex=["app"],
    binaries=_binaries,
    datas=[
        ("data/vocab.json", "."),
        ("data/starters", "starters"),
        ("data/Reading", "Reading"),
        ("data/assets", "assets"),
        ("bundled_secrets.json", "."),  # account URL only; never an emergency password
        ("build_manifest.json", "."),
    ] + _ctk_datas,
    hiddenimports=["dotenv", "customtkinter", "darkdetect"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="langstudyguard",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
)
