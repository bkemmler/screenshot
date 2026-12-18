"""Capture flow on the offscreen platform, X11 hotkeys replaced by a stub."""
from PySide6 import QtCore, QtGui, QtTest

from screenshot import app as app_module
from screenshot.core import default_settings

Qt = QtCore.Qt


class StubHotkeys(QtCore.QObject):
    triggered = QtCore.Signal(str)
    errors = []

    def __init__(self, hotkeys):
        super().__init__()


def make_app(tmp_path, monkeypatch, errors=()):
    StubHotkeys.errors = list(errors)
    monkeypatch.setattr(app_module.hotkeys_x11, "X11Hotkeys", StubHotkeys)
    settings = default_settings()
    settings["capture_dir"] = str(tmp_path / "out")
    return app_module.App(settings, tmp_path / "settings.json")


def test_fullscreen_saves_copies_and_previews(qapp, tmp_path, monkeypatch):
    a = make_app(tmp_path, monkeypatch)
    a.hotkeys.triggered.emit("fullscreen")
    files = list((tmp_path / "out").glob("*_fullscreen.png"))
    assert len(files) == 1
    size = qapp.primaryScreen().geometry().size()
    assert QtGui.QImage(str(files[0])).size() == size
    assert QtGui.QGuiApplication.clipboard().image().size() == size
    assert a.preview.isVisible() and files[0].name in a.preview.windowTitle()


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
    assert str(tmp_path / "settings.json") in a.box.text()


def test_no_x_connection_keeps_running(qapp, tmp_path, monkeypatch):
    def broken(_hotkeys):
        raise ConnectionRefusedError("no X server")
    monkeypatch.setattr(app_module.hotkeys_x11, "X11Hotkeys", broken)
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
    assert "not saved" in a.preview.windowTitle()
