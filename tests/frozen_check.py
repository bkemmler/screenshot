"""Smoke test of the PyInstaller build: the frozen app starts and logs its version.

Not collected by a plain `pytest` (file name); run after building:
    uv run pyinstaller --noconfirm screenshot.spec
    uv run pytest -q tests/frozen_check.py
"""
import os
import subprocess
import sys
import time
from pathlib import Path

from screenshot import VERSION
from screenshot.core import config_dir

DIST = Path(__file__).resolve().parent.parent / "dist"
EXE = {"win32": DIST / "screenshot" / "screenshot.exe",
       "darwin": DIST / "screenshot.app" / "Contents" / "MacOS" / "screenshot"}.get(
           sys.platform, DIST / "screenshot" / "screenshot")
EXE = Path(os.environ.get("SCREENSHOT_EXE") or EXE)  # CI: the start test against the finished AppImage


def test_frozen_app_starts(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=str(tmp_path))
    # Linux honours XDG_CONFIG_HOME; Windows and macOS use the real profile folder
    log_file = (tmp_path / "screenshot" if sys.platform == "linux" else config_dir()) / "screenshot.log"
    start = log_file.stat().st_size if log_file.exists() else 0
    proc = subprocess.Popen([str(EXE)], env=env)
    text = ""
    try:
        for _ in range(120):  # first start of a frozen app can be slow (unpacking, Gatekeeper)
            time.sleep(0.5)
            if log_file.exists():
                text = log_file.read_text(encoding="utf-8", errors="replace")[start:]
            if "capture folder" in text or proc.poll() is not None:
                break
    finally:
        proc.kill()
        proc.wait()
    print(text)
    assert f"screenshot {VERSION} starting" in text, text
    assert "frozen True" in text, text
    assert "capture folder" in text, text  # the App with tray and hotkey module came up


def test_frozen_app_has_the_pynput_backend():
    # Steps imports pynput only when a recording starts, so the start test above cannot see it
    from PyInstaller.archive.readers import pkg_archive_contents
    backend = {"win32": "win32", "darwin": "darwin"}.get(sys.platform, "xorg")
    names = set(pkg_archive_contents(str(EXE)))
    assert {f"pynput.mouse._{backend}", f"pynput.keyboard._{backend}", "screenshot.windowlist",
            "screenshot.autostart", "plistlib"} <= names  # autostart is used only from the settings dialog
