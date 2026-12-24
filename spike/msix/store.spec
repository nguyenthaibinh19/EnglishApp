# EXPERIMENT. The Store build as a folder (onedir), plus a probe that shares its files.
# Run from the repository root: python -m PyInstaller spike/msix/store.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_all, collect_data_files

root = os.path.abspath(os.getcwd())
at = lambda *parts: os.path.join(root, *parts)
datas = collect_data_files("customtkinter") + [
    (at("licenses", "customtkinter.MIT.txt"), "customtkinter"),
    (at("licenses", "BeVietnamPro.OFL.txt"), "licenses"),
    (at("licenses", "BricolageGrotesque.OFL.txt"), "licenses"),
    (at("data", "vocab.json"), "."),
    (at("data", "starters"), "starters"),
    (at("data", "Reading"), "Reading"),
    (at("data", "assets"), "assets"),
    (at("bundled_secrets.json"), "."),
    (at("build_manifest.json"), "."),
]
wr_datas, wr_bins, wr_hidden = collect_all("winrt")
common = dict(
    pathex=[at("app")], binaries=wr_bins, datas=datas + wr_datas,
    hiddenimports=["dotenv", "customtkinter", "darkdetect"] + wr_hidden,
    excludes=["PIL"], noarchive=False,
)
app = Analysis([at("app", "main.py")], **common)
probe = Analysis([at("spike", "msix", "probe.py")], **common)
def exe(a, name):
    return EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, upx=False, console=False)
COLLECT(exe(app, "langstudyguard"), exe(probe, "lsgprobe"),
        app.binaries, app.datas, probe.binaries, probe.datas, upx=False, name="store")
