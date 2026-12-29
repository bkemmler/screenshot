"""Capture flow on the offscreen platform, platform hotkeys replaced by a stub."""
import json
import sys
import time
import types

import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from screenshot import app as app_module
from screenshot import autostart
from screenshot.core import default_settings, load_settings

Qt = QtCore.Qt


class StubHotkeys(QtCore.QObject):
    triggered = QtCore.Signal(str)
    errors = []

    def __init__(self, hotkeys, codes):
        super().__init__()

    def close(self):
        pass


def make_app(tmp_path, monkeypatch, errors=()):
    StubHotkeys.errors = list(errors)
    monkeypatch.setattr(app_module.hotkeys, "Hotkeys", StubHotkeys)
    settings = default_settings()
    settings["capture_dir"] = str(tmp_path / "out")
    return app_module.App(settings, tmp_path / "settings.json")


def test_fullscreen_saves_copies_and_opens_the_editor(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    a.hotkeys.triggered.emit("fullscreen")
    files = list((tmp_path / "out").glob("*_fullscreen.png"))
    assert len(files) == 1
    size = qapp.primaryScreen().geometry().size()
    assert QtGui.QImage(str(files[0])).size() == size
    assert QtGui.QGuiApplication.clipboard().image().size() == size
    assert a.editor.isVisible() and files[0].name in a.editor.windowTitle()
    assert a.editor.entry == files[0] and a.editor.strip.count() == 1


def test_visible_editor_is_hidden_before_the_capture(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    a.capture("fullscreen")
    first = a.editor.entry
    a.capture("region")
    assert not a.editor.isVisible() and a.selector is None  # F-06: hidden first, selection a bit later
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    assert a.selector is not None and not a.editor.isVisible()
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    assert a.editor.isVisible() and a.editor.entry == first  # cancelled: the editor comes back unchanged
    a.editor.hide()


class FakeScreen:
    """Offscreen Qt has one screen; two of these side by side stand in for a dual-head setup."""
    def __init__(self, x, color):
        self.x, self.color = x, color

    def name(self):
        return f"fake{self.x}"

    def geometry(self):
        return QtCore.QRect(self.x, 0, 100, 80)

    availableGeometry = geometry

    def devicePixelRatio(self):
        return 1.0

    def grabWindow(self, _, x=0, y=0, w=100, h=80):  # Steps grabs only its region
        pixmap = QtGui.QPixmap(w, h)
        pixmap.fill(self.color)
        return pixmap


def two_screens(monkeypatch):
    screens = [FakeScreen(0, QtGui.QColor("blue")), FakeScreen(100, QtGui.QColor("green"))]
    monkeypatch.setattr(app_module.QtGui.QGuiApplication, "screens", staticmethod(lambda: screens))
    return screens


def pointer(monkeypatch, x, y):
    monkeypatch.setattr(app_module.QtGui.QCursor, "pos", staticmethod(lambda: QtCore.QPoint(x, y)))


def test_fullscreen_click_captures_clicked_screen(qapp, tmp_path, monkeypatch):
    two_screens(monkeypatch)
    a = make_app(tmp_path, monkeypatch)
    a.capture("fullscreen")
    overlays = a.selector.overlays
    assert [o.isVisible() for o in overlays] == [True, True]
    assert not (tmp_path / "out").exists()  # nothing before the click
    a.capture("region")  # ignored while the picker is open
    QtTest.QTest.mouseClick(overlays[1], Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 5))
    assert a.selector is None and not any(o.isVisible() for o in overlays)
    files = list((tmp_path / "out").iterdir())
    assert len(files) == 1 and files[0].name.endswith("_fullscreen.png")
    assert QtGui.QImage(str(files[0])).pixelColor(50, 40) == QtGui.QColor("green")


def test_fullscreen_pointer_screen_is_undimmed(qapp, tmp_path, monkeypatch):
    two_screens(monkeypatch)
    a = make_app(tmp_path, monkeypatch)
    a.capture("fullscreen")
    monkeypatch.setattr(app_module.QtGui.QCursor, "pos", staticmethod(lambda: QtCore.QPoint(150, 40)))
    dimmed, hot = (o.grab().toImage() for o in a.selector.overlays)
    assert hot.pixelColor(50, 40) == QtGui.QColor("green") and hot.pixelColor(1, 1) == app_module.RED
    assert dimmed.pixelColor(50, 40) != QtGui.QColor("blue")
    QtTest.QTest.keyClick(a.selector.overlays[0], Qt.Key.Key_Escape)


def test_fullscreen_cancel(qapp, tmp_path, monkeypatch):
    two_screens(monkeypatch)
    a = make_app(tmp_path, monkeypatch)
    a.capture("fullscreen")
    QtTest.QTest.keyClick(a.selector.overlays[0], Qt.Key.Key_Escape)
    assert a.selector is None
    a.capture("fullscreen")
    QtTest.QTest.mouseClick(a.selector.overlays[1], Qt.MouseButton.RightButton, pos=QtCore.QPoint(5, 5))
    assert a.selector is None and not (tmp_path / "out").exists()


def test_region_drag(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    a.hotkeys.triggered.emit("region")
    sel = a.selector
    assert sel.isVisible()
    QtTest.QTest.mousePress(sel, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(10, 20))
    QtTest.QTest.mouseMove(sel, QtCore.QPoint(60, 50))
    QtTest.QTest.mouseRelease(sel, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(110, 80))
    assert a.selector is None and not sel.isVisible()
    files = list((tmp_path / "out").glob("*_region.png"))
    assert len(files) == 1
    assert QtGui.QImage(str(files[0])).size() == QtCore.QSize(100, 60)  # press to release point


def test_region_cancel_with_escape(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    a.capture("region")
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    assert a.selector is None
    assert not (tmp_path / "out").exists()


def test_region_follows_the_pointer_to_another_screen_and_back(qapp, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    screens = two_screens(monkeypatch)
    pointer(monkeypatch, 50, 40)
    a = make_app(tmp_path, monkeypatch)
    a.capture("region")
    sel = a.selector
    assert sel.screen_ is screens[0] and sel.geometry() == QtCore.QRect(0, 0, 100, 80)
    placed = []  # visibility at each placement: X11 did not move the mapped bypass-WM overlay
    set_geometry = sel.setGeometry
    monkeypatch.setattr(sel, "setGeometry", lambda r: (placed.append(sel.isVisible()), set_geometry(r)))
    pointer(monkeypatch, 150, 40)
    QtTest.QTest.qWait(400)  # the poll timer notices the move, then the placement is logged
    assert sel.screen_ is screens[1] and sel.geometry() == QtCore.QRect(100, 0, 100, 80) and sel.isVisible()
    assert placed == [False]  # placed while unmapped, then shown again
    assert "region: pointer moved from screen fake0 to fake100" in caplog.text
    assert "grabbed screen fake100" in caplog.text
    assert "region: overlay for screen fake100 is at 100,0 100x80, visible True" in caplog.text
    shown = sel.grab().toImage().pixelColor(50, 40)  # dimmed green
    assert shown.green() > 0 and shown.blue() == 0
    screens[0].color = QtGui.QColor("red")  # the left screen changed while it was live
    pointer(monkeypatch, 50, 40)
    sel.follow_pointer()
    assert sel.screen_ is screens[0] and sel.geometry() == QtCore.QRect(0, 0, 100, 80)
    assert sel.shot.toImage().pixelColor(5, 5) == QtGui.QColor("red")  # grabbed anew
    assert caplog.text.count("grabbed screen fake0") == 2
    QtTest.QTest.keyClick(sel, Qt.Key.Key_Escape)  # Esc still works after the moves
    assert a.selector is None and not sel.timer.isActive() and not (tmp_path / "out").exists()


def test_region_keeps_its_screen_while_the_button_is_held(qapp, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    screens = two_screens(monkeypatch)
    pointer(monkeypatch, 150, 40)
    a = make_app(tmp_path, monkeypatch)
    a.capture("region")
    sel = a.selector
    assert sel.screen_ is screens[1]
    QtTest.QTest.mousePress(sel, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(10, 20))
    pointer(monkeypatch, 50, 40)
    sel.follow_pointer()
    assert sel.screen_ is screens[1] and sel.geometry() == QtCore.QRect(100, 0, 100, 80)
    QtTest.QTest.mouseRelease(sel, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(60, 50))
    assert a.selector is None and not sel.timer.isActive()
    files = list((tmp_path / "out").glob("*_region.png"))
    img = QtGui.QImage(str(files[0]))
    assert img.size() == QtCore.QSize(50, 30) and img.pixelColor(5, 5) == QtGui.QColor("green")
    assert "region: cropped from the shot of screen fake100, overlay at 100,0 100x80" in caplog.text
    a.editor.hide()


def test_steps_record_on_the_screen_of_the_selection(qapp, tmp_path, monkeypatch, fake_pynput):
    screens = two_screens(monkeypatch)
    big = QtCore.QRect(100, 0, 500, 300)  # room for the control window below the region
    screens[1].geometry = screens[1].availableGeometry = lambda: big
    pointer(monkeypatch, 50, 40)
    a = make_app(tmp_path, monkeypatch)
    a.capture("steps")
    pointer(monkeypatch, 150, 40)
    a.selector.follow_pointer()
    QtTest.QTest.mousePress(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(10, 20))
    QtTest.QTest.mouseRelease(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(60, 50))
    steps = a.steps
    assert steps.screen is screens[1] and steps.rect == QtCore.QRect(110, 20, 50, 30)
    assert steps.frame.geometry() == QtCore.QRect(107, 17, 56, 36)
    c = steps.control.geometry()
    assert steps.control.isVisible() and big.contains(c) and c.top() > steps.frame.geometry().bottom()
    click(120, 30)
    img = QtGui.QImage(str(steps.folder / "001.png"))
    # top right corner: clear of ring (x <= 26.5) and badge (y >= 17) whatever the font metrics
    assert img.size() == QtCore.QSize(50, 30) and img.pixelColor(48, 2) == QtGui.QColor("green")
    a.capture("steps")
    assert a.steps is None
    a.editor.hide()


@pytest.mark.parametrize("system", ["darwin", "linux"])
def test_a_region_is_grabbed_from_its_own_screen(qapp, monkeypatch, system):
    """macOS: Qt takes the rect of grabWindow(0, ...) as global, so a region on the second screen
    showed the first one (client test of Steps on a Mac)."""
    class Second(FakeScreen):
        def grabWindow(self, _, x=None, y=0, w=100, h=80):
            wrong = system == "darwin" and x is not None and x < self.x
            pixmap = QtGui.QPixmap(w, h)
            pixmap.fill(QtGui.QColor("blue") if wrong else self.color)
            if x is None:  # the whole screen, with one marked pixel
                p = QtGui.QPainter(pixmap)
                p.fillRect(10, 20, 1, 1, QtGui.QColor("red"))
                p.end()
            return pixmap
    monkeypatch.setattr(app_module.sys, "platform", system)
    image = app_module.grab_region(Second(100, QtGui.QColor("green")), QtCore.QRect(10, 20, 50, 30)).toImage()
    assert image.size() == QtCore.QSize(50, 30) and image.pixelColor(40, 20) == QtGui.QColor("green")
    if system == "darwin":
        assert image.pixelColor(0, 0) == QtGui.QColor("red")  # cut at the right place


def test_second_hotkey_while_selecting_is_ignored(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    a.capture("region")
    first = a.selector
    a.capture("fullscreen")
    assert a.selector is first and not (tmp_path / "out").exists()
    QtTest.QTest.mousePress(first, Qt.MouseButton.RightButton, pos=QtCore.QPoint(5, 5))
    assert a.selector is None


def test_taken_hotkey_shows_warning(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch, ["Ctrl+Alt+F (fullscreen) is already used by another program"])
    assert a.box.isVisible()
    assert "Ctrl+Alt+F (fullscreen) is already used" in a.box.text()
    assert "tray menu > Settings" in a.box.text()


def test_no_x_connection_keeps_running(qapp, tmp_path, monkeypatch):
    def broken(_hotkeys, _codes):
        raise ConnectionRefusedError("no X server")
    monkeypatch.setattr(app_module.hotkeys, "Hotkeys", broken)
    a = app_module.App(default_settings(), tmp_path / "settings.json")
    assert "not available" in a.box.text()


def test_unwritable_capture_dir_still_copies(qapp, tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    a = make_app(tmp_path, monkeypatch)
    a.out = blocker / "sub"  # parent is a file -> mkdir fails
    QtGui.QGuiApplication.clipboard().clear()
    a.capture("fullscreen")
    assert not QtGui.QGuiApplication.clipboard().image().isNull()
    assert "not saved" in a.editor.windowTitle() and a.editor.path is None


def test_grab_logs_what_a_blank_capture_needs(qapp, caplog):
    caplog.set_level("INFO", "screenshot")
    app_module.grab(FakeScreen(100, QtGui.QColor("blue")))
    assert "grabbed screen fake100 at 100,0 100x80 dpr 1.0: pixmap 100x80 dpr 1.0 null False, 1 colours" in caplog.text


def test_tray_menu_offers_all_modes(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    labels = [act.text() for act in a.menu.actions() if act.text()]
    assert labels[:10] == ["Region\tCtrl+Alt+R", "Delayed region\tCtrl+Alt+D", "Repeat last region\tCtrl+Alt+G",
                           "Region as text\tCtrl+Alt+O", "Window\tCtrl+Alt+W", "Fullscreen\tCtrl+Alt+F", "Steps\tCtrl+Alt+S",
                           "Video\tCtrl+Alt+V", "Scrolling\tCtrl+Alt+L", "Open editor\tCtrl+Alt+E"]


# --- region as text (F-74) ------------------------------------------------------------------

def select(sel, x0, y0, x1, y1):
    QtTest.QTest.mousePress(sel, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(x0, y0))
    QtTest.QTest.mouseRelease(sel, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(x1, y1))


def tray_messages(a, monkeypatch):
    messages = []
    monkeypatch.setattr(a.tray, "showMessage", lambda *m: messages.append(m[1]))
    return messages


def wait_for(condition, ms=40000):
    clock = QtCore.QElapsedTimer()
    clock.start()
    while not condition() and clock.elapsed() < ms:
        QtTest.QTest.qWait(20)
    assert condition()


def test_region_as_text_copies_only_the_text(qapp, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    shot = QtGui.QPixmap(800, 800)
    shot.fill(Qt.GlobalColor.white)
    p = QtGui.QPainter(shot)
    font = QtGui.QFont("DejaVu Sans")
    font.setPixelSize(32)
    p.setFont(font)
    p.drawText(20, 60, "Hello World")
    p.drawText(20, 300, "Outside")
    p.end()
    monkeypatch.setattr(app_module, "grab", lambda screen: shot)
    a = make_app(tmp_path, monkeypatch)
    messages = tray_messages(a, monkeypatch)
    a.hotkeys.triggered.emit("text")
    select(a.selector, 5, 10, 300, 90)
    png = app_module.Path(a.editor.ocr[1])
    a.capture("text")  # a second one while the first is still read
    select(a.selector, 5, 10, 300, 90)
    wait_for(lambda: a.editor.ocr is None)
    assert QtGui.QGuiApplication.clipboard().text() == "Hello World"
    assert "still running" in messages[0] and messages[1:] == ["Copied 11 characters"]
    assert not (tmp_path / "out").exists() and not png.exists() and not a.editor.isVisible()
    assert "Hello" not in caplog.text


def test_region_as_text_without_text_keeps_the_clipboard_and_the_editor(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    messages = tray_messages(a, monkeypatch)
    a.capture("fullscreen")
    shown = a.editor.entry
    QtGui.QGuiApplication.clipboard().setText("before")
    a.capture("text")
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    select(a.selector, 10, 10, 200, 100)
    assert a.editor.isVisible() and a.editor.entry == shown
    wait_for(lambda: a.editor.ocr is None)
    assert messages == ["No text found in the image"]
    a.editor.tesseract = None
    a.editor.hide()
    a.capture("text")
    select(a.selector, 10, 10, 200, 100)
    assert "not available" in messages[1] and QtGui.QGuiApplication.clipboard().text() == "before"
    assert len(list((tmp_path / "out").iterdir())) == 1  # only the fullscreen capture


# --- repeat last region (F-77) --------------------------------------------------------------

def test_repeat_last_region(qapp, tmp_path, monkeypatch):
    screens = two_screens(monkeypatch)
    pointer(monkeypatch, 150, 40)
    a = make_app(tmp_path, monkeypatch)
    messages = tray_messages(a, monkeypatch)
    a.capture("last")  # none yet: the normal selection
    assert "no last region yet" in messages[0]
    select(a.selector, 10, 20, 60, 50)
    a.capture("text")  # not remembered
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    select(a.selector, 0, 0, 90, 70)
    a.editor.stop_ocr()
    a.editor.hide()
    a = app_module.App(app_module.load_settings(tmp_path / "settings.json"), tmp_path / "settings.json")  # a restart
    a.out = tmp_path / "again"
    messages = tray_messages(a, monkeypatch)
    screens[1].color = QtGui.QColor("red")
    pointer(monkeypatch, 50, 40)  # the pointer does not matter
    a.capture("last")
    assert a.selector is None and a.editor.isVisible() and messages == []
    img = QtGui.QImage(str(next((tmp_path / "again").glob("*_region.png"))))
    assert img.size() == QtCore.QSize(50, 30) and img.pixelColor(5, 5) == QtGui.QColor("red")
    assert QtGui.QGuiApplication.clipboard().image().size() == img.size()
    a.editor.hide()
    screens[1].geometry = lambda: QtCore.QRect(100, 0, 55, 80)  # a lower resolution
    a.capture("last")
    assert "no longer fits" in messages[0] and a.selector is not None
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    del screens[1]  # unplugged
    a.capture("last")
    assert "no longer fits" in messages[1]
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    assert len(list((tmp_path / "again").iterdir())) == 1


# --- delayed region (F-75) ------------------------------------------------------------------

def test_delayed_region_selects_then_counts_down(qapp, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    screens = two_screens(monkeypatch)
    pointer(monkeypatch, 150, 40)
    a = make_app(tmp_path, monkeypatch)
    a.settings["delay"] = 2
    a.capture("editor")
    a.hotkeys.triggered.emit("delay")
    wait_for(lambda: a.selector is not None)
    assert a.countdown is None and not a.editor.isVisible()  # first the region
    select(a.selector, 10, 20, 60, 50)
    c = a.countdown
    assert not a.editor.isVisible() and c.isVisible() and c.text() == "Capture in 2 s" and a.selector is None
    assert not (tmp_path / "out").exists()  # nothing before the end of the countdown
    assert c.frame.isVisible()
    assert c.frame.geometry().adjusted(3, 3, -3, -3) == QtCore.QRect(110, 20, 50, 30)  # around the region
    assert c.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert c.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    right = c.x() + c.width()  # right-aligned; the width depends on the digit in proportional fonts
    pointer(monkeypatch, 50, 40)
    a.capture("region")  # ignored, like Open editor
    a.capture("editor")
    assert a.selector is None and not a.editor.isVisible() and a.countdown is c
    assert "region ignored: a countdown is running" in caplog.text and "open editor ignored: a countdown" in caplog.text
    c.tick()
    assert c.text() == "Capture in 1 s" and c.x() + c.width() == right - 100  # follows the pointer to its screen
    screens[1].color = QtGui.QColor("red")  # a menu opened meanwhile
    c.tick()
    assert not c.isVisible() and not c.frame.isVisible() and a.countdown is c  # hidden first, so not in the image
    wait_for(lambda: a.countdown is None)
    files = list((tmp_path / "out").iterdir())
    assert len(files) == 1 and files[0].name.endswith("_region.png") and a.editor.isVisible() and a.selector is None
    img = QtGui.QImage(str(files[0]))
    assert img.size() == QtCore.QSize(50, 30) and img.pixelColor(5, 5) == QtGui.QColor("red")
    assert a.settings["last_region"] == {"screen": "fake100", "rect": [10, 20, 50, 30]}  # F-77
    a.editor.hide()


def test_delayed_region_is_cancelled(qapp, tmp_path, monkeypatch):
    two_screens(monkeypatch)
    pointer(monkeypatch, 50, 40)
    a = make_app(tmp_path, monkeypatch)
    a.capture("editor")
    a.capture("delay")
    wait_for(lambda: a.selector is not None)
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)  # in the selection: no countdown
    assert a.countdown is None and a.editor.isVisible()
    a.capture("delay")
    wait_for(lambda: a.selector is not None)
    select(a.selector, 10, 20, 60, 50)
    c = a.countdown
    a.capture("delay")  # in the countdown: the same shortcut
    assert a.countdown is None and not c.isVisible() and not c.frame.isVisible() and not c.timer.isActive()
    assert a.editor.isVisible() and not (tmp_path / "out").exists()
    a.editor.hide()


def test_delayed_region_screen_unplugged_in_the_countdown(qapp, tmp_path, monkeypatch):
    screens = two_screens(monkeypatch)
    pointer(monkeypatch, 150, 40)
    a = make_app(tmp_path, monkeypatch)
    messages = tray_messages(a, monkeypatch)
    a.capture("delay")
    select(a.selector, 10, 20, 60, 50)
    a.countdown.cancel()  # not 5 seconds
    del screens[1]
    a.countdown_done()
    assert "no longer fits" in messages[0] and a.countdown is None and not (tmp_path / "out").exists()


# --- window mode (F-02) ---------------------------------------------------------------------

def window_mode(tmp_path, monkeypatch, native):
    two_screens(monkeypatch)
    monkeypatch.setattr(app_module.windowlist, "list_windows", lambda: native)
    monkeypatch.setattr(app_module, "native_scales",
                        lambda: [(QtCore.QRect(0, 0, 100, 80), 1.0), (QtCore.QRect(100, 0, 100, 80), 1.0)])
    a = make_app(tmp_path, monkeypatch)
    a.capture("window")
    return a


def test_window_click_captures_the_topmost_window_cut_to_the_screen(qapp, tmp_path, monkeypatch):
    # topmost first: a small window on the right screen over a wide one across both screens
    a = window_mode(tmp_path, monkeypatch, [QtCore.QRect(120, 10, 30, 20), QtCore.QRect(50, 30, 100, 40)])
    right = a.selector.overlays[1]
    QtTest.QTest.mouseClick(right, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(25, 15))  # global 125,15
    files = list((tmp_path / "out").glob("*_window.png"))
    assert a.selector is None and len(files) == 1
    assert QtGui.QImage(str(files[0])).size() == QtCore.QSize(30, 20)
    a.editor.hide()  # otherwise the capture waits for the editor to disappear (F-06)
    a.capture("window")
    QtTest.QTest.mouseClick(a.selector.overlays[0], Qt.MouseButton.LeftButton, pos=QtCore.QPoint(60, 50))
    second = sorted((tmp_path / "out").glob("*_window*.png"))[-1]
    img = QtGui.QImage(str(second))
    assert img.size() == QtCore.QSize(50, 40)  # only the part on the left screen
    assert img.pixelColor(10, 10) == QtGui.QColor("blue")


def test_window_hover_highlights_window_and_empty_click_waits(qapp, tmp_path, monkeypatch):
    a = window_mode(tmp_path, monkeypatch, [QtCore.QRect(120, 10, 30, 20)])
    monkeypatch.setattr(app_module.QtGui.QCursor, "pos", staticmethod(lambda: QtCore.QPoint(125, 15)))
    img = a.selector.overlays[1].grab().toImage()
    assert img.pixelColor(21, 11) == app_module.RED  # frame drawn inside the window edge at 20,10
    assert img.pixelColor(30, 20) == QtGui.QColor("green")  # window inside: undimmed
    assert img.pixelColor(80, 60) != QtGui.QColor("green")  # outside: dimmed
    QtTest.QTest.mouseClick(a.selector.overlays[0], Qt.MouseButton.LeftButton, pos=QtCore.QPoint(5, 5))
    assert a.selector is not None and not (tmp_path / "out").exists()  # no window there
    QtTest.QTest.keyClick(a.selector.overlays[0], Qt.Key.Key_Escape)
    assert a.selector is None and not (tmp_path / "out").exists()


def test_window_list_failure_is_logged(qapp, tmp_path, monkeypatch, caplog):
    def broken():
        raise OSError("no window manager")
    a = make_app(tmp_path, monkeypatch)
    monkeypatch.setattr(app_module.windowlist, "list_windows", broken)
    a.capture("window")
    assert a.selector is None and "could not list the windows" in caplog.text and "no window manager" in caplog.text


# --- Steps (F-10 to F-16) --------------------------------------------------------------------

class FakeListener:
    """Stands in for pynput.mouse.Listener; tests call `on_click` like the listener thread."""
    last = None

    def __init__(self, on_click):
        self.on_click, self.running = on_click, False
        FakeListener.last = self

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def is_alive(self):
        return self.running


@pytest.fixture
def fake_pynput(monkeypatch):
    mouse = types.SimpleNamespace(Listener=FakeListener)
    monkeypatch.setitem(sys.modules, "pynput", types.SimpleNamespace(mouse=mouse))
    monkeypatch.setitem(sys.modules, "pynput.mouse", mouse)


def button(name):
    return types.SimpleNamespace(name=name)


def is_mark(colour):
    return colour.red() > 180 and colour.green() < 120


def start_steps(a):
    a.hotkeys.triggered.emit("steps")
    QtTest.QTest.mousePress(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(10, 20))
    QtTest.QTest.mouseRelease(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(110, 80))
    return a.steps


def test_steps_records_clicks_inside_and_final_image(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    assert steps is not None and a.selector is None
    assert steps.frame.isVisible() and steps.frame.geometry() == QtCore.QRect(7, 17, 106, 66)  # around 10,20 100x60
    assert not steps.frame.mask().contains(QtCore.QPoint(50, 30))  # inside stays clickable
    assert a.steps_action.text().startswith("Stop steps")
    folder = steps.folder
    assert folder.parent == tmp_path / "out" and folder.name.endswith("_steps")
    steps.frame.hide()  # offscreen Qt ignores the mask, so the red frame would fill the grabs
    click = FakeListener.last.on_click
    click(50, 40, button("left"), True)
    click(50, 40, button("left"), False)   # release: nothing
    click(60, 50, button("right"), True)
    click(60, 50, button("middle"), True)  # neither left nor right
    click(300, 300, button("left"), True)  # outside the region
    QtCore.QCoreApplication.processEvents()
    assert sorted(p.name for p in folder.iterdir()) == ["001.png", "002.png"]
    first = QtGui.QImage(str(folder / "001.png"))
    assert first.size() == QtCore.QSize(100, 60)
    assert is_mark(first.pixelColor(40 + 14, 20))  # ring around the click at 40,20 in the region

    a.capture("region")  # ignored while recording
    assert a.selector is None and not list((tmp_path / "out").glob("*.png"))
    a.hotkeys.triggered.emit("steps")  # same shortcut stops
    assert a.steps is None and not steps.frame.isVisible() and not FakeListener.last.running
    assert a.steps_action.text().startswith("Steps")
    assert sorted(p.name for p in folder.iterdir()) == ["001.png", "002.png", "003.png"]
    final = QtGui.QImage(str(folder / "003.png"))
    assert final.size() == QtCore.QSize(100, 60)
    assert not any(is_mark(final.pixelColor(x, y)) for x in range(100) for y in range(60))
    assert a.editor.isVisible() and a.editor.entry == folder  # F-17: one entry, first image
    assert a.editor.windowTitle().endswith(f"{folder.name} - 1 / 3") and a.editor.next_action.isVisible()


def test_steps_hide_the_editor_and_leave_the_clipboard_alone(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    a.capture("fullscreen")
    QtGui.QGuiApplication.clipboard().setText("before")
    a.capture("steps")
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    QtTest.QTest.mousePress(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(10, 20))
    QtTest.QTest.mouseRelease(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(110, 80))
    assert a.steps is not None and not a.editor.isVisible()  # F-06: hidden during the whole recording
    a.steps.frame.hide()
    FakeListener.last.on_click(50, 40, button("left"), True)
    QtCore.QCoreApplication.processEvents()
    assert not a.editor.isVisible()
    a.capture("steps")
    assert a.editor.isVisible() and a.editor.windowTitle().endswith("1 / 2")
    assert QtGui.QGuiApplication.clipboard().text() == "before"  # F-17
    a.editor.hide()


def test_steps_mark_switched_off(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    a.settings["steps"] = {"ring": False, "number": False}
    steps = start_steps(a)
    steps.frame.hide()  # offscreen Qt ignores the mask
    FakeListener.last.on_click(50, 40, button("left"), True)
    QtCore.QCoreApplication.processEvents()
    img = QtGui.QImage(str(steps.folder / "001.png"))
    assert not any(is_mark(img.pixelColor(x, y)) for x in range(100) for y in range(60))
    a.capture("steps")


def test_steps_cancelled_selection_records_nothing(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    a.capture("steps")
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    assert a.selector is None and a.steps is None and not (tmp_path / "out").exists()


def test_steps_dead_listener_warns(qapp, tmp_path, monkeypatch, fake_pynput, caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    FakeListener.last.running = False  # e.g. X RECORD missing or macOS permission refused
    steps.check_listener()
    assert "cannot see your clicks" in a.box.text() and "alive False" in caplog.text
    a.capture("steps")


@pytest.mark.parametrize("listen, clicks, warns", [(False, 0, True), (False, 1, False), (True, 0, False)])
def test_steps_macos_listen_permission(qapp, tmp_path, monkeypatch, fake_pynput, listen, clicks, warns):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(app_module, "mac_listen_allowed", lambda: listen)
    steps.n = clicks  # a click that already made an image proves the listener works
    steps.check_listener()
    assert (a.box is not None and "cannot see your clicks" in a.box.text()) == warns
    monkeypatch.setattr(sys, "platform", "linux")
    a.capture("steps")


# --- macOS permissions at the start (F-79) ---------------------------------------------------

def permissions(monkeypatch, screen, accessibility, listen):
    monkeypatch.setattr(app_module, "mac_screen_capture_allowed", lambda: screen)
    monkeypatch.setattr(app_module, "mac_accessibility_allowed", lambda: accessibility)
    monkeypatch.setattr(app_module, "mac_listen_allowed", lambda: listen)


def test_mac_permissions_window(qapp, tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    path.write_text('{"delay": 7}', encoding="utf-8")
    asked = []
    monkeypatch.setattr(app_module, "mac_request", asked.append)
    permissions(monkeypatch, True, True, True)
    assert app_module.mac_permissions(load_settings(path), path) is None

    permissions(monkeypatch, True, False, False)
    w = app_module.mac_permissions(load_settings(path), path)
    assert w.isVisible() and not w.isModal() and list(w.allow) == ["Accessibility", "Input Monitoring"]
    w.allow["Accessibility"].click()
    w.allow["Input Monitoring"].click()
    assert asked == ["Accessibility", "Input Monitoring"] and w.isVisible()
    w.close()  # no answer, as when macOS restarts screenshot: comes back
    w = app_module.mac_permissions(load_settings(path), path)
    w.later.click()
    assert not w.isVisible() and json.loads(path.read_text(encoding="utf-8")) == {"delay": 7, "permissions_asked": app_module.VERSION}
    assert app_module.mac_permissions(load_settings(path), path) is None

    permissions(monkeypatch, False, True, True)  # no capture works without this one: every start
    w = app_module.mac_permissions(load_settings(path), path)
    assert list(w.allow) == ["Screen Recording"]
    w.close()
    permissions(monkeypatch, True, False, True)  # the next version asks again
    monkeypatch.setattr(app_module, "VERSION", "99.0.0")
    w = app_module.mac_permissions(load_settings(path), path)
    assert w is not None
    w.close()


def test_mac_permissions_later_with_broken_settings(qapp, tmp_path, monkeypatch, caplog):
    path = tmp_path / "settings.json"
    path.write_text("{broken", encoding="utf-8")
    permissions(monkeypatch, True, False, True)
    w = app_module.mac_permissions(load_settings(path), path)
    w.later.click()
    assert not w.isVisible() and "could not store the answer" in caplog.text
    assert path.read_text(encoding="utf-8") == "{broken"


@pytest.mark.parametrize("name, call", [("Screen Recording", "CGRequestScreenCaptureAccess"),
                                        ("Input Monitoring", "CGRequestListenEventAccess"),
                                        ("Accessibility", "AXIsProcessTrustedWithOptions")])
@pytest.mark.parametrize("fails", [False, True])
def test_mac_request(qapp, monkeypatch, caplog, name, call, fails):
    calls, urls = [], []

    def record(*args):
        calls.append(args)
        if fails:
            raise OSError("no such call")
    system = types.SimpleNamespace(**{call: record}, kAXTrustedCheckOptionPrompt="prompt")
    monkeypatch.setattr(app_module.ctypes, "CDLL", lambda path: system)
    monkeypatch.setitem(sys.modules, "HIServices", system)
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda url: urls.append(url.toString()) or True)
    app_module.mac_request(name)
    assert calls == [({"prompt": True},) if name == "Accessibility" else ()]
    assert urls == ["x-apple.systempreferences:com.apple.preference.security?" + app_module.MAC_PERMISSIONS[name][1]]
    assert ("could not request" in caplog.text) == fails  # the page opens anyway


@pytest.mark.skipif(sys.platform != "darwin", reason="asks the real macOS")
def test_mac_calls_exist(qapp, caplog):
    import HIServices
    assert callable(HIServices.AXIsProcessTrustedWithOptions) and HIServices.kAXTrustedCheckOptionPrompt
    cg = app_module.ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    assert cg.CGRequestScreenCaptureAccess and cg.CGRequestListenEventAccess  # looked up only: no prompt
    for check in (app_module.mac_screen_capture_allowed, app_module.mac_accessibility_allowed, app_module.mac_listen_allowed):
        assert check() in (True, False)
    assert "could not check" not in caplog.text


def test_steps_without_pynput_backend_warns(qapp, tmp_path, monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "pynput", None)  # import fails
    a = make_app(tmp_path, monkeypatch)
    assert start_steps(a) is None
    assert "could not start the step recording" in caplog.text and "could not start" in a.box.text()
    assert a.steps_action.text().startswith("Steps")


# --- Steps control window (F-18) -------------------------------------------------------------

def click(x, y):
    FakeListener.last.on_click(x, y, button("left"), True)
    QtCore.QCoreApplication.processEvents()


def test_control_window_shows_the_count_and_sits_below_right(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)  # region 10,20 100x60
    c = steps.control
    assert c.isVisible() and c.label.text() == "0 images"
    flags = c.windowFlags()
    assert flags & Qt.WindowType.WindowStaysOnTopHint and flags & Qt.WindowType.WindowDoesNotAcceptFocus
    assert c.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for b in (c.pause, c.stop, c.cancel))
    assert c.geometry().top() > 80 + app_module.BORDER and not c.geometry().intersects(steps.frame.geometry())
    steps.frame.hide()  # offscreen Qt ignores the mask
    click(50, 40)
    click(60, 50)
    assert c.label.text() == "2 images"
    a.capture("steps")
    assert not c.isVisible() and c.label.text() == "2 images"  # final image not counted
    a.editor.hide()


def test_click_mark_switches_in_the_control_window(qapp, tmp_path, monkeypatch, fake_pynput):
    """F-86: from the next image on, stored, and the number stays the number of the image."""
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    steps.frame.hide()  # offscreen Qt ignores the mask
    ring, number = steps.control.marks["ring"], steps.control.marks["number"]
    assert ring.isChecked() and number.isChecked() and number.toolTip() == "Step number: on"
    assert steps.control.testAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)  # it is never the active window
    assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for b in (ring, number))

    def shown():
        """(ring, number) as drawn in the image of a click at 40,20 in the region; the badge is below right of it."""
        click(50, 40)
        img = QtGui.QImage(str(steps.folder / f"{steps.n:03}.png"))
        return is_mark(img.pixelColor(40 - 14, 20)), any(is_mark(img.pixelColor(x, 39)) for x in range(58, 80))

    def stored():
        return json.loads(a.settings_path.read_text(encoding="utf-8"))["steps"]
    assert shown() == (True, True)
    QtTest.QTest.mouseClick(number, Qt.MouseButton.LeftButton)
    assert shown() == (True, False) and stored()["number"] is False and number.toolTip() == "Step number: off"
    steps.control.pause.click()
    QtTest.QTest.mouseClick(ring, Qt.MouseButton.LeftButton)  # also while paused
    steps.control.pause.click()
    assert shown() == (False, False) and stored() == {"number": False, "ring": False}
    drawn = []
    monkeypatch.setattr(app_module, "draw_mark", lambda pixmap, pos, n, *switches: drawn.append((n, *switches)))
    QtTest.QTest.mouseClick(number, Qt.MouseButton.LeftButton)
    click(50, 40)
    assert drawn == [(4, False, True)]  # 004.png shows 4
    a.capture("steps")
    a.editor.hide()
    again = start_steps(a)
    assert not again.control.marks["ring"].isChecked() and again.control.marks["number"].isChecked()
    a.capture("steps")
    a.editor.hide()


def test_click_mark_applies_even_if_it_cannot_be_saved(qapp, tmp_path, monkeypatch, fake_pynput, caplog):
    a = make_app(tmp_path, monkeypatch)
    told = []
    monkeypatch.setattr(a.tray, "showMessage", lambda *args: told.append(args[1]))
    a.settings_path.write_text("{broken", encoding="utf-8")
    steps = start_steps(a)
    steps.control.marks["ring"].click()
    assert steps.mark["ring"] is False and not steps.control.marks["ring"].isChecked()
    assert "could not be saved" in told[-1] and "could not save the click mark" in caplog.text
    assert a.settings_path.read_text(encoding="utf-8") == "{broken"
    a.capture("steps")
    a.editor.hide()


def test_tooltip_of_the_control_window_goes_with_the_pointer(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    c = start_steps(a).control
    QtWidgets.QToolTip.showText(c.pos(), "Step number: on", c)
    assert QtWidgets.QToolTip.isVisible()
    QtWidgets.QApplication.sendEvent(c, QtCore.QEvent(QtCore.QEvent.Type.Leave))
    assert not QtWidgets.QToolTip.isVisible()  # else it could be in the next image
    a.capture("steps")
    a.editor.hide()


def drag(c, by):
    QtTest.QTest.mousePress(c, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(2, 2))
    # QTest.mouseMove sends no button state offscreen, so the move event is sent by hand
    move = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, QtCore.QPointF(2, 2),
                             QtCore.QPointF(c.mapToGlobal(QtCore.QPoint(2, 2)) + by),
                             Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(c, move)
    QtTest.QTest.mouseRelease(c, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(2, 2))


def test_control_window_is_moved_by_dragging_but_not_into_the_region(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    c = steps.control
    start = c.pos()
    drag(c, QtCore.QPoint(30, 15))
    assert c.pos() == start + QtCore.QPoint(30, 15)
    drag(c, QtCore.QPoint(-30, -30))  # its top edge would reach the frame
    assert c.pos() == start + QtCore.QPoint(30, 15) and not c.geometry().intersects(steps.frame.geometry())
    drag(c, QtCore.QPoint(0, -21))  # just outside the frame: allowed
    assert c.geometry().top() == steps.frame.geometry().bottom() + 1
    a.capture("steps")


def test_no_control_window_when_the_region_fills_the_only_screen(qapp, tmp_path, monkeypatch, fake_pynput, caplog):
    caplog.set_level("INFO", "screenshot")
    messages = []
    a = make_app(tmp_path, monkeypatch)
    monkeypatch.setattr(a.tray, "showMessage", lambda *args: messages.append(args[1]))
    a.hotkeys.triggered.emit("steps")
    size = a.selector.size()
    QtTest.QTest.mousePress(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(-1, -1))  # 0,0 means centre
    QtTest.QTest.mouseRelease(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(size.width(), size.height()))
    steps = a.steps
    assert steps.rect.size() == size and not steps.control.isVisible()
    assert "Ctrl+Alt+S or the tray menu" in messages[0] and "no place for the control window" in caplog.text
    steps.frame.hide()  # offscreen Qt ignores the mask
    click(50, 40)
    assert [p.name for p in steps.folder.iterdir()] == ["001.png"]
    a.capture("region")
    assert messages[-1].endswith("the tray menu.")  # no Stop button to point at
    a.hotkeys.triggered.emit("steps")
    assert a.steps is None and sorted(p.name for p in steps.folder.iterdir()) == ["001.png", "002.png"]
    assert not steps.control.isVisible() and a.editor.isVisible()
    a.editor.hide()


def test_click_on_the_control_window_inside_the_region_makes_no_image(qapp, tmp_path, monkeypatch, fake_pynput,
                                                                     caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    steps.frame.hide()
    steps.control.move(30, 40)  # moved into the region 10,20 100x60
    g = steps.control.frameGeometry()
    click(g.center().x(), g.center().y())
    click(g.left(), g.top())
    assert list(steps.folder.iterdir()) == [] and "click on the control window ignored" in caplog.text
    click(g.left() - 2, g.top())  # just beside it, still in the region
    assert [p.name for p in steps.folder.iterdir()] == ["001.png"]
    a.capture("steps")


def test_pause_and_resume_keep_the_numbering_and_the_block(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    click(50, 40)
    steps.control.pause.click()
    assert steps.paused and steps.control.pause.text() == "Resume" and steps.frame.colour == app_module.PAUSED
    steps.frame.hide()
    click(50, 40)
    a.capture("region")  # other modes stay blocked while paused
    tray(a, Reason.Trigger)
    assert a.selector is None and a.steps is steps
    assert [p.name for p in steps.folder.iterdir()] == ["001.png"] and steps.control.label.text() == "1 image"
    steps.control.pause.click()
    assert not steps.paused and steps.control.pause.text() == "Pause" and steps.frame.colour == app_module.RED
    click(50, 40)
    assert sorted(p.name for p in steps.folder.iterdir()) == ["001.png", "002.png"]
    steps.control.pause.click()
    a.hotkeys.triggered.emit("steps")  # the shortcut stops also while paused, with a final image
    assert a.steps is None and sorted(p.name for p in steps.folder.iterdir()) == ["001.png", "002.png", "003.png"]
    assert a.editor.isVisible() and a.editor.entry == steps.folder
    a.editor.hide()


def test_stop_button_is_the_normal_stop(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    steps.frame.hide()
    click(50, 40)
    steps.control.stop.click()
    assert a.steps is None and not steps.control.isVisible() and not FakeListener.last.running
    assert sorted(p.name for p in steps.folder.iterdir()) == ["001.png", "002.png"]
    assert a.editor.isVisible() and a.editor.windowTitle().endswith("1 / 2")
    a.editor.hide()


def answer(monkeypatch, yes, during=None):
    """Replace the modal question by an answer; records each box asked."""
    asked = []

    def exec_(box):
        asked.append(box)
        if during:
            during()
        return QtWidgets.QMessageBox.StandardButton.Yes if yes else QtWidgets.QMessageBox.StandardButton.No
    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", exec_)
    return asked


def test_cancel_without_images_asks_nothing_and_brings_the_editor_back(qapp, tmp_path, monkeypatch, fake_pynput,
                                                                       caplog):
    caplog.set_level("INFO", "screenshot")
    asked = answer(monkeypatch, False)
    a = make_app(tmp_path, monkeypatch)
    a.capture("fullscreen")
    shown = a.editor.entry
    a.capture("steps")
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    QtTest.QTest.mousePress(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(10, 20))
    QtTest.QTest.mouseRelease(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(110, 80))
    steps = a.steps
    assert not a.editor.isVisible()
    steps.control.cancel.click()
    assert asked == [] and a.steps is None and not steps.folder.exists() and not FakeListener.last.running
    assert not steps.frame.isVisible() and not steps.control.isVisible()
    assert a.editor.isVisible() and a.editor.entry == shown  # F-06: back as it was, no Steps entry
    assert a.steps_action.text().startswith("Steps") and f"deleted {steps.folder} with 0 images" in caplog.text
    assert [p.name for p in (tmp_path / "out").iterdir()] == [shown.name]
    a.editor.hide()


def test_cancel_with_images_asks_once(qapp, tmp_path, monkeypatch, fake_pynput, caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    steps.frame.hide()
    click(50, 40)
    asked = answer(monkeypatch, False, during=lambda: click(50, 40))  # a click on the question itself
    steps.control.cancel.click()
    assert len(asked) == 1 and "1 image and folder" in asked[0].text()
    assert asked[0].windowFlags() & Qt.WindowType.WindowStaysOnTopHint  # above the control window
    assert a.steps is steps and [p.name for p in steps.folder.iterdir()] == ["001.png"]
    steps.on_click(50, 40, time.monotonic() - 0.01)  # pressed before "No" closed it, delivered later
    assert [p.name for p in steps.folder.iterdir()] == ["001.png"] and "cancel question" in caplog.text
    click(50, 40)
    assert sorted(p.name for p in steps.folder.iterdir()) == ["001.png", "002.png"]  # recording goes on
    asked = answer(monkeypatch, True)
    steps.control.cancel.click()
    assert len(asked) == 1 and a.steps is None and not steps.folder.exists() and not a.editor.isVisible()
    assert "with 2 images (001.png, 002.png)" in caplog.text


def test_shortcut_stop_during_the_question_keeps_the_recording(qapp, tmp_path, monkeypatch, fake_pynput):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    steps.frame.hide()
    click(50, 40)
    answer(monkeypatch, True, during=lambda: a.hotkeys.triggered.emit("steps"))
    steps.control.cancel.click()
    assert a.steps is None and sorted(p.name for p in steps.folder.iterdir()) == ["001.png", "002.png"]
    a.editor.hide()


def test_failed_cancel_deletion_is_logged_and_shown(qapp, tmp_path, monkeypatch, fake_pynput, caplog):
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    (steps.folder / "notes.txt").write_text("mine", encoding="utf-8")
    steps.control.cancel.click()
    assert a.steps is None and (steps.folder / "notes.txt").exists()
    assert "could not be deleted" in a.box.text() and str(steps.folder) in a.box.text()
    assert "could not delete" in caplog.text and "Traceback" in caplog.text


# --- left click on the tray icon (F-45) ------------------------------------------------------

def tray(a, *reasons, platform="linux"):
    """Clicks on the tray icon as on `platform` (F-45 differs on macOS); only the clicks see it."""
    with pytest.MonkeyPatch.context() as m:
        m.setattr(app_module.sys, "platform", platform)
        for r in reasons:
            a.tray.activated.emit(r)
    QtTest.QTest.qWait(app_module.MENU_DELAY_MS + 100)


Reason = QtWidgets.QSystemTrayIcon.ActivationReason


def test_tray_left_click_starts_one_region_capture(qapp, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    tray(a, Reason.Trigger, Reason.DoubleClick, Reason.Trigger, Reason.MiddleClick, Reason.Context)
    assert isinstance(a.selector, app_module.RegionSelector)
    assert caplog.text.count("capture requested: region") == 1  # a double click starts one selection
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    tray(a, Reason.DoubleClick, Reason.MiddleClick, Reason.Context)
    assert a.selector is None and caplog.text.count("capture requested") == 1


def test_tray_clicks_on_macos(qapp, tmp_path, monkeypatch):
    """Left click: region, as elsewhere; the menu comes with a right click or Ctrl+click."""
    a = make_app(tmp_path, monkeypatch)
    assert (a.tray.contextMenu() is None) == (sys.platform == "darwin")  # macOS would open it on every click
    opened = []
    monkeypatch.setattr(a.menu, "popup", opened.append)
    tray(a, Reason.Context, platform="darwin")
    with monkeypatch.context() as m:
        m.setattr(app_module.QtGui.QGuiApplication, "queryKeyboardModifiers",
                  staticmethod(lambda: Qt.KeyboardModifier.MetaModifier))
        tray(a, Reason.Trigger, platform="darwin")
    assert len(opened) == 2 and a.selector is None
    tray(a, Reason.MiddleClick, platform="darwin")
    assert len(opened) == 2 and a.selector is None
    tray(a, Reason.Trigger, Reason.DoubleClick, platform="darwin")
    assert len(opened) == 2 and isinstance(a.selector, app_module.RegionSelector)
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)


def test_no_menu_is_attached_to_the_icon_on_macos(qapp, tmp_path, monkeypatch):
    attached = []
    monkeypatch.setattr(app_module.QtWidgets.QSystemTrayIcon, "setContextMenu", lambda self, menu: attached.append(menu))
    make_app(tmp_path, monkeypatch)
    assert len(attached) == (0 if sys.platform == "darwin" else 1)


def test_tray_click_is_ignored_during_a_recording(qapp, tmp_path, monkeypatch, fake_pynput, caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    messages = []
    monkeypatch.setattr(a.tray, "showMessage", lambda *m: messages.append(m))
    tray(a, Reason.Trigger)
    assert a.selector is None and a.steps is steps and "region ignored: a step recording is running" in caplog.text
    assert "A step recording is running" in messages[0][1]
    a.capture("steps")


# --- open editor (F-60) ----------------------------------------------------------------------

def test_open_editor_shortcut_and_menu_entry(qapp, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    a.hotkeys.triggered.emit("editor")  # empty folder: a window without an image
    assert a.editor.isVisible() and a.editor.background is None and "open editor requested" in caplog.text
    a.editor.close()
    a.capture("fullscreen")
    shot = a.editor.entry
    a.editor.close()
    a.actions["editor"].trigger()
    QtTest.QTest.qWait(app_module.MENU_DELAY_MS + 100)
    assert a.editor.isVisible() and a.editor.entry == shot and a.selector is None
    a.hotkeys.triggered.emit("editor")  # open already: stays, not hidden as for a capture (F-06)
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    assert a.editor.isVisible() and a.editor.entry == shot and not a.restore_editor
    a.editor.hide()


def test_open_editor_is_ignored_during_a_selection(qapp, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    a.capture("fullscreen")
    a.capture("region")  # editor hidden first (F-06), the selection follows
    a.capture("editor")
    assert not a.editor.isVisible()
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    a.capture("editor")
    assert a.selector is not None and not a.editor.isVisible()
    assert caplog.text.count("open editor ignored: a selection is open") == 2
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    a.editor.hide()


def test_open_editor_is_ignored_during_a_recording(qapp, tmp_path, monkeypatch, fake_pynput, caplog):
    caplog.set_level("INFO", "screenshot")
    a = make_app(tmp_path, monkeypatch)
    steps = start_steps(a)
    a.capture("editor")
    assert not a.editor.isVisible() and a.steps is steps
    assert "open editor ignored: a step recording or scrolling capture is running" in caplog.text
    a.capture("steps")
    a.editor.hide()


# --- settings dialog, changing shortcuts, icon (F-41, F-43, F-44, F-51) ---------------------

class ReservingHotkeys(QtCore.QObject):
    """Stub that keeps its reservations in `active` and refuses the combinations in `taken`."""
    triggered = QtCore.Signal(str)
    taken, active = set(), {}

    def __init__(self, hotkeys, codes):
        super().__init__()
        ReservingHotkeys.codes = codes
        assert not set(hotkeys) & set(ReservingHotkeys.active)  # the previous ones were released first
        self.errors = [f"{t} ({m}) is already used by another program" for m, t in hotkeys.items() if t in self.taken]
        self.mine = {m: t for m, t in hotkeys.items() if t not in self.taken}
        ReservingHotkeys.active.update(self.mine)

    def close(self):
        for m in self.mine:
            del ReservingHotkeys.active[m]


NEW_KEYS = {"region": "Ctrl+Shift+1", "window": "Ctrl+Shift+2", "fullscreen": "Ctrl+Shift+3", "steps": "Ctrl+Shift+4",
            "video": "Ctrl+Shift+0", "scroll": "Ctrl+Shift+6", "editor": "Ctrl+Shift+5", "text": "Ctrl+Shift+7", "last": "Ctrl+Shift+8", "delay": "Ctrl+Shift+9"}


@pytest.fixture
def settings_app(qapp, tmp_path, monkeypatch):
    # never the real autostart entry: the Linux one in tmp_path on every platform, so no real
    # LaunchAgent or HKCU Run value; the platform default of these was bound at import
    for f in (autostart.entry_file, autostart.target, autostart.entry_text, autostart.read, autostart.write,
              autostart.remove):
        monkeypatch.setattr(f, "__defaults__", ("linux",))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    ReservingHotkeys.taken, ReservingHotkeys.active = set(), {}
    monkeypatch.setattr(app_module.hotkeys, "Hotkeys", ReservingHotkeys)
    path = tmp_path / "settings.json"
    path.write_text('{"editor": {"always_on_top": true}, "future": [1, "ä"], "hotkeys": {"later": "F9"}}',
                    encoding="utf-8")
    settings = default_settings()
    settings["capture_dir"] = str(tmp_path / "out")
    return app_module.App(settings, path)


def apply(a, tmp_path, keys=None):
    return a.apply_settings(str(tmp_path / "new"), keys or NEW_KEYS, 7, {"ring": False, "number": True}, False)


def test_tray_has_settings_and_own_icon(settings_app):
    labels = [act.text() for act in settings_app.menu.actions()]
    assert "Settings..." in labels and labels.index("Settings...") < labels.index("Quit")
    icon = settings_app.tray.icon()
    assert not icon.isNull() and icon.cacheKey() == QtWidgets.QApplication.windowIcon().cacheKey()
    img = app_module.app_icon().pixmap(64, 64).toImage()
    assert img.pixelColor(32, 32) == app_module.RED and img.pixelColor(0, 0).alpha() == 0


def test_changed_shortcuts_work_at_once_and_are_stored(settings_app, tmp_path):
    a = settings_app
    assert apply(a, tmp_path) == []
    assert ReservingHotkeys.active == NEW_KEYS and a.settings["hotkeys"] == NEW_KEYS
    assert [act.text() for act in a.menu.actions()][:10] == [
        "Region\tCtrl+Shift+1", "Delayed region\tCtrl+Shift+9", "Repeat last region\tCtrl+Shift+8", "Region as text\tCtrl+Shift+7", "Window\tCtrl+Shift+2", "Fullscreen\tCtrl+Shift+3",
        "Steps\tCtrl+Shift+4", "Video\tCtrl+Shift+0", "Scrolling\tCtrl+Shift+6", "Open editor\tCtrl+Shift+5"]
    a.hotkeys.triggered.emit("region")  # the new object is connected
    assert a.selector is not None
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    data = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert data["editor"] == {"always_on_top": True} and data["future"] == [1, "ä"]  # unknown keys survive
    assert data["hotkeys"] == {"later": "F9", **NEW_KEYS}
    assert data["delay"] == a.settings["delay"] == 7  # F-75
    assert data["capture_dir"] == str(tmp_path / "new") and data["steps"] == {"ring": False, "number": True}


def test_taken_shortcut_restores_the_previous_ones(settings_app, tmp_path):
    a = settings_app
    old = dict(a.settings["hotkeys"])
    ReservingHotkeys.taken = {"Ctrl+Shift+3"}
    errors = apply(a, tmp_path)
    assert "Ctrl+Shift+3 (fullscreen) is already used by another program" in errors
    assert "previous shortcuts are kept: Region Ctrl+Alt+R" in errors[-1]
    assert ReservingHotkeys.active == old and a.settings["hotkeys"] == old
    assert a.actions["fullscreen"].text() == "Fullscreen\tCtrl+Alt+F"
    data = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert data["hotkeys"] == {"later": "F9", **old}
    assert a.out == tmp_path / "new"  # the other settings still apply


def test_invalid_values_change_nothing(settings_app, tmp_path):
    a = settings_app
    before = (tmp_path / "settings.json").read_text(encoding="utf-8")
    errors = a.apply_settings("relative/dir", {**NEW_KEYS, "region": "Ctrl+Bogus+R", "steps": "ctrl+shift+2"},
                              5, {"ring": True, "number": True}, False)
    assert len(errors) == 3
    assert "must be an absolute path" in errors[0] and "Region: 'Ctrl+Bogus+R' is not a valid" in errors[1]
    assert "Window and Steps have the same shortcut" in errors[2]
    assert ReservingHotkeys.active == default_settings()["hotkeys"]
    assert (tmp_path / "settings.json").read_text(encoding="utf-8") == before


def test_steps_mark_and_folder_apply_at_once(settings_app, tmp_path, fake_pynput):
    a = settings_app
    running = start_steps(a)
    assert apply(a, tmp_path, keys=dict(a.settings["hotkeys"])) == []
    assert running.mark == a.settings["steps"] == {"ring": False, "number": True}  # F-86: also the running recording
    marks = running.control.marks
    assert not marks["ring"].isChecked() and marks["ring"].toolTip() == "Ring around the click: off"
    assert marks["number"].isChecked()
    assert a.out == a.editor.out == tmp_path / "new" and (tmp_path / "new").is_dir()
    a.capture("steps")


def test_broken_settings_file_is_not_overwritten(settings_app, tmp_path, caplog):
    (tmp_path / "settings.json").write_text("{broken", encoding="utf-8")
    errors = apply(settings_app, tmp_path)
    assert len(errors) == 1 and "could not be saved" in errors[0] and "not valid JSON" in errors[0]
    assert (tmp_path / "settings.json").read_text(encoding="utf-8") == "{broken"
    assert "could not save the settings" in caplog.text
    assert settings_app.settings["hotkeys"] == NEW_KEYS  # applied until quit


def record(dialog, mode, letter):
    """Press Ctrl+Alt+`letter` in the field of `mode`, with the native code this platform sends."""
    mods = Qt.KeyboardModifier.AltModifier | (Qt.KeyboardModifier.MetaModifier if sys.platform == "darwin"
                                              else Qt.KeyboardModifier.ControlModifier)
    code = app_module.hotkeys.parse(f"Ctrl+{letter}")[1]
    edit = dialog.keys[mode]
    edit.start()
    QtWidgets.QApplication.sendEvent(edit, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, ord(letter), mods, 0, code, 0))
    return code


def test_hotkeys_pause_while_the_dialog_is_open(settings_app, tmp_path):
    a = settings_app
    old = dict(a.settings["hotkeys"])
    assert ReservingHotkeys.active == old
    a.open_settings()
    d = a.dialog
    assert ReservingHotkeys.active == {} and a.hotkeys is None
    a.open_settings()
    assert a.dialog is d  # F-82: only one
    record(d, "region", "Q")
    assert d.keys["region"].text() == "Ctrl+Alt+Q"
    d.reject()  # Cancel: the old ones again
    assert ReservingHotkeys.active == old == a.settings["hotkeys"]
    a.open_settings()
    assert a.dialog.keys["region"].text() == "Ctrl+Alt+R"
    code = record(a.dialog, "region", "Q")
    a.dialog.accept()
    new = {**old, "region": "Ctrl+Alt+Q"}
    assert ReservingHotkeys.active == new and ReservingHotkeys.codes == {"Ctrl+Alt+Q": code}
    stored = load_settings(tmp_path / "settings.json")
    assert stored["hotkeys"] == new and stored["hotkey_codes"] == {"Ctrl+Alt+Q": code}
    a.open_settings()
    a.dialog.keys["region"].reset.click()
    a.dialog.accept()
    assert load_settings(tmp_path / "settings.json")["hotkey_codes"] == {}  # no stale code left
    assert ReservingHotkeys.active == old


def test_refused_hotkey_in_the_dialog_brings_the_old_ones_back(settings_app):
    a = settings_app
    old = dict(a.settings["hotkeys"])
    ReservingHotkeys.taken = {"Ctrl+Alt+Q"}
    a.open_settings()
    d = a.dialog
    record(d, "region", "Q")
    d.accept()
    assert d.isVisible() and "Ctrl+Alt+Q (region) is already used by another program" in d.box.text()
    assert a.settings["hotkeys"] == old and ReservingHotkeys.active == {}  # still open: paused
    assert "stay paused until the settings window is closed" in d.box.text() and "in use" not in d.box.text()
    d.close()
    assert ReservingHotkeys.active == old


def test_a_taken_unchanged_shortcut_does_not_stop_save(settings_app, tmp_path, monkeypatch):
    a = settings_app
    warnings = []
    monkeypatch.setattr(a, "warn", warnings.append)
    ReservingHotkeys.taken = {"Ctrl+Alt+L"}  # scroll, taken by another program while the program runs
    a.open_settings()
    a.dialog.delay.setValue(9)
    record(a.dialog, "region", "Q")
    a.dialog.accept()
    assert not a.dialog.isVisible() and len(warnings) == 1 and "Ctrl+Alt+L (scroll)" in warnings[0]
    stored = load_settings(tmp_path / "settings.json")
    assert stored["delay"] == 9 and stored["hotkeys"]["region"] == "Ctrl+Alt+Q"
    assert ReservingHotkeys.active == {m: t for m, t in stored["hotkeys"].items() if m != "scroll"}
    a.open_settings()
    a.dialog.accept()
    assert not a.dialog.isVisible() and len(warnings) == 1  # known by now


def test_cancel_does_not_repeat_the_conflicts_of_a_failed_save(settings_app, monkeypatch):
    a = settings_app
    warnings = []
    monkeypatch.setattr(a, "warn", warnings.append)
    ReservingHotkeys.taken = {"Ctrl+Alt+L", "Ctrl+Alt+Q"}
    a.open_settings()
    record(a.dialog, "region", "Q")
    a.dialog.accept()
    assert a.dialog.isVisible() and "not be reserved again either:\nCtrl+Alt+L (scroll)" in a.dialog.box.text()
    a.dialog.reject()
    assert warnings == []


def test_cancel_repeats_no_known_warning(settings_app, monkeypatch):
    a = settings_app
    warnings = []
    monkeypatch.setattr(a, "warn", warnings.append)
    ReservingHotkeys.taken = {"Ctrl+Alt+L"}  # taken by another program while the program runs
    for _ in range(2):
        a.open_settings()
        a.dialog.reject()
    assert len(warnings) == 1 and "Ctrl+Alt+L (scroll)" in warnings[0]
    ReservingHotkeys.taken = set()
    a.open_settings()
    a.dialog.accept()  # free again and saved
    ReservingHotkeys.taken = {"Ctrl+Alt+L"}
    a.open_settings()
    a.dialog.reject()
    assert len(warnings) == 2


def test_dialog_refuses_the_same_hotkey_twice(settings_app):
    a = settings_app
    a.open_settings()
    edit = a.dialog.keys["region"]
    record(a.dialog, "region", "W")
    assert edit.recording and edit.spec == "Ctrl+Alt+R"
    assert edit.hint.text() == "Ctrl+Alt+W is already the shortcut of Window."
    QtWidgets.QApplication.processEvents()
    labels = [w for w in a.dialog.findChildren(QtWidgets.QLabel) if w.isVisible() and w.wordWrap()]
    assert edit.hint in labels and all(w.height() >= w.heightForWidth(w.width()) for w in labels)  # nothing cut off
    record(a.dialog, "window", "Q")
    record(a.dialog, "region", "W")  # free now
    assert edit.spec == "Ctrl+Alt+W"
    a.dialog.keys["window"].reset.click()  # its default is taken now
    assert a.dialog.keys["window"].spec == "Ctrl+Alt+Q"
    assert "already the shortcut of Region" in a.dialog.keys["window"].hint.text()
    record(a.dialog, "region", "J")
    assert not a.dialog.keys["window"].hint.isVisible()  # outdated
    a.dialog.close()


def test_dialog_saves_and_stays_open_on_errors(settings_app, tmp_path):
    a = settings_app
    a.open_settings()
    d = a.dialog
    assert d.isVisible() and d.keys["region"].text() == "Ctrl+Alt+R" and d.ring.isChecked()
    assert not d.autostart.isEnabled() and "runs from source" in d.autostart_state.text()  # tests are not frozen
    d.keys["window"].spec = "Ctrl+Nope"  # as written by hand in the settings file
    d.accept()
    assert d.isVisible() and "not a valid shortcut" in d.box.text()
    assert d.keys["editor"].text() == "Ctrl+Alt+E"  # F-60: the fifth shortcut, checked like the others
    d.keys["editor"].spec = "ctrl+alt+r"
    d.accept()
    assert d.isVisible() and "Region and Open editor have the same shortcut" in d.box.text()
    d.keys["editor"].reset.click()
    record(d, "window", "Q")
    d.number.setChecked(False)
    assert d.delay.value() == 5
    d.delay.setValue(99)  # F-75: the field stops at 30
    d.folder.setText(str(tmp_path / "pics"))
    d.accept()
    assert not d.isVisible()
    assert a.settings["hotkeys"]["window"] == "Ctrl+Alt+Q" and a.settings["steps"]["number"] is False
    assert a.out == tmp_path / "pics" and a.settings["delay"] == 30


def test_autostart_entry_follows_the_checkbox(settings_app, tmp_path, monkeypatch):
    a = settings_app
    exe = "/opt/portable dir/screenshot"  # a Linux path: a Windows one gets its backslashes escaped in Exec
    monkeypatch.setattr(app_module.autostart, "program", lambda: exe)
    entry = tmp_path / "config" / "autostart" / "screenshot.desktop"
    keys = dict(a.settings["hotkeys"])
    assert a.apply_settings(str(tmp_path), keys, 5, {"ring": True, "number": True}, True) == []
    assert f'Exec="{exe}"' in entry.read_text(encoding="utf-8")
    a.open_settings()
    assert a.dialog.autostart.isChecked() and "starts this program" in a.dialog.autostart_state.text()
    a.dialog.close()
    entry.write_text(entry.read_text(encoding="utf-8").replace("portable dir", "old dir"), encoding="utf-8")
    a.open_settings()  # the folder was moved: the dialog says so
    assert a.dialog.autostart.isChecked() and "not this program" in a.dialog.autostart_state.text()
    a.dialog.accept()  # saving points it here again
    assert f'Exec="{exe}"' in entry.read_text(encoding="utf-8")
    assert a.apply_settings(str(tmp_path), keys, 5, {"ring": True, "number": True}, False) == []
    assert not entry.exists()


def test_autostart_refuses_a_translocated_mac_app(settings_app, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module.autostart, "program",
                        lambda: "/private/var/folders/x/AppTranslocation/1/d/screenshot.app/Contents/MacOS/screenshot")
    errors = settings_app.set_autostart(True)
    assert "temporary copy" in errors[0] and not (tmp_path / "config" / "autostart").exists()
