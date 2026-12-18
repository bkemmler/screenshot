import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore, QtGui

from screenshot import VERSION
from screenshot.core import crop, default_settings, load_settings, save_png, save_settings

NOW = datetime(2026, 12, 18, 13, 5, 9)


def pixmap(w, h, dpr=1.0):
    pm = QtGui.QPixmap(w, h)
    pm.setDevicePixelRatio(dpr)
    pm.fill(QtCore.Qt.GlobalColor.white)
    return pm


def test_version():
    assert VERSION == "0.2.0"


def test_save_png_name_and_content(qapp, tmp_path):
    path = save_png(pixmap(30, 20), tmp_path / "new", "region", NOW)
    assert path == tmp_path / "new" / "2026-12-18_13-05-09_region.png"
    assert QtGui.QImage(str(path)).size() == QtCore.QSize(30, 20)


def test_save_png_same_second_never_overwrites(qapp, tmp_path):
    first = tmp_path / "2026-12-18_13-05-09_fullscreen.png"
    first.write_bytes(b"foreign")
    names = [save_png(pixmap(5, 5), tmp_path, "fullscreen", NOW).name for _ in range(2)]
    assert names == ["2026-12-18_13-05-09_fullscreen_2.png", "2026-12-18_13-05-09_fullscreen_3.png"]
    assert first.read_bytes() == b"foreign"


def test_crop_hidpi(qapp):
    shot = pixmap(400, 200, 2.0)  # 200x100 logical
    part = crop(shot, QtCore.QRect(10, 20, 50, 30))
    assert part.size() == QtCore.QSize(100, 60)


def test_crop_fractional_scale_has_no_gaps(qapp):
    shot = pixmap(300, 150, 1.5)  # 200x100 logical
    left = crop(shot, QtCore.QRect(0, 0, 33, 10))
    right = crop(shot, QtCore.QRect(33, 0, 67, 10))
    assert left.width() + right.width() == 150  # 100 logical px at 1.5


def test_crop_takes_the_right_pixels(qapp):
    img = QtGui.QImage(20, 20, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtCore.Qt.GlobalColor.white)
    img.setPixelColor(12, 14, QtGui.QColor("red"))
    shot = QtGui.QPixmap.fromImage(img)
    shot.setDevicePixelRatio(2.0)
    part = crop(shot, QtCore.QRect(6, 7, 2, 2)).toImage()  # logical 6,7 = device 12,14
    assert part.pixelColor(0, 0) == QtGui.QColor("red")


def test_settings_missing_file_is_created_with_defaults(qapp, tmp_path):
    path = tmp_path / "cfg" / "settings.json"
    assert load_settings(path) == default_settings()
    assert json.loads(path.read_text(encoding="utf-8")) == default_settings()


def test_default_settings(qapp):
    s = default_settings()
    assert Path(s["capture_dir"]).name == "screenshot"
    assert s["hotkeys"] == {"region": "Ctrl+Alt+R", "fullscreen": "Ctrl+Alt+F"}


def test_settings_roundtrip_utf8(qapp, tmp_path):
    path = tmp_path / "settings.json"
    s = default_settings()
    s["capture_dir"] = "/tmp/Bilder/Größe"
    s["hotkeys"]["region"] = "Ctrl+Shift+4"
    save_settings(path, s)
    assert load_settings(path) == s


def test_settings_broken_file_gives_defaults_and_is_kept(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert load_settings(path) == default_settings()
    assert path.read_text(encoding="utf-8") == "{not json"
    assert "could not read settings file" in caplog.text


def test_settings_bad_values_fall_back_one_by_one(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"capture_dir": 5, "hotkeys": {"region": "Alt+X", "fullscreen": []}}),
                    encoding="utf-8")
    s = load_settings(path)
    assert s["capture_dir"] == default_settings()["capture_dir"]
    assert s["hotkeys"] == {"region": "Alt+X", "fullscreen": "Ctrl+Alt+F"}
    assert "capture_dir must be" in caplog.text and "fullscreen must be" in caplog.text


def test_settings_not_an_object(qapp, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("[1, 2]", encoding="utf-8")
    assert load_settings(path) == default_settings()


def test_log_catches_unhandled_errors_also_from_threads(tmp_path):
    # own process: setup_logging changes global hooks
    code = (
        "import sys, threading\n"
        "from pathlib import Path\n"
        "from screenshot.core import setup_logging\n"
        "setup_logging(Path(sys.argv[1]))\n"
        "def boom(): raise ValueError('from thread')\n"
        "t = threading.Thread(target=boom); t.start(); t.join()\n"
        "raise RuntimeError('from main')\n"
    )
    root = Path(__file__).resolve().parent.parent
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], cwd=root, capture_output=True, check=False)
    text = (tmp_path / "screenshot.log").read_text(encoding="utf-8")
    assert "Traceback" in text and "ValueError: from thread" in text and "RuntimeError: from main" in text
