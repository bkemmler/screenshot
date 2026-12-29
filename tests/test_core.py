import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PySide6 import QtCore, QtGui

from screenshot import VERSION
from screenshot.core import (MARK, PALETTE, RING, control_pos, crop, default_settings, draw_mark, load_settings,
                             logical_rect, make_steps_dir, remove_steps_dir, save_png, save_settings, save_step,
                             split_hotkey, store_editor_settings, update_settings, window_at)

NOW = datetime(2026, 12, 18, 13, 5, 9)
QRect, QPoint = QtCore.QRect, QtCore.QPoint
WHITE = QtGui.QColor("white")


def pixmap(w, h, dpr=1.0):
    pm = QtGui.QPixmap(w, h)
    pm.setDevicePixelRatio(dpr)
    pm.fill(QtCore.Qt.GlobalColor.white)
    return pm


def test_version():
    assert VERSION == (Path(__file__).parent.parent / "VERSION").read_text(encoding="utf-8").strip()
    parts = VERSION.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts), VERSION


def test_steps_dir_name_and_same_second(qapp, tmp_path):
    first = make_steps_dir(tmp_path / "new", NOW)
    second = make_steps_dir(tmp_path / "new", NOW)
    assert first.name == "2026-12-18_13-05-09_steps" and first.is_dir()
    assert second.name == "2026-12-18_13-05-09_steps_2"


def test_save_step_numbering(qapp, tmp_path):
    assert save_step(pixmap(5, 5), tmp_path, 1).name == "001.png"
    assert save_step(pixmap(5, 5), tmp_path, 42).name == "042.png"
    assert QtGui.QImage(str(tmp_path / "042.png")).size() == QtCore.QSize(5, 5)


def test_remove_steps_dir_deletes_only_its_own_images(qapp, tmp_path):
    out = tmp_path / "out"
    folder = make_steps_dir(out, NOW)
    for n in (1, 2):
        save_step(pixmap(5, 5), folder, n)
    assert remove_steps_dir(folder, out) == ["001.png", "002.png"] and not folder.exists() and out.is_dir()
    folder = make_steps_dir(out, NOW)
    save_step(pixmap(5, 5), folder, 1)
    (folder / "notes.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(OSError):  # a foreign file: the folder stays, the file is not lost
        remove_steps_dir(folder, out)
    assert (folder / "notes.txt").read_text(encoding="utf-8") == "mine"


@pytest.mark.parametrize("name", ["", "steps", "2026-12-18_13-05-09_region.png", "2026-12-18_13-05-09_stepsx"])
def test_remove_steps_dir_refuses_other_folders(qapp, tmp_path, name):
    target = tmp_path / name if name else tmp_path
    target.mkdir(exist_ok=True)
    save_step(pixmap(5, 5), target, 1)
    with pytest.raises(ValueError):
        remove_steps_dir(target, tmp_path)
    assert (target / "001.png").exists()


def test_remove_steps_dir_refuses_other_parent_and_symlink(qapp, tmp_path):
    folder = make_steps_dir(tmp_path / "out", NOW)
    save_step(pixmap(5, 5), folder, 1)
    with pytest.raises(ValueError):
        remove_steps_dir(folder, tmp_path)  # not directly in the capture folder it was made in
    link = tmp_path / "out" / "2026-12-18_13-05-10_steps"
    try:
        link.symlink_to(folder, target_is_directory=True)
    except OSError:  # Windows without Developer Mode or admin rights
        pytest.skip("creating a symlink needs privileges here")
    with pytest.raises(ValueError):
        remove_steps_dir(link, tmp_path / "out")
    assert (folder / "001.png").exists()


AVAIL = QRect(0, 0, 1920, 1040)  # 1920x1080 screen with a 40 px panel at the bottom
SIZE = QtCore.QSize(300, 40)


def test_control_pos_below_right_of_the_frame():
    assert control_pos(QRect(100, 100, 800, 600), SIZE, AVAIL, 3) == QPoint(100 + 800 + 3 - 300, 700 + 3 + 6)


def test_control_pos_above_when_no_room_below():
    pos = control_pos(QRect(100, 100, 800, 900), SIZE, AVAIL, 3)  # bottom at 999: 40 px do not fit below
    assert pos == QPoint(603, 100 - 3 - 6 - 40)


def test_control_pos_right_then_left_when_no_room_above_or_below():
    tall = QRect(100, 20, 800, 1000)  # frame 97,17 806x1006: no 40 px above or below in 0..1039
    assert control_pos(tall, SIZE, AVAIL, 3) == QPoint(903 + 6, 1023 - 40)  # right, bottom-aligned
    wide = QRect(1000, 20, 800, 1000)  # 300 px do not fit right of 1803 either
    assert control_pos(wide, SIZE, AVAIL, 3) == QPoint(997 - 6 - 300, 1023 - 40)
    for region in (tall, wide):
        assert not QRect(control_pos(region, SIZE, AVAIL, 3), SIZE).intersects(region.adjusted(-3, -3, 3, 3))


def test_control_pos_on_the_nearest_other_screen_when_the_region_fills_its_screen():
    full = QRect(0, 0, 1920, 1080)
    near, far = QRect(1920, 0, 1280, 984), QRect(-3000, 0, 1280, 1024)  # right with a 40 px panel; far left
    assert control_pos(full, SIZE, AVAIL, 3, [far, near]) == QPoint(3200 - 300 - 6, 984 - 40 - 6)


def test_control_pos_none_without_a_place():
    full = QRect(0, 0, 1920, 1080)
    assert control_pos(full, SIZE, AVAIL, 3) is None  # single screen
    assert control_pos(full, SIZE, AVAIL, 3, [QRect(0, 0, 1920, 1040)]) is None  # a mirrored screen
    assert control_pos(QRect(0, 0, 100, 100), QtCore.QSize(2000, 40), AVAIL, 3) is None  # wider than the screen


def test_control_pos_stays_on_the_screen():
    assert control_pos(QRect(10, 10, 50, 50), SIZE, AVAIL, 3).x() == 0  # narrow region at the left edge
    assert control_pos(QRect(1900, 10, 20, 50), SIZE, AVAIL, 3).x() == 1920 - 300
    second = QRect(1920, 0, 1280, 1024)  # a second screen right of the first
    assert control_pos(QRect(1930, 600, 100, 100), SIZE, second, 3) == QPoint(1920, 709)


def is_mark(colour):
    return colour.red() > 180 and colour.green() < 120


def test_mark_keeps_the_clicked_element_readable(qapp):
    pm = pixmap(200, 100)
    draw_mark(pm, QPoint(100, 50), 7)
    img = pm.toImage()
    for dx, dy in ((0, 0), (8, 0), (0, -8), (-8, 6)):  # inside the ring nothing is painted
        assert img.pixelColor(100 + dx, 50 + dy) == WHITE
    assert is_mark(img.pixelColor(100 + RING, 50)) and is_mark(img.pixelColor(100, 50 + RING))
    badge = [(x, y) for x in range(200) for y in range(100) if is_mark(img.pixelColor(x, y))
             and (x - 100) ** 2 + (y - 50) ** 2 > (RING + 3) ** 2]
    assert badge and all(x > 100 and y < 50 for x, y in badge)  # top right of the ring


def test_mark_badge_stays_in_the_image_at_the_edges(qapp):
    def badge(click):
        pm = pixmap(200, 100)
        draw_mark(pm, click, 123, ring=False)
        img = pm.toImage()
        assert img.pixelColor(click) == WHITE
        return sum(is_mark(img.pixelColor(x, y)) for x in range(200) for y in range(100))
    whole = badge(QPoint(100, 50))
    for click in (QPoint(195, 3), QPoint(2, 97), QPoint(195, 97), QPoint(2, 2)):
        assert badge(click) == whole, click  # moved, not cut off


def test_mark_switches(qapp):
    def marked(**kw):
        pm = pixmap(100, 100)
        draw_mark(pm, QPoint(50, 50), 1, **kw)
        img = pm.toImage()
        return {(x, y) for x in range(100) for y in range(100) if img.pixelColor(x, y) != WHITE}
    ring, number = marked(show_number=False), marked(ring=False)
    assert ring and number and not marked(ring=False, show_number=False)
    assert all(abs(((x - 50) ** 2 + (y - 50) ** 2) ** 0.5 - RING) < 4 for x, y in ring)  # only the ring
    assert all(((x - 50) ** 2 + (y - 50) ** 2) ** 0.5 > RING for x, y in number)  # badge outside the ring


def test_mark_on_hidpi_uses_logical_position(qapp):
    pm = pixmap(200, 200, 2.0)  # 100x100 logical
    draw_mark(pm, QPoint(50, 50), 1, show_number=False)
    img = pm.toImage()
    assert img.pixelColor(100, 100) == WHITE and img.pixelColor(100 + 2 * RING, 100) != WHITE
    assert MARK == QtGui.QColor(230, 30, 30)


def test_logical_rect_one_screen():
    screens = [(QRect(0, 0, 1920, 1080), 1.0)]
    assert logical_rect(QRect(10, 20, 300, 200), screens) == QRect(10, 20, 300, 200)
    assert logical_rect(QRect(5000, 20, 30, 20), screens) is None


def test_logical_rect_hidpi_and_mixed_screens():
    # native: left screen 3840x2160 at 2x, right screen 1920x1080 at 1x starting at native x 3840;
    # Qt keeps each screen's native top-left, so logically the left one is 1920 wide at 0,0
    screens = [(QRect(0, 0, 1920, 1080), 2.0), (QRect(3840, 0, 1920, 1080), 1.0)]
    assert logical_rect(QRect(200, 100, 800, 600), screens) == QRect(100, 50, 400, 300)
    assert logical_rect(QRect(4000, 100, 800, 600), screens) == QRect(4000, 100, 800, 600)
    click = logical_rect(QRect(1001, 501, 1, 1), screens)  # a click point
    assert click.topLeft() == QPoint(500, 250) or click.topLeft() == QPoint(501, 251)


def test_logical_rect_fractional_scale_with_offset():
    screens = [(QRect(1920, 0, 1280, 720), 1.5)]  # native 1920x1080 from x 1920
    assert logical_rect(QRect(1920 + 300, 150, 600, 450), screens) == QRect(1920 + 200, 100, 400, 300)


def test_window_at_takes_the_topmost():
    top, below = QRect(50, 50, 100, 100), QRect(0, 0, 400, 300)
    windows = [top, below]  # topmost first
    assert window_at(windows, QPoint(60, 60)) is top
    assert window_at(windows, QPoint(300, 60)) is below
    assert window_at(windows, QPoint(500, 60)) is None
    assert window_at([], QPoint(0, 0)) is None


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
    assert s["hotkeys"] == {"region": "Ctrl+Alt+R", "delay": "Ctrl+Alt+D", "last": "Ctrl+Alt+G",
                            "text": "Ctrl+Alt+O", "window": "Ctrl+Alt+W", "fullscreen": "Ctrl+Alt+F", "steps": "Ctrl+Alt+S", "scroll": "Ctrl+Alt+L",
                            "video": "Ctrl+Alt+V", "editor": "Ctrl+Alt+E"}
    assert s["steps"] == {"ring": True, "number": True}
    assert s["editor"]["strip"] == 120


def test_settings_file_of_0_2_gets_the_new_defaults(qapp, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"capture_dir": "/x", "hotkeys": {"region": "Alt+X", "fullscreen": "Alt+Y"}}),
                    encoding="utf-8")
    s = load_settings(path)
    assert s["hotkeys"] == {"region": "Alt+X", "window": "Ctrl+Alt+W", "fullscreen": "Alt+Y", "steps": "Ctrl+Alt+S",
                            "scroll": "Ctrl+Alt+L", "editor": "Ctrl+Alt+E",  # F-60, F-73: older files get the new ones
                            "text": "Ctrl+Alt+O", "last": "Ctrl+Alt+G", "delay": "Ctrl+Alt+D", "video": "Ctrl+Alt+V"}
    assert s["steps"] == {"ring": True, "number": True} and s["delay"] == 5


def test_settings_delay(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text('{"delay": 30}', encoding="utf-8")
    assert load_settings(path)["delay"] == 30 and not caplog.text
    for bad in ("0", "31", "true", "2.0", '"3"', "null"):
        caplog.clear()
        path.write_text(f'{{"delay": {bad}}}', encoding="utf-8")
        assert load_settings(path)["delay"] == 5 and "delay must be a whole number" in caplog.text


def test_settings_last_region(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    good = {"screen": "DP-1", "rect": [0, 20, 300, 200]}
    path.write_text(json.dumps({"last_region": good}), encoding="utf-8")
    assert load_settings(path)["last_region"] == good and not caplog.text
    for bad in ([0, 0, 5, 5], {"rect": [0, 0, 5, 5]}, {"screen": "DP-1", "rect": [0, 0, 5]},
                {"screen": "DP-1", "rect": [0, 0, True, 5]}, {"screen": "DP-1", "rect": [0, 0, 0, 5]},
                {"screen": "DP-1", "rect": [-1, 0, 5, 5]}, {"screen": "DP-1", "rect": [0, 0, 5, 10**12]}):
        caplog.clear()
        path.write_text(json.dumps({"last_region": bad}), encoding="utf-8")
        assert load_settings(path)["last_region"] is None and "last_region needs" in caplog.text


def test_settings_microphone(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"microphone": {"id": "usb-1", "name": "Headset"}}), encoding="utf-8")
    assert load_settings(path)["microphone"] == {"id": "usb-1", "name": "Headset"} and not caplog.text
    for bad in ("usb-1", {"id": "usb-1"}, {"id": 1, "name": "Headset"}, {"id": "", "name": "Headset"}):
        caplog.clear()
        path.write_text(json.dumps({"microphone": bad}), encoding="utf-8")
        assert load_settings(path)["microphone"] is None and "microphone needs" in caplog.text


def test_settings_strip_size(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"editor": {"strip": 240}}), encoding="utf-8")
    assert load_settings(path)["editor"]["strip"] == 240
    for bad in (200, True, "240"):
        path.write_text(json.dumps({"editor": {"strip": bad}}), encoding="utf-8")
        assert load_settings(path)["editor"]["strip"] == 120
    assert "editor.strip must be one of [120, 180, 240, 300]" in caplog.text


def test_settings_steps_mark_switches(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"steps": {"ring": False, "number": "no"}}), encoding="utf-8")
    assert load_settings(path)["steps"] == {"ring": False, "number": True}
    assert "steps.number must be true or false" in caplog.text
    path.write_text(json.dumps({"steps": []}), encoding="utf-8")
    assert load_settings(path)["steps"] == {"ring": True, "number": True}


def test_settings_roundtrip_utf8(qapp, tmp_path):
    path = tmp_path / "settings.json"
    s = default_settings()
    s["capture_dir"] = "/tmp/Bilder/Größe"
    s["hotkeys"]["region"] = "Ctrl+Shift+4"
    s["hotkey_codes"] = {"Ctrl+Shift+4": 21}
    save_settings(path, s)
    assert load_settings(path) == s


def test_settings_hotkey_codes(qapp, tmp_path, caplog):
    """F-82: a damaged entry is logged and ignored, new codes replace the old ones."""
    path = tmp_path / "settings.json"
    for bad in ([], {"Ctrl+A": "0"}, {"Ctrl+A": True}, {"Ctrl+A": -1}, {"Ctrl+A": 2**32}):
        caplog.clear()
        path.write_text(json.dumps({"hotkey_codes": bad}), encoding="utf-8")
        assert load_settings(path)["hotkey_codes"] == {} and "hotkey_codes" in caplog.text


def test_split_hotkey():
    assert split_hotkey("Ctrl + Alt+S") == (["Ctrl", "Alt"], "S")
    assert split_hotkey("Ctrl++") == (["Ctrl"], "+")
    assert split_hotkey("F1") == ([], "F1")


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
    assert s["hotkeys"] == {**default_settings()["hotkeys"], "region": "Alt+X"}
    assert "capture_dir must be" in caplog.text and "fullscreen must be" in caplog.text


def test_settings_editor_section(qapp, tmp_path, caplog):
    s = default_settings()["editor"]
    assert s["always_on_top"] is False and s["frame"] == {"colour": PALETTE[0], "size": 4}
    assert s["text"] == {"colour": PALETTE[0], "size": 24}
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"editor": {"always_on_top": True, "arrow": {"colour": "#2FB344", "size": 8},
                                           "frame": {"colour": "#123456", "size": 4}, "text": {"size": 5},
                                           "number": [], }}), encoding="utf-8")
    e = load_settings(path)["editor"]
    assert e["always_on_top"] is True and e["arrow"] == {"colour": "#2fb344", "size": 8}
    assert e["frame"] == s["frame"] and e["text"] == s["text"] and e["number"] == s["number"]
    assert "editor.frame needs a colour from" in caplog.text and "editor.text needs" in caplog.text
    path.write_text(json.dumps({"editor": {"always_on_top": "yes"}}), encoding="utf-8")
    assert load_settings(path)["editor"] == s and "always_on_top must be true or false" in caplog.text


def test_store_editor_settings_keeps_the_rest_and_broken_files(qapp, tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"capture_dir": "~/x", "hotkeys": {"region": 5}}), encoding="utf-8")
    store_editor_settings(path, {"always_on_top": True})
    assert json.loads(path.read_text(encoding="utf-8")) == {"capture_dir": "~/x", "hotkeys": {"region": 5},
                                                            "editor": {"always_on_top": True}}
    path.write_text("{not json", encoding="utf-8")
    store_editor_settings(path, {"always_on_top": True})
    assert path.read_text(encoding="utf-8") == "{not json" and "could not store the editor settings" in caplog.text


def test_update_settings_keeps_unknown_keys_and_refuses_broken_files(qapp, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"editor": {"x": 1}, "hotkeys": {"region": "A", "video": "Ctrl+V"}, "new": "ü"}),
                    encoding="utf-8")
    update_settings(path, {"hotkeys": {"region": "Ctrl+1"}, "capture_dir": "/p"})
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "editor": {"x": 1}, "hotkeys": {"region": "Ctrl+1", "video": "Ctrl+V"}, "new": "ü", "capture_dir": "/p"}
    assert not (tmp_path / "settings.json.tmp").exists()
    for broken in ("{nope", "[]"):
        path.write_text(broken, encoding="utf-8")
        with pytest.raises(ValueError, match="fix or delete it"):
            update_settings(path, {"capture_dir": "/p"})
        assert path.read_text(encoding="utf-8") == broken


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
