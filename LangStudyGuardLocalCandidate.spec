# -*- mode: python ; coding: utf-8 -*-
"""Đóng gói langstudyguard-local-candidate.exe (Phase 20.1 local product candidate).

Output must land under D:\\EnglishApp\\.local\\20d1-candidate\\ — never overwrite
dist\\langstudyguard.exe or the installed v1.5.0.

Channel: development (no production backend, no production auto-install).
Identity: EXE basename ``langstudyguard-local-candidate`` + launcher markers.
"""

import os

from PyInstaller.utils.hooks import collect_data_files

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
        ("bundled_secrets.json", "."),  # localhost account URL only; never emergency password
        ("build_manifest.json", "."),
    ] + _ctk_datas,
    hiddenimports=["dotenv", "customtkinter", "darkdetect", "local_candidate"],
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
    name="langstudyguard-local-candidate",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
)
