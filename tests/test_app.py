"""Capture flow on the offscreen platform, platform hotkeys replaced by a stub."""
import json
import sys
import types

import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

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

    def devicePixelRatio(self):
        return 1.0

    def grabWindow(self, _):
        pixmap = QtGui.QPixmap(100, 80)
        pixmap.fill(self.color)
        return pixmap


def two_screens(monkeypatch):
    screens = [FakeScreen(0, QtGui.QColor("blue")), FakeScreen(100, QtGui.QColor("green"))]
    monkeypatch.setattr(app_module.QtGui.QGuiApplication, "screens", staticmethod(lambda: screens))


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
    def broken(_hotkeys):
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
    assert labels[:4] == ["Region\tCtrl+Alt+R", "Window\tCtrl+Alt+W", "Fullscreen\tCtrl+Alt+F", "Steps\tCtrl+Alt+S"]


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


def test_steps_without_pynput_backend_warns(qapp, tmp_path, monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "pynput", None)  # import fails
    a = make_app(tmp_path, monkeypatch)
    assert start_steps(a) is None
    assert "could not start the step recording" in caplog.text and "could not start" in a.box.text()
    assert a.steps_action.text().startswith("Steps")


# --- settings dialog, changing shortcuts, icon (F-41, F-43, F-44, F-51) ---------------------

class ReservingHotkeys(QtCore.QObject):
    """Stub that keeps its reservations in `active` and refuses the combinations in `taken`."""
    triggered = QtCore.Signal(str)
    taken, active = set(), {}

    def __init__(self, hotkeys):
        super().__init__()
        assert not set(hotkeys) & set(ReservingHotkeys.active)  # the previous ones were released first
        self.errors = [f"{t} ({m}) is already used by another program" for m, t in hotkeys.items() if t in self.taken]
        self.mine = {m: t for m, t in hotkeys.items() if t not in self.taken}
        ReservingHotkeys.active.update(self.mine)

    def close(self):
        for m in self.mine:
            del ReservingHotkeys.active[m]


NEW_KEYS = {"region": "Ctrl+Shift+1", "window": "Ctrl+Shift+2", "fullscreen": "Ctrl+Shift+3", "steps": "Ctrl+Shift+4"}


@pytest.fixture
def settings_app(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))  # never the real autostart folder
    ReservingHotkeys.taken, ReservingHotkeys.active = set(), {}
    monkeypatch.setattr(app_module.hotkeys, "Hotkeys", ReservingHotkeys)
    path = tmp_path / "settings.json"
    path.write_text('{"editor": {"always_on_top": true}, "future": [1, "ä"], "hotkeys": {"later": "F9"}}',
                    encoding="utf-8")
    settings = default_settings()
    settings["capture_dir"] = str(tmp_path / "out")
    return app_module.App(settings, path)


def apply(a, tmp_path, keys=None):
    return a.apply_settings(str(tmp_path / "new"), keys or NEW_KEYS, {"ring": False, "number": True}, False)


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
    assert [act.text() for act in a.menu.actions()][:4] == [
        "Region\tCtrl+Shift+1", "Window\tCtrl+Shift+2", "Fullscreen\tCtrl+Shift+3", "Steps\tCtrl+Shift+4"]
    a.hotkeys.triggered.emit("region")  # the new object is connected
    assert a.selector is not None
    QtTest.QTest.keyClick(a.selector, Qt.Key.Key_Escape)
    data = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert data["editor"] == {"always_on_top": True} and data["future"] == [1, "ä"]  # unknown keys survive
    assert data["hotkeys"] == {"later": "F9", **NEW_KEYS}
    assert data["capture_dir"] == str(tmp_path / "new") and data["steps"] == {"ring": False, "number": True}


def test_taken_shortcut_restores_the_previous_ones(settings_app, tmp_path):
    a = settings_app
    old = dict(a.settings["hotkeys"])
    ReservingHotkeys.taken = {"Ctrl+Shift+3"}
    errors = apply(a, tmp_path)
    assert "Ctrl+Shift+3 (fullscreen) is already used by another program" in errors
    assert "previous shortcuts stay in use: Region Ctrl+Alt+R" in errors[-1]
    assert ReservingHotkeys.active == old and a.settings["hotkeys"] == old
    assert a.actions["fullscreen"].text() == "Fullscreen\tCtrl+Alt+F"
    data = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert data["hotkeys"] == {"later": "F9", **old}
    assert a.out == tmp_path / "new"  # the other settings still apply


def test_invalid_values_change_nothing(settings_app, tmp_path):
    a = settings_app
    before = (tmp_path / "settings.json").read_text(encoding="utf-8")
    errors = a.apply_settings("relative/dir", {**NEW_KEYS, "region": "Ctrl+Bogus+R", "steps": "ctrl+shift+2"},
                              {"ring": True, "number": True}, False)
    assert len(errors) == 3
    assert "must be an absolute path" in errors[0] and "Region: 'Ctrl+Bogus+R' is not a valid" in errors[1]
    assert "Window and Steps have the same shortcut" in errors[2]
    assert ReservingHotkeys.active == default_settings()["hotkeys"]
    assert (tmp_path / "settings.json").read_text(encoding="utf-8") == before


def test_steps_mark_and_folder_apply_at_once(settings_app, tmp_path, fake_pynput):
    a = settings_app
    running = start_steps(a)
    assert apply(a, tmp_path, keys=dict(a.settings["hotkeys"])) == []
    assert running.mark == {"ring": True, "number": True}  # a running recording keeps its mark
    assert a.settings["steps"] == {"ring": False, "number": True}
    assert a.out == a.editor.out == tmp_path / "new" and (tmp_path / "new").is_dir()
    a.capture("steps")


def test_broken_settings_file_is_not_overwritten(settings_app, tmp_path, caplog):
    (tmp_path / "settings.json").write_text("{broken", encoding="utf-8")
    errors = apply(settings_app, tmp_path)
    assert len(errors) == 1 and "could not be saved" in errors[0] and "not valid JSON" in errors[0]
    assert (tmp_path / "settings.json").read_text(encoding="utf-8") == "{broken"
    assert "could not save the settings" in caplog.text
    assert settings_app.settings["hotkeys"] == NEW_KEYS  # applied until quit


def test_dialog_saves_and_stays_open_on_errors(settings_app, tmp_path):
    a = settings_app
    a.open_settings()
    d = a.dialog
    assert d.isVisible() and d.keys["region"].text() == "Ctrl+Alt+R" and d.ring.isChecked()
    assert not d.autostart.isEnabled() and "runs from source" in d.autostart_state.text()  # tests are not frozen
    d.keys["window"].setText("Ctrl+Nope")
    d.accept()
    assert d.isVisible() and "not a valid shortcut" in d.box.text()
    d.keys["window"].setText("Ctrl+Alt+Q")
    d.number.setChecked(False)
    d.folder.setText(str(tmp_path / "pics"))
    d.accept()
    assert not d.isVisible()
    assert a.settings["hotkeys"]["window"] == "Ctrl+Alt+Q" and a.settings["steps"]["number"] is False
    assert a.out == tmp_path / "pics"


def test_autostart_entry_follows_the_checkbox(settings_app, tmp_path, monkeypatch):
    a = settings_app
    exe = str(tmp_path / "portable dir" / "screenshot")
    monkeypatch.setattr(app_module.autostart, "program", lambda: exe)
    entry = tmp_path / "config" / "autostart" / "screenshot.desktop"
    keys = dict(a.settings["hotkeys"])
    assert a.apply_settings(str(tmp_path), keys, {"ring": True, "number": True}, True) == []
    assert f'Exec="{exe}"' in entry.read_text(encoding="utf-8")
    a.open_settings()
    assert a.dialog.autostart.isChecked() and "starts this program" in a.dialog.autostart_state.text()
    a.dialog.close()
    entry.write_text(entry.read_text(encoding="utf-8").replace("portable dir", "old dir"), encoding="utf-8")
    a.open_settings()  # the folder was moved: the dialog says so
    assert a.dialog.autostart.isChecked() and "not this program" in a.dialog.autostart_state.text()
    a.dialog.accept()  # saving points it here again
    assert f'Exec="{exe}"' in entry.read_text(encoding="utf-8")
    assert a.apply_settings(str(tmp_path), keys, {"ring": True, "number": True}, False) == []
    assert not entry.exists()


def test_autostart_refuses_a_translocated_mac_app(settings_app, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module.autostart, "program",
                        lambda: "/private/var/folders/x/AppTranslocation/1/d/screenshot.app/Contents/MacOS/screenshot")
    errors = settings_app.set_autostart(True)
    assert "temporary copy" in errors[0] and not (tmp_path / "config" / "autostart").exists()
