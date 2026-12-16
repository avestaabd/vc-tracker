# PyInstaller spec for the desktop app. Build from the repo root:
#   pyinstaller packaging/hamkelasi.spec --noconfirm
# Output: dist/Hamkelasi/ (Windows, Linux) or dist/Hamkelasi.app (macOS)
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
import re
VERSION = re.search(r'VERSION = "([^"]+)"', (ROOT / "kntu" / "update.py").read_text(encoding="utf-8")).group(1)

datas = [(str(ROOT / "ui"), "ui"), (str(ROOT / "install_tasks.ps1"), "."), (str(ROOT / "release_config.json"), ".")]
datas += [(str(p), "kntu") for p in (ROOT / "kntu").glob("*.json")]
datas += collect_data_files("playwright")          # the Playwright driver (it drives the installed Chrome)
hidden = collect_submodules("keyring.backends") + collect_submodules("kntu") + ["sync", "vc_join", "app"]
icon = str(ROOT / "packaging" / ("icon.icns" if IS_MAC else "icon.ico" if IS_WIN else "icon.png"))

a = Analysis([str(ROOT / "hamkelasi.py")], pathex=[str(ROOT)], datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "numpy", "pandas"], noarchive=False)
pyz = PYZ(a.pure)
import os
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Hamkelasi", console=False, icon=icon,
          target_arch=os.environ.get("HK_TARGET_ARCH") or None)   # macOS: "arm64" cross-builds on an Intel Mac
coll = COLLECT(exe, a.binaries, a.datas, name="Hamkelasi")
if IS_MAC:
    app = BUNDLE(coll, name="Hamkelasi.app", icon=icon, bundle_identifier="ir.vctracker.desktop",
                 info_plist={"CFBundleDisplayName": "Hamkelasi", "CFBundleShortVersionString": VERSION,
                             "NSHighResolutionCapable": True})
