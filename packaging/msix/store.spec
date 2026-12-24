# -*- mode: python ; coding: utf-8 -*-
"""The Store build as a folder (ADR-031). Same sources and data as DutchGuard.spec.

Started by build_msix.py, which writes build_manifest.json and checks the configuration.
"""

import os

from PyInstaller.utils.hooks import collect_all, collect_data_files

ROOT = os.path.dirname(os.path.dirname(SPECPATH))


def at(*parts):
    return os.path.join(ROOT, *parts)


winrt_datas, winrt_binaries, winrt_imports = collect_all("winrt")

a = Analysis(
    [at("app", "main.py")],
    pathex=[at("app")],
    binaries=winrt_binaries,
    datas=[
        (at("data", "vocab.json"), "."),
        (at("data", "starters"), "starters"),
        (at("data", "Reading"), "Reading"),
        (at("data", "assets"), "assets"),
        (at("bundled_secrets.json"), "."),  # account URL only; never an emergency password
        (at("build_manifest.json"), "."),
        (at("licenses", "customtkinter.MIT.txt"), "customtkinter"),
        (at("licenses", "BeVietnamPro.OFL.txt"), "licenses"),
        (at("licenses", "BricolageGrotesque.OFL.txt"), "licenses"),
    ]
    + collect_data_files("customtkinter")
    + winrt_datas,
    hiddenimports=["dotenv", "customtkinter", "darkdetect"] + winrt_imports,
    excludes=["PIL"],  # only draws the package pictures
    noarchive=False,
)

exe = EXE(
    PYZ(a.pure),
    a.scripts,
    [],
    exclude_binaries=True,
    name="langstudyguard",
    upx=False,
    console=False,
)

COLLECT(exe, a.binaries, a.datas, upx=False, name="langstudyguard-store")
