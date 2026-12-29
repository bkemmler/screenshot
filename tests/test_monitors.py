"""F-85: monitors Qt missed, and the self-restart that makes them usable."""
import json
import struct
import sys
import types
from pathlib import Path

import pytest
from PySide6 import QtCore

from screenshot import app as app_module
from screenshot import windowlist
from screenshot.app import screens_match
from test_app import FakeScreen, make_app, two_screens

LAPTOP, SECOND, THIRD = [0, 0, 1920, 1080], [1920, 0, 2560, 1440], [4480, 0, 1920, 1200]


def scales(*rects, scale=1.0):
    return [(QtCore.QRect(*r), scale) for r in rects]


def test_screens_match():
    assert screens_match([LAPTOP, SECOND, THIRD], scales(THIRD, LAPTOP, SECOND))  # the order does not matter
    assert not screens_match([LAPTOP, SECOND, THIRD], scales(LAPTOP, SECOND))  # the client's case
    assert not screens_match([LAPTOP, SECOND], scales(LAPTOP, [1920, 0, 1920, 1200]))  # outdated size
    assert not screens_match([LAPTOP, SECOND], scales(LAPTOP, [4480, 0, 2560, 1440]))  # outdated place
    assert not screens_match([LAPTOP], scales(LAPTOP, SECOND))  # unplugged, but still known
    assert screens_match([LAPTOP, LAPTOP], scales(LAPTOP))  # mirrored
    assert screens_match([[0, 0, 2560, 1440]], scales([0, 0, 1707, 960], scale=1.5))  # Qt rounded 1706.67


# FakeScreen: 100x80 at x; two_screens() gives Qt one at 0 and one at 100
KNOWN, MISSED = [[0, 0, 100, 80], [100, 0, 100, 80]], [[0, 0, 100, 80], [100, 0, 100, 80], [200, 0, 100, 80]]


@pytest.fixture
def setup(qapp, tmp_path, monkeypatch):
    """App with two known screens; `s.monitors` is the X server's answer, `s.started` the restarts."""
    s = types.SimpleNamespace(monitors=MISSED, started=[], quits=[], told=[])

    def ask():
        if isinstance(s.monitors, Exception):
            raise s.monitors
        return s.monitors
    s.screens = two_screens(monkeypatch)
    monkeypatch.setattr(windowlist, "x11_monitors", ask)
    monkeypatch.setattr(app_module.subprocess, "Popen", lambda args, **kw: s.started.append((args, kw)))
    monkeypatch.setattr(app_module.QtWidgets.QApplication, "quit", staticmethod(lambda: s.quits.append(1)))
    monkeypatch.delenv(app_module.RESTARTED_FOR, raising=False)
    s.app = make_app(tmp_path, monkeypatch)
    monkeypatch.setattr(s.app.tray, "showMessage", lambda title, text, *a: s.told.append(text))
    s.env = lambda monitors: monkeypatch.setenv(app_module.RESTARTED_FOR, json.dumps(monitors))
    s.again = lambda: make_app(tmp_path, monkeypatch)
    yield s
    s.app.editor.hide()


def test_restart_at_the_second_check_with_a_missed_monitor(setup, caplog):
    assert not setup.app.monitor_timer.isActive()  # offscreen platform: no X server to ask
    setup.app.check_monitors()
    assert not setup.started  # the monitors may just be registering
    setup.app.check_monitors()
    (args, kw), = setup.started
    assert args == [sys.executable, "-m", "screenshot"] and (Path(kw["cwd"]) / "screenshot" / "app.py").exists()
    assert json.loads(kw["env"][app_module.RESTARTED_FOR]) == MISSED
    assert setup.quits and setup.app.hotkeys is None  # free for the new process
    assert "but Qt knows [('fake0', 0, 0, 100, 80, 1.0), ('fake100', 100, 0, 100, 80, 1.0)]" in caplog.text


def test_no_restart_while_the_arrangement_changes_or_matches(setup):
    setup.app.check_monitors()
    setup.monitors = MISSED[1:]
    setup.app.check_monitors()  # differs again, but in another way
    setup.monitors = KNOWN
    setup.app.check_monitors()  # Qt noticed after all
    setup.monitors = MISSED
    setup.app.check_monitors()
    setup.monitors = []  # all monitors off
    setup.app.check_monitors()
    setup.app.check_monitors()
    assert not setup.started and not setup.told


def test_restart_waits_for_a_capture_and_the_editor(setup, qapp):
    a = setup.app
    a.capture("region")
    for _ in range(3):
        a.check_monitors()
    assert not setup.started
    a.selector._finish(app_module.grab(setup.screens[0]))  # the editor opens with the capture
    assert a.editor.isVisible() and "Close the editor" in setup.told[-1]
    a.check_monitors()
    assert not setup.started
    a.editor.close()
    a.check_monitors()
    assert len(setup.started) == 1


@pytest.mark.parametrize("name", ["countdown", "steps", "scroll", "video", "restore_editor"])
def test_restart_waits_for(setup, name):
    setattr(setup.app, name, True)
    for _ in range(3):
        setup.app.check_monitors()
    assert not setup.started
    setattr(setup.app, name, None)
    setup.app.check_monitors()
    assert len(setup.started) == 1


def test_restart_waits_for_the_settings(setup):
    setup.app.open_settings()
    for _ in range(3):
        setup.app.check_monitors()
    assert not setup.started
    setup.app.dialog.reject()
    setup.app.check_monitors()
    assert len(setup.started) == 1


def test_only_one_restart_per_arrangement(setup):
    setup.env(MISSED)
    a = setup.again()  # the process started for MISSED still misses the monitor
    told = []
    a.tray.showMessage = lambda title, text, *_: told.append(text)
    for _ in range(4):
        a.check_monitors()
    assert not setup.started and len(told) == 1 and "quit it and start it again" in told[0]
    assert app_module.RESTARTED_FOR not in app_module.os.environ  # not passed on to the text recognition
    setup.monitors = KNOWN
    a.check_monitors()  # unplugged: the next time may restart again
    setup.monitors = MISSED
    a.check_monitors()
    a.check_monitors()
    assert len(setup.started) == 1


def test_failed_restart_keeps_the_app_running(setup, monkeypatch, caplog):
    def fail(*_, **__):
        raise FileNotFoundError("moved")
    monkeypatch.setattr(app_module.subprocess, "Popen", fail)
    for _ in range(4):
        setup.app.check_monitors()
    assert not setup.quits and setup.app.hotkeys is not None  # the shortcuts work again
    assert len(setup.told) == 1 and caplog.text.count("could not restart") == 1


def test_x_server_error_is_logged_once(setup, caplog):
    setup.monitors = AttributeError("xrandr_get_monitors")
    for _ in range(3):
        setup.app.check_monitors()
    assert caplog.text.count("could not ask the X server") == 1 and not setup.started


def test_restart_of_the_appimage(setup, monkeypatch):
    monkeypatch.setattr(app_module.autostart, "program", lambda: "/apps/screenshot.AppImage")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/.mount_old/_internal")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/opt/lib")
    setup.app.restart(MISSED)
    (args, kw), = setup.started
    assert args == ["/apps/screenshot.AppImage"] and kw["start_new_session"]
    assert kw["env"]["LD_LIBRARY_PATH"] == "/opt/lib" and "LD_LIBRARY_PATH_ORIG" not in kw["env"]
    assert kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_extracted_appimage_is_not_restarted(setup, monkeypatch):
    monkeypatch.setattr(app_module.sys, "executable", "/tmp/appimage_extracted_1a2b/screenshot")
    setup.app.restart(MISSED)
    assert not setup.started and not setup.quits and setup.app.restarted_for == MISSED


def test_screen_changes_are_logged(qapp, caplog):
    caplog.set_level("INFO", "screenshot")

    class Screen(QtCore.QObject):
        geometryChanged = QtCore.Signal(QtCore.QRect)
        name, geometry, devicePixelRatio = FakeScreen.name, FakeScreen.geometry, FakeScreen.devicePixelRatio
        x = 0

    class Gui(QtCore.QObject):
        screenAdded, screenRemoved = QtCore.Signal(object), QtCore.Signal(object)
        first = Screen()

        def screens(self):
            return [self.first]
    gui, new = Gui(), Screen()
    new.x = 100
    app_module.watch_screens(gui)
    gui.screenAdded.emit(new)
    new.x = 300
    new.geometryChanged.emit(QtCore.QRect())
    gui.screenRemoved.emit(new)
    assert [r.getMessage() for r in caplog.records] == [
        "screen fake0 at 0,0 100x80 dpr 1.0", "screen added: fake100 at 100,0 100x80 dpr 1.0",
        "screen changed: fake300 at 300,0 100x80 dpr 1.0", "screen removed: fake300 at 300,0 100x80 dpr 1.0"]


def test_x11_monitors_reads_a_real_reply(monkeypatch):
    """Bytes as the X server sends them for RRGetMonitors, one monitor with one output, one with two."""
    pytest.importorskip("Xlib")
    from Xlib import display
    from Xlib.ext import randr

    def monitor(rect, outputs):
        return struct.pack("=IBBHhhHHII", 70, 0, 1, len(outputs), *rect, 300, 200) + struct.pack(f"={len(outputs)}I", *outputs)
    body = monitor(SECOND, [5, 6]) + monitor(LAPTOP, [4])
    data = struct.pack("=BxHIIII12x", 1, 1, len(body) // 4, 0, 2, 3) + body
    closed = []

    class Display:
        def screen(self):
            reply, _ = randr.GetMonitors._reply.parse_binary(data, None)
            return types.SimpleNamespace(root=types.SimpleNamespace(
                xrandr_get_monitors=lambda: types.SimpleNamespace(monitors=reply["monitors"])))

        def close(self):
            closed.append(1)
    monkeypatch.setattr(display, "Display", Display)
    assert windowlist.x11_monitors() == [LAPTOP, SECOND] and closed
