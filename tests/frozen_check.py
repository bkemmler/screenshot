"""Smoke test of the PyInstaller build: the frozen app starts and logs its version, and its
bundled Tesseract recognises German and English text (F-71: no release without).

Not collected by a plain `pytest` (file name); run after building:
    uv run pyinstaller --noconfirm screenshot.spec
    uv run pytest -q tests/frozen_check.py
"""
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

import pytest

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


def test_frozen_app_recognises_german_and_english_text(qapp, tmp_path):
    # F-71: the bundled Tesseract and its language data work in the package, as the editor calls them
    from PySide6 import QtGui
    img = QtGui.QImage(520, 100, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    font = p.font()
    font.setPixelSize(32)
    p.setFont(font)
    p.setPen(QtGui.QColor("black"))
    p.drawText(10, 40, "Größe der Straße")
    p.drawText(10, 85, "Hello world")
    p.end()
    png, txt = tmp_path / "ocr.png", tmp_path / "ocr.png.txt"
    assert img.save(str(png))
    done = subprocess.run([str(EXE), "--ocr", str(png), str(txt)], timeout=120)
    text = txt.read_text(encoding="utf-8")
    print(text)
    assert done.returncode == 0, text
    assert "Größe der Straße" in text and "Hello world" in text, text


def test_frozen_app_starts_the_video_encoder(tmp_path):
    # F-88: FFmpeg is loaded only when a recording starts, so the start test above cannot see it
    import av
    done = subprocess.run([str(EXE), "--video-test", str(tmp_path / "v.mp4")], timeout=120)
    assert done.returncode == 0
    with av.open(str(tmp_path / "v.mp4")) as video:
        assert video.streams.video[0].codec_context.name == "h264"
        assert sum(1 for _ in video.decode(video=0)) == 30
        assert video.streams.audio[0].codec_context.name == "aac"  # F-89


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux loads the sound server's library from the system")
def test_frozen_app_leaves_the_sound_server_libraries_to_the_system():
    # F-89: one from the build machine need not fit the sound server of the user
    names = [p.name for p in (EXE.parent / "_internal").rglob("*.so*")]
    assert names and not [n for n in names if n.startswith(("libpulse", "libpipewire"))]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
def test_frozen_app_says_why_it_records_sound():
    # F-89: without these texts macOS refuses the sound
    info = plistlib.loads((EXE.parent.parent / "Info.plist").read_bytes())
    assert info["NSMicrophoneUsageDescription"] and info["NSAudioCaptureUsageDescription"]


def test_frozen_app_has_the_licence_files():
    # O-8: GPL-3 for screenshot, GPL-2 and the source offer for the bundled jbigkit; F-88: LGPL-3 for FFmpeg
    data = EXE.parent.parent / "Resources" if sys.platform == "darwin" else EXE.parent / "_internal"
    for name in ("LICENSE", "LICENSE-GPL-2.0.txt", "LICENSE-LGPL-3.0.txt", "THIRD-PARTY-NOTICES.txt"):
        assert (data / name).is_file(), data / name


def test_frozen_app_has_the_pynput_backend():
    # Steps imports pynput only when a recording starts, so the start test above cannot see it
    from PyInstaller.archive.readers import pkg_archive_contents
    backend = {"win32": "win32", "darwin": "darwin"}.get(sys.platform, "xorg")
    names = set(pkg_archive_contents(str(EXE)))
    assert {f"pynput.mouse._{backend}", f"pynput.keyboard._{backend}", "screenshot.windowlist",
            "screenshot.autostart", "plistlib"} <= names  # autostart is used only from the settings dialog
