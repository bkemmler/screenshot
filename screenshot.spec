# PyInstaller build, one folder per platform: uv run pyinstaller --noconfirm screenshot.spec
# Output: dist/screenshot/ (Linux, Windows) or dist/screenshot.app (macOS).
import sys
from pathlib import Path

version = open("VERSION", encoding="utf-8").read().strip()

a = Analysis(["screenshot/__main__.py"], pathex=["."], datas=[("VERSION", ".")])
# English-only UI without a QTranslator: Qt's translation files (~7 MB) are never loaded
a.datas = [d for d in a.datas if "translations" not in Path(d[0]).parts]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="screenshot",
          console=False,  # tray app: no console window on Windows
          upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="screenshot", upx=False)
if sys.platform == "darwin":
    app = BUNDLE(coll, name="screenshot.app", version=version,
                 bundle_identifier="one.mqc.screenshot",  # stable identity for Screen Recording permission
                 info_plist={"LSUIElement": True})  # tray only, no Dock icon
