"""F-73 scrolling capture: joining synthetic images (core.Stitcher) and the flow in the app,
with pynput, the pointer and the screen replaced by stand-ins."""
import sys
import types

import pytest
from PySide6 import QtCore, QtGui, QtTest

from screenshot import app as app_module
from screenshot import core
from screenshot.core import Stitcher, default_settings

Qt = QtCore.Qt

W, H = 40, 60  # region in image pixels


def page(height, seed=0, width=W):
    """A tall page in which every row differs from every other."""
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    for y in range(height):
        for x in range(width):
            image.setPixel(x, y, QtGui.qRgb((y * 7 + seed) % 256, (y // 37) % 256, (x * 5 + y) % 256))
    return image


def frame(source, top, header=0, footer=0):
    """The region scrolled to `top`; `header`/`footer` rows stay fixed like a sticky bar."""
    image = source.copy(0, top, W, H)
    p = QtGui.QPainter(image)
    p.fillRect(0, 0, W, header, QtGui.QColor("navy"))
    p.fillRect(0, H - footer, W, footer, QtGui.QColor("orange"))
    p.end()
    return image


def same(a, b):
    return a.convertToFormat(QtGui.QImage.Format.Format_RGB32) == b.convertToFormat(QtGui.QImage.Format.Format_RGB32)


def test_overlapping_images_are_joined_without_seam(qapp):
    src = page(200)
    s = Stitcher(frame(src, 0))
    assert [s.add(frame(src, top)) for top in (30, 60, 90)] == [30, 30, 30]
    assert s.add(frame(src, 90)) == 0  # the end of the page: nothing moved
    assert s.height() == 150 and same(s.image(), src.copy(0, 0, W, 150))


def test_uneven_steps_are_found(qapp):
    src = page(200)
    s = Stitcher(frame(src, 0))
    assert [s.add(frame(src, top)) for top in (17, 52, 70)] == [17, 35, 18]
    assert same(s.image(), src.copy(0, 0, W, 130))


def test_no_overlap_keeps_what_matched(qapp):
    src = page(300)
    s = Stitcher(frame(src, 0))
    assert s.add(frame(src, 30)) == 30
    assert s.add(frame(src, 30 + H)) is None  # jumped a whole region: never joined unchecked
    assert s.add(page(200, seed=99).copy(0, 0, W, H)) is None  # e.g. a video: every row changed
    assert same(s.image(), src.copy(0, 0, W, 90))


def test_a_moving_scrollbar_thumb_at_the_side_does_not_break_the_join(qapp):
    src = page(200)

    def with_thumb(top):  # a thumb in the right edge and a mark at the left, both moving with the page
        image = frame(src, top)
        p = QtGui.QPainter(image)
        p.fillRect(W - 3, 5 + top // 5, 3, 10, QtGui.QColor("gray"))
        p.fillRect(1, 40 - top // 3, 2, 4, QtGui.QColor("red"))
        p.end()
        return image

    s = Stitcher(with_thumb(0))
    assert [s.add(with_thumb(top)) for top in (30, 60)] == [30, 30]
    assert same(s.image().copy(4, 0, W - 8, 120), src.copy(4, 0, W - 8, 120))


def test_a_shadow_once_scrolled_and_a_hover_highlight_still_join(qapp):
    src = page(200)

    def browser(top, hover):  # like a browser: a shadow at the top once scrolled, a highlighted row band
        image = frame(src, top)
        p = QtGui.QPainter(image)
        if top:
            p.fillRect(0, 0, W, 4, QtGui.QColor(0, 0, 0, 60))
        p.fillRect(0, hover, W, 6, QtGui.QColor(255, 255, 0, 80))
        p.end()
        return image

    s = Stitcher(browser(0, 27))
    assert s.add(browser(30, 27)) == 30  # the band stayed under the pointer while the page moved
    assert s.add(page(200, seed=99).copy(0, 0, W, H)) is None  # still: something else entirely never joins


def test_a_single_image_is_returned_as_it_is(qapp):
    first = frame(page(100), 0)
    s = Stitcher(first)
    assert s.height() == H and same(s.image(), first)


def test_fixed_bars_at_top_and_bottom_appear_once(qapp):
    src = page(200)
    s = Stitcher(frame(src, 0, header=8, footer=5))
    assert s.add(frame(src, 25, header=8, footer=5)) == 25
    assert s.add(frame(src, 50, header=8, footer=5)) == 25
    result = s.image()
    assert result.height() == H + 50
    assert same(result.copy(0, 0, W, 8), frame(src, 0, header=8).copy(0, 0, W, 8))  # header once, on top
    assert same(result.copy(0, 8, W, H + 50 - 8 - 5), src.copy(0, 8, W, H + 50 - 8 - 5))
    assert same(result.copy(0, H + 45, W, 5), frame(src, 0, footer=5).copy(0, H - 5, W, 5))  # footer once, at the end


def test_height_limit_cuts_the_image(qapp, monkeypatch):
    monkeypatch.setattr(core, "MAX_SCROLL_HEIGHT", 100)
    src = page(300)
    s = Stitcher(frame(src, 0))
    for top in range(30, 150, 30):
        s.add(frame(src, top))
    assert s.height() == 180 and s.image().height() == 100
    assert same(s.image(), src.copy(0, 0, W, 100))


def test_hidpi_frames_keep_their_ratio(qapp):
    src = page(200)
    first, second = (QtGui.QPixmap.fromImage(frame(src, top)) for top in (0, 20))
    for pm in (first, second):
        pm.setDevicePixelRatio(2.0)
    s = Stitcher(first)
    assert s.add(second) == 20
    result = s.image()
    assert result.devicePixelRatio() == 2.0 and result.size() == QtCore.QSize(W, H + 20)


# --- the flow in the app -------------------------------------------------------------------

class StubHotkeys(QtCore.QObject):
    triggered = QtCore.Signal(str)
    errors = []

    def __init__(self, hotkeys, codes):
        super().__init__()


class Desk:
    """Stand-ins for the wheel, the pointer, the Esc listener and the scrolled application:
    one wheel unit scrolls 10 rows of a 300-row page shown in the 100x60 region."""
    UNIT = 10

    def __init__(self, src):
        self.src, self.offset, self.pointer, self.listeners, self.messages = src, 0, QtCore.QPoint(50, 40), [], []

    def scroll(self, _dx, dy):
        self.offset = min(self.offset - dy * self.UNIT, self.src.height() - 60)

    def grab(self):
        return QtGui.QPixmap.fromImage(self.src.copy(0, self.offset, 100, 60))


class FakeKeyListener:
    def __init__(self, on_press=None, on_click=None):
        self.on_press, self.on_click, self.running = on_press, on_click, False
        Desk.current.listeners.append(self)  # [0] the Esc listener, [1] the click listener

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


@pytest.fixture
def desk(qapp, tmp_path, monkeypatch):
    d = Desk.current = Desk(page(300, width=100))
    mouse = types.SimpleNamespace(Controller=lambda: types.SimpleNamespace(scroll=d.scroll), Listener=FakeKeyListener)
    keyboard = types.SimpleNamespace(Listener=FakeKeyListener)
    monkeypatch.setitem(sys.modules, "pynput", types.SimpleNamespace(mouse=mouse, keyboard=keyboard))
    monkeypatch.setitem(sys.modules, "pynput.mouse", mouse)
    monkeypatch.setitem(sys.modules, "pynput.keyboard", keyboard)
    monkeypatch.setattr(app_module.QtGui.QCursor, "pos", staticmethod(lambda: d.pointer))
    monkeypatch.setattr(app_module.QtGui.QCursor, "setPos", staticmethod(lambda p: setattr(d, "pointer", p)))
    monkeypatch.setattr(app_module.ScrollRecorder, "grab", lambda self: d.grab())
    monkeypatch.setattr(app_module, "SCROLL_WAIT_MS", 5)
    monkeypatch.setattr(app_module.hotkeys, "Hotkeys", StubHotkeys)
    settings = default_settings()
    settings["capture_dir"] = str(tmp_path / "out")
    d.app = app_module.App(settings, tmp_path / "settings.json")
    d.app.tray.showMessage = lambda *args: d.messages.append(args[1])
    return d


def start(d, height=60):
    a = d.app
    a.hotkeys.triggered.emit("scroll")
    QtTest.QTest.mousePress(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(10, 20))
    QtTest.QTest.mouseRelease(a.selector, Qt.MouseButton.LeftButton, pos=QtCore.QPoint(110, 20 + height))
    return a.scroll


def wait_done(d):
    for _ in range(100):
        if d.app.scroll is None:
            return
        QtTest.QTest.qWait(20)
    raise AssertionError("the scrolling capture did not end")


def saved(d):
    files = list(d.app.out.glob("*_scroll.png"))
    assert len(files) == 1
    return QtGui.QImage(str(files[0]))


def test_scrolls_to_the_end_and_delivers_one_image(desk):
    rec = start(desk)
    assert rec is not None and desk.pointer == rec.rect.center() and rec.frame.isVisible()
    wait_done(desk)
    assert desk.offset == 240 and rec.units == 4  # 1 unit moved 10 rows: 4 units keep a third of 60 rows
    assert same(saved(desk), desk.src)
    assert desk.pointer == QtCore.QPoint(50, 40) and not rec.frame.isVisible()
    assert [l.running for l in desk.listeners] == [False, False]
    assert desk.messages == [] and desk.app.editor.isVisible() and desk.app.editor.strip.count() == 1
    assert QtGui.QGuiApplication.clipboard().image().height() == 300
    desk.app.editor.hide()


@pytest.mark.parametrize("how", ["esc", "shortcut", "click"])
def test_the_user_stops_and_keeps_what_was_captured(desk, how):
    start(desk)
    if how == "esc":
        desk.listeners[0].on_press(types.SimpleNamespace(name="esc"))
    elif how == "shortcut":
        desk.app.hotkeys.triggered.emit("scroll")
    else:
        desk.listeners[1].on_click(70, 50, None, False)  # a release alone does not stop
        desk.listeners[1].on_click(70, 50, None, True)
    wait_done(desk)
    assert same(saved(desk), desk.src.copy(0, 0, 100, 60)) and desk.messages == []
    desk.app.editor.hide()


def test_esc_listener_on_macos_skips_the_keyboard_layout(monkeypatch):
    """Client, 2026-12-29: Scrolling ended the whole app, because pynput asks for the layout in its thread."""
    ran, pressed = [], []

    class Mixin:
        def _run(self):
            ran.append("tap")

    class Listener(Mixin):
        def __init__(self, on_press):
            self.on_press = lambda key, injected: on_press(key)

        def _run(self):
            raise AssertionError("asks for the keyboard layout: macOS ends the program")
    keyboard = types.SimpleNamespace(Listener=Listener, Key=types.SimpleNamespace(esc=types.SimpleNamespace(name="esc")))
    monkeypatch.setitem(sys.modules, "Quartz", types.SimpleNamespace(
        kCGEventKeyDown=10, kCGKeyboardEventKeycode=9, CGEventGetIntegerValueField=lambda event, field: event))
    monkeypatch.setattr(app_module.sys, "platform", "darwin")
    listener = app_module.key_listener(keyboard, pressed.append)
    listener._run()
    for event_type, code in ((10, 0x00), (11, 0x35), (12, 0x35), (10, 0x35)):  # A, Esc released, flags, Esc pressed
        listener._handle_message(None, event_type, code, None, False)
    assert ran == ["tap"] and pressed == [keyboard.Key.esc]


@pytest.mark.skipif(sys.platform != "darwin", reason="the real pynput listener of macOS")
def test_mac_esc_listener_never_asks_for_the_layout(monkeypatch):
    from pynput import keyboard
    from pynput.keyboard import _darwin
    from Quartz import CGEventCreateKeyboardEvent, kCGEventKeyDown
    asked, pressed = [], []
    monkeypatch.setattr(_darwin, "keycode_context", lambda: asked.append(1))
    listener = app_module.key_listener(keyboard, pressed.append)
    listener.start()
    listener.wait()  # the event tap is up, or refused without the permission
    listener._handle_message(None, kCGEventKeyDown, CGEventCreateKeyboardEvent(None, 0x35, True), None, False)
    listener.stop()
    listener.join(5)
    assert not asked and not listener.is_alive() and pressed == [keyboard.Key.esc]


def test_pointer_reported_elsewhere_than_set_still_scrolls(desk, monkeypatch):
    """X11 with several screens: QCursor.pos() did not return the point given to setPos."""
    monkeypatch.setattr(app_module.QtGui.QCursor, "setPos",
                        staticmethod(lambda p: setattr(desk, "pointer", p + QtCore.QPoint(500, -300))))
    start(desk)
    wait_done(desk)
    assert desk.offset == 240 and same(saved(desk), desk.src)
    desk.app.editor.hide()


def test_no_overlap_stops_with_a_message(desk, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "config_dir", lambda: tmp_path)
    desk.UNIT = 70  # one unit scrolls past the whole region
    start(desk)
    wait_done(desk)
    assert same(saved(desk), desk.src.copy(0, 0, 100, 60))
    assert "did not overlap" in desk.messages[0]
    assert QtGui.QImage(str(tmp_path / "scroll-no-overlap-2.png")).size() == QtCore.QSize(100, 60)
    desk.app.editor.hide()


def test_mouse_moves_do_not_stop_and_the_pointer_is_put_back(desk):
    """Logs of 2026-12-21: a settling hand (9,31 then 13,36 pixels) and a touchpad (330 pixels)."""
    wheel, moves, at = desk.scroll, [QtCore.QPoint(-9, -31), QtCore.QPoint(-229, -239), QtCore.QPoint(400, 0)], []

    def scroll(dx, dy):
        at.append(desk.pointer)
        wheel(dx, dy)
        if moves:
            desk.pointer = desk.pointer + moves.pop(0)

    rec = start(desk)
    rec.wheel.scroll = scroll
    wait_done(desk)
    assert desk.offset == 240 and same(saved(desk), desk.src) and desk.messages == []
    assert set(at) == {rec.rect.center()}  # every wheel step went to the middle of the region
    desk.app.editor.hide()


def test_a_low_region_is_refused(desk):
    start(desk, height=40)
    assert desk.app.scroll is None and not list(desk.app.out.glob("*_scroll.png"))
    assert "lower than 50 pixels" in desk.messages[0]


def test_other_captures_wait_while_scrolling(desk):
    start(desk)
    desk.app.capture("region")
    desk.app.capture("editor")
    assert desk.app.selector is None and not desk.app.editor.isVisible()
    wait_done(desk)
    desk.app.editor.hide()

