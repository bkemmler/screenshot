# PyInstaller build, one folder per platform: uv run pyinstaller --noconfirm screenshot.spec
# Output: dist/screenshot/ (Linux, Windows) or dist/screenshot.app (macOS).
import sys
from pathlib import Path

version = open("VERSION", encoding="utf-8").read().strip()

# pynput picks its backend with importlib at import time. The contrib hook has to import pynput
# to find it, which fails on Linux without a display (CI), so name the backends explicitly.
pynput_backend = {"win32": "win32", "darwin": "darwin"}.get(sys.platform, "xorg")
# F-71: the language data next to screenshot/ocr.py, where ocr.TESSDATA looks for it
a = Analysis(["screenshot/__main__.py"], pathex=["."],
             datas=[("VERSION", "."), ("THIRD-PARTY-NOTICES.txt", "."), ("LICENSE", "."), ("LICENSE-GPL-2.0.txt", "."), ("LICENSE-LGPL-3.0.txt", "."),("screenshot/tessdata", "screenshot/tessdata")],
             hiddenimports=[f"pynput.{part}._{pynput_backend}" for part in ("keyboard", "mouse")])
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
                 info_plist={
                     "LSUIElement": True,  # tray only, no Dock icon
                     # F-89: without these texts macOS refuses the sound
                     "NSMicrophoneUsageDescription": "screenshot records the microphone while it is switched on in a video recording.",
                     "NSAudioCaptureUsageDescription": "screenshot records the system sound while it is switched on in a video recording."})
