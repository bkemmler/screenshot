"""Tray icon, capture flow and step recorder."""
import ctypes
import gc
import json
import os
import platform
import signal
import subprocess
import sys
import time
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import VERSION, autostart, windowlist
from .editor import Editor, enlarged, outside_env, toolbar_icon
from . import core
from .core import (DELAYS, LABELS, Stitcher, config_dir, control_pos, crop, default_settings, draw_mark, load_settings,
                   log, logical_rect, make_steps_dir, new_file, remove_steps_dir, save_png, save_step, setup_logging,
                   update_settings, window_at)
from .hotkeyedit import HotkeyEdit
from .microphone import MicrophoneChoice

if sys.platform == "win32":
    from . import hotkeys_win as hotkeys
elif sys.platform == "darwin":
    from . import hotkeys_mac as hotkeys
else:
    from . import hotkeys_x11 as hotkeys

Qt = QtCore.Qt
# shortcut: on macOS the live menu bar may stay above a stay-on-top window, so a drag cannot
# start there; raise the NSWindow level natively if users need that strip.
OVERLAY_FLAGS = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.X11BypassWindowManagerHint)  # ignored outside X11
RED = QtGui.QColor(230, 30, 30)
PAUSED = QtGui.QColor(255, 170, 0)  # frame colour of a paused Steps (F-18) or video recording (F-88)
MENU_DELAY_MS = 400  # let the tray menu disappear before the screen is grabbed
BORDER = 3  # width of the frame around the region of Steps and videos
VIDEO_INTERVAL_MS = 33  # F-88: 30 images per second
HIDE_DELAY_MS = 200  # let a hidden editor disappear from the screen before the grab (F-06)
SCROLL_WAIT_MS = 300  # F-73: after each wheel step, for the application to redraw
SCROLL_PROBES = (1, 4, 16)  # wheel units tried until the content moves: pynput's unit differs per platform
SCROLL_MIN_HEIGHT = 50  # logical pixels; lower regions are refused
MONITOR_CHECK_MS = 5000  # F-85: how often Qt's screens are compared with the X server's monitors
RESTARTED_FOR = "SCREENSHOT_RESTARTED_FOR"  # environment: the monitors a self-restart was made for


def app_icon():
    """Own tray and window icon (F-43), drawn here so there is no file to bundle:
    white capture corners and a red dot on a blue square."""
    pixmap = QtGui.QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pixmap)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor("#0078d4"))
    p.drawRoundedRect(2, 2, 60, 60, 12, 12)
    pen = QtGui.QPen(Qt.GlobalColor.white, 6)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    p.setPen(pen)
    for x, y, dx, dy in ((14, 14, 1, 1), (50, 14, -1, 1), (14, 50, 1, -1), (50, 50, -1, -1)):
        p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x, y + 11 * dy), QtCore.QPointF(x, y),
                                        QtCore.QPointF(x + 11 * dx, y)]))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(RED)
    p.drawEllipse(QtCore.QPointF(32, 32), 7, 7)
    p.end()
    return QtGui.QIcon(pixmap)


def check_settings(capture_dir, keys, codes):
    """Error messages for values of the settings dialog that can never work (F-51)."""
    errors = []
    if not capture_dir or not Path(capture_dir).expanduser().is_absolute():
        errors.append(f"The capture folder '{capture_dir}' must be an absolute path (~ is allowed).")
    parsed = {}
    for mode, text in keys.items():
        try:
            parsed[mode] = hotkeys.parse(text, codes)
        except ValueError as e:
            errors.append(f"{LABELS[mode]}: '{text}' is not a valid shortcut ({e}).")
    modes = list(parsed)
    for i, mode in enumerate(modes):
        for other in modes[i + 1:]:
            if parsed[mode] == parsed[other]:
                errors.append(f"{LABELS[mode]} and {LABELS[other]} have the same shortcut '{keys[mode]}'.")
    return errors


def native_scales():
    """[(logical geometry, scale)] of all screens for core.logical_rect. macOS reports
    windows and clicks in points, which already are Qt's logical pixels."""
    return [(s.geometry(), 1.0 if sys.platform == "darwin" else s.devicePixelRatio())
            for s in QtGui.QGuiApplication.screens()]


def log_screen(event, screen):
    g = screen.geometry()
    log.info("%s %s at %d,%d %dx%d dpr %s", event, screen.name(), g.x(), g.y(), g.width(), g.height(),
             screen.devicePixelRatio())


def watch_screens(app):
    """Log all screens now and every later change that Qt reports (F-85, all platforms)."""
    def watch(screen, event):
        log_screen(event, screen)
        screen.geometryChanged.connect(lambda _: log_screen("screen changed:", screen))

    for s in app.screens():
        watch(s, "screen")
    app.screenAdded.connect(lambda s: watch(s, "screen added:"))
    app.screenRemoved.connect(lambda s: log_screen("screen removed:", s))


def screens_match(monitors, scales):
    """F-85: does Qt know exactly the X server's `monitors` ([x, y, width, height] in native pixels)?
    `scales` as from native_scales(). Mirrored monitors share one place and count once."""
    known = [(g.x(), g.y(), g.width() * scale, g.height() * scale) for g, scale in scales]

    def near(a, b):  # 2 pixels: Qt rounds the logical size at fractional scale factors
        return all(abs(p - q) <= 2 for p, q in zip(a, b))
    return (all(any(near(m, k) for k in known) for m in monitors)
            and all(any(near(m, k) for m in monitors) for k in known))


def grab(screen):
    """Frozen image of `screen`, logged with everything needed to diagnose a black or
    empty capture (e.g. missing macOS Screen Recording permission) from the log alone."""
    shot = screen.grabWindow(0)  # screen grabs carry no mouse cursor (F-04)
    colours = 0
    if not shot.isNull():
        img = shot.toImage().scaled(4, 4)  # 16 samples; 1 colour hints at a blank capture
        colours = len({img.pixel(x, y) for x in range(4) for y in range(4)})
    g = screen.geometry()
    log.info("grabbed screen %s at %d,%d %dx%d dpr %s: pixmap %dx%d dpr %s null %s, %d colours in 16 samples",
             screen.name(), g.x(), g.y(), g.width(), g.height(), screen.devicePixelRatio(),
             shot.width(), shot.height(), shot.devicePixelRatio(), shot.isNull(), colours)
    return shot


def grab_region(screen, sel):
    """Live image of the logical rect `sel` on `screen` (F-10, F-73)."""
    if sys.platform == "darwin":  # Qt takes a rect there as global, not relative to `screen`: wrong screen
        return crop(screen.grabWindow(0), sel)
    return screen.grabWindow(0, *sel.getRect())  # only the region: fast (F-13, O-6)


def take_keyboard(overlay):
    overlay.grabKeyboard()  # X11: bypass-WM windows get no focus, Esc needs the grab
    if sys.platform != "linux":  # elsewhere the grab is Qt-internal: the window must be active for Esc
        overlay.raise_()
        overlay.activateWindow()
        QtCore.QTimer.singleShot(300, lambda: log.info("overlay active: %s", overlay.isActiveWindow()))


def screen_at(pos):
    """Screen containing the global logical point `pos`, or None (e.g. a gap between screens)."""
    return next((s for s in QtGui.QGuiApplication.screens() if s.geometry().contains(pos)), None)


def pointer_screen():
    return screen_at(QtGui.QCursor.pos()) or QtGui.QGuiApplication.primaryScreen()


class Countdown(QtWidgets.QLabel):
    """F-75: the seconds left, bottom right on the screen with the pointer, and a frame around the
    global logical `rect` that will be captured. Takes no focus and no clicks, so open menus stay
    open. Emits `done` once it has disappeared from the screen."""
    done = QtCore.Signal()

    def __init__(self, seconds, rect):
        super().__init__(None, OVERLAY_FLAGS | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setStyleSheet("background: white; color: #e61e1e; border: 1px solid #e61e1e; padding: 4px 10px; font-size: 20px;")
        self.left = seconds
        self.frame = Frame(rect)
        self.timer = QtCore.QTimer(self, interval=1000)
        self.timer.timeout.connect(self.tick)
        self.show_left()
        self.show()
        self.timer.start()

    def show_left(self):
        self.setText(f"Capture in {self.left} s")
        self.adjustSize()
        area = pointer_screen().availableGeometry()
        self.move(area.right() - self.width() - 15, area.bottom() - self.height() - 15)

    def tick(self):
        self.left -= 1
        if self.left > 0:
            self.show_left()
        elif self.left == 0:
            self.hide()
            self.frame.hide()
            self.timer.start(HIDE_DELAY_MS)
        else:
            self.timer.stop()
            self.done.emit()

    def cancel(self):
        self.timer.stop()
        self.hide()
        self.frame.hide()


class RegionSelector(QtWidgets.QWidget):
    """Full-screen overlay showing a frozen screenshot; drag selects a rectangle (F-01).
    With several screens it follows the pointer: the screen entered is frozen at that moment
    and covered, the one left runs live again. Emits `done` with the cropped pixmap, or None
    if cancelled by Esc or right click."""
    done = QtCore.Signal(object)

    def __init__(self, screen):
        super().__init__(None, OVERLAY_FLAGS)
        self.screen_ = screen  # not `screen`: QWidget.screen() is a method
        self.shot = grab(screen)
        self.origin = None
        self.sel = QtCore.QRect()
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.show()
        take_keyboard(self)
        QtCore.QTimer.singleShot(200, self.log_placement)
        # the overlay gets no mouse events from the other screens, so the pointer is polled
        self.timer = QtCore.QTimer(self, interval=50)
        self.timer.timeout.connect(self.follow_pointer)
        self.timer.start()

    def follow_pointer(self):
        """F-01: move to the screen under the pointer, unless a rectangle is being dragged."""
        screen = screen_at(QtGui.QCursor.pos())
        if self.origin is not None or screen is None or screen is self.screen_:
            return
        log.info("region: pointer moved from screen %s to %s", self.screen_.name(), screen.name())
        self.shot = grab(screen)  # before the overlay covers it
        self.screen_ = screen
        # Moving the mapped bypass-WM window stayed on the old screen under X11/Cinnamon (client test of
        # 1.1.0); place it while unmapped and map it again, as every ScreenOverlay is placed before show().
        self.hide()  # the screen left runs live again
        self.setGeometry(screen.geometry())
        self.show()
        take_keyboard(self)  # the grab ended with the unmap; Esc must keep working on the new screen
        QtCore.QTimer.singleShot(200, self.log_placement)

    def log_placement(self):
        """Where the window system really put the overlay, to compare with the screen grabbed."""
        g, handle = self.geometry(), self.windowHandle()
        log.info("region: overlay for screen %s is at %d,%d %dx%d, visible %s, Qt screen %s", self.screen_.name(),
                 g.x(), g.y(), g.width(), g.height(), self.isVisible(),
                 handle.screen().name() if handle and handle.screen() else None)

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        p.setClipRegion(QtGui.QRegion(self.rect()) - QtGui.QRegion(self.sel))
        p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 110))
        p.setClipping(False)
        if not self.sel.isEmpty():
            p.setPen(QtGui.QPen(RED, 1))
            p.drawRect(self.sel.adjusted(0, 0, -1, -1))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.origin = e.position().toPoint()
        else:
            self._finish(None)

    def mouseMoveEvent(self, e):
        if self.origin is not None:
            # QRectF: QRect(p1, p2) would include both corners and be one pixel too big
            drag = QtCore.QRectF(QtCore.QPointF(self.origin), e.position()).normalized().toRect()
            self.sel = drag & self.rect()
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.origin is not None:
            self.mouseMoveEvent(e)  # the release point is the final corner
            ok = self.sel.width() > 4 and self.sel.height() > 4
            if ok:
                g = self.geometry()
                log.info("region: cropped from the shot of screen %s, overlay at %d,%d %dx%d", self.screen_.name(),
                         g.x(), g.y(), g.width(), g.height())
            self._finish(crop(self.shot, self.sel) if ok else None)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self._finish(None)

    def _finish(self, pixmap):
        self.releaseKeyboard()
        self.close()
        self.done.emit(pixmap)


class ScreenPicker(QtCore.QObject):
    """One overlay per screen, each showing its screen frozen. Without `windows` the screen
    under the pointer is highlighted and a left click captures it (F-03). With `windows`
    (global logical rects, topmost first) the window under the pointer is highlighted and a
    click captures it, cut to the clicked screen (F-02). Emits `done` with the pixmap, or
    None if cancelled by Esc or right click."""
    done = QtCore.Signal(object)

    def __init__(self, screens, windows=None):
        super().__init__()
        shots = [grab(s) for s in screens]  # grab all before any overlay covers a screen
        self.windows = windows
        self.hot = None
        self.overlays = [ScreenOverlay(self, s, shot) for s, shot in zip(screens, shots)]
        take_keyboard(self.overlays[0])  # one suffices: Esc arrives there wherever the pointer is

    def target(self, pos):
        """Global logical rect to capture for a click at `pos`: the window or the screen."""
        if self.windows is None:
            return next((o.geometry() for o in self.overlays if o.geometry().contains(pos)), None)
        return window_at(self.windows, pos)

    def pointer_moved(self):
        hot = self.target(QtGui.QCursor.pos())
        if hot != self.hot:  # repaint the full-screen overlays only when the highlight changes
            self.hot = hot
            for o in self.overlays:
                o.update()

    def finish(self, pixmap):
        self.overlays[0].releaseKeyboard()
        for o in self.overlays:
            o.close()
        self.done.emit(pixmap)


class ScreenOverlay(QtWidgets.QWidget):
    def __init__(self, picker, screen, shot):
        super().__init__(None, OVERLAY_FLAGS)
        self.picker, self.name, self.shot = picker, screen.name(), shot
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)  # window mode: follow the pointer without a button down
        self.show()

    def local(self, rect):
        """Part of the global rect `rect` on this overlay, in overlay coordinates."""
        return rect.translated(-self.geometry().topLeft()) & self.rect() if rect else QtCore.QRect()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        # asking the cursor instead of tracking enter/leave also covers the pointer already being here at show()
        hot = self.local(self.picker.target(QtGui.QCursor.pos()))
        p.setClipRegion(QtGui.QRegion(self.rect()) - QtGui.QRegion(hot))
        p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 110))
        p.setClipping(False)
        if not hot.isEmpty():
            p.setPen(QtGui.QPen(RED, 4))
            p.drawRect(hot.adjusted(2, 2, -2, -2))

    def enterEvent(self, _):
        self.picker.pointer_moved()

    def leaveEvent(self, _):
        self.picker.pointer_moved()

    def mouseMoveEvent(self, _):
        self.picker.pointer_moved()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            self.picker.finish(None)
            return
        target = self.picker.target(self.geometry().topLeft() + e.position().toPoint())
        if target is None:  # window mode, no window under the pointer: keep waiting
            log.info("window: no window at the click, still picking")
            return
        part = self.local(target)
        log.info("%s: %d,%d %dx%d picked on screen %s", "fullscreen" if self.picker.windows is None else "window",
                 target.x(), target.y(), target.width(), target.height(), self.name)
        self.picker.finish(crop(self.shot, part))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.picker.finish(None)


class Frame(QtWidgets.QWidget):
    """Red border around the recorded region (F-11). It lies outside the region, so it is never
    in the images; the mask keeps the inside clickable even without a compositor."""

    def __init__(self, rect):
        super().__init__(None, OVERLAY_FLAGS | Qt.WindowType.WindowTransparentForInput)
        self.setGeometry(rect.adjusted(-BORDER, -BORDER, BORDER, BORDER))
        inner = QtCore.QRect(BORDER, BORDER, rect.width(), rect.height())
        self.setMask(QtGui.QRegion(self.rect()) - QtGui.QRegion(inner))
        self.colour = RED
        self.show()

    def show_paused(self, paused):
        self.colour = PAUSED if paused else RED
        self.update()

    def paintEvent(self, _):
        QtGui.QPainter(self).fillRect(self.rect(), self.colour)


STEP_MARKS = (("ring", "Ring around the click", "Click ring"), ("number", "Step number", "Number"))  # F-86
SOUNDS = (("microphone", "Microphone", "Microphone"), ("system", "System sound", "System sound"))  # F-89


class ControlWindow(QtWidgets.QWidget):
    """Control window of Steps (F-18: image count, click mark (F-86), Pause/Resume, Stop, Cancel) and of
    videos (F-88: running time instead of the count, F-89: sound switches as `marks`). Stays on top and
    never takes the keyboard focus (X11: WM_HINTS input false, Windows: WS_EX_NOACTIVATE,
    macOS: a non-activating panel), so typing keeps going to the recorded application.
    Frameless, so it is moved by dragging its background, never onto the region or its frame.
    Built hidden; place() shows it only if control_pos() finds a place, so a
    recording without a place keeps a hidden one and every caller works unchanged."""

    def __init__(self, rect, name="Steps recording", widest="9999 images", marks=STEP_MARKS):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)  # tool windows hide with an inactive app
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)  # this window is never the active one
        self.drag = None
        self.keep_out = rect.adjusted(-BORDER, -BORDER, BORDER, BORDER)  # region and frame (F-18)
        self.label = QtWidgets.QLabel()
        self.label.setMinimumWidth(self.label.fontMetrics().horizontalAdvance(widest))  # window keeps its size
        self.pause, self.stop, self.cancel = (QtWidgets.QPushButton(t) for t in ("Pause", "Stop", "Cancel"))
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 4, 4, 4)
        row.addWidget(self.label)
        self.marks = {}  # F-86, keys as in settings["steps"]; F-89, keys as in sound.open_stream()
        for key, label, icon in marks:
            b = self.marks[key] = QtWidgets.QToolButton(checkable=True, accessibleName=label)
            b.setIcon(toolbar_icon(icon, self.palette()))
            b.setIconSize(QtCore.QSize(20, 20))
            b.setStyleSheet("QToolButton { border: 1px solid transparent; border-radius: 4px; padding: 3px; }"
                            " QToolButton:hover { border-color: palette(mid); }"
                            " QToolButton:checked { border-color: #0078d4; background: rgba(0, 120, 212, 70); }")
        for b in (*self.marks.values(), self.pause, self.stop, self.cancel):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.addWidget(b)
        self.setToolTip(f"{name}: drag here to move")
        self.adjustSize()

    def place(self, rect, screen):
        """Show the window near `rect`, the recorded region on `screen`, but never in it (F-18). False
        if there is no place: it stays hidden for good, and App tells the user."""
        others = [s.availableGeometry() for s in QtGui.QGuiApplication.screens() if s is not screen]
        pos = control_pos(rect, self.size(), screen.availableGeometry(), BORDER, others)
        if pos is None:
            return False
        self.move(pos)
        self.show()
        return True

    def show_count(self, n):
        self.label.setText(f"{n} image{'' if n == 1 else 's'}")

    def show_mark(self, mark):
        """The state of the switches, {key: bool} (F-86, F-89)."""
        for key, b in self.marks.items():
            b.setChecked(mark[key])
            b.setToolTip(f"{b.accessibleName()}: {'on' if mark[key] else 'off'}")

    def leaveEvent(self, _):
        """A tooltip can reach into the region, and Qt lets it stay for 300 ms: long enough for the next step."""
        for w in QtWidgets.QApplication.topLevelWidgets():
            if w.inherits("QTipLabel"):
                w.close()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), self.palette().window())
        p.setPen(RED)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            pos = e.globalPosition().toPoint() - self.drag
            if not QtCore.QRect(pos, self.size()).intersects(self.keep_out):  # refused: it would be in the images
                self.move(pos)

    def mouseReleaseEvent(self, _):
        self.drag = None


class StepsRecorder(QtCore.QObject):
    """Step recording of the logical rect `sel` on `screen` (F-10 to F-16): every left or right
    click inside it saves a marked image of the region; stop() saves a final unmarked one.
    Clicks come from a pynput listener thread through the queued signal `clicked`.
    `mark` is the dict of the settings itself, so a change there counts from the next image on (F-86)."""
    clicked = QtCore.Signal(float, float, float)  # native x, y, time.monotonic() of the press
    problem = QtCore.Signal(str)  # user-readable message

    def __init__(self, screen, sel, out, mark):
        super().__init__()
        from pynput import mouse  # needs a reachable X server on Linux, so not at module level
        self.screen, self.sel, self.mark, self.out = screen, sel, mark, out
        self.rect = sel.translated(screen.geometry().topLeft())  # global logical
        self.n = 0
        self.paused = False
        self.quiet_until = 0.0  # clicks pressed before this time.monotonic() make no image (cancel question)
        self.listener = mouse.Listener(on_click=self._pynput_click)
        self.folder = make_steps_dir(out)
        self.frame = Frame(self.rect)
        self.control = ControlWindow(self.rect)
        self.control.show_mark(mark)
        self.control.show_count(0)
        if not self.control.place(self.rect, screen):
            log.info("steps: no place for the control window outside the region, recording without it")
        self.control.pause.clicked.connect(self.toggle_pause)
        self.clicked.connect(self.on_click)  # emitted in another thread, so queued to this one
        self.listener.start()
        QtCore.QTimer.singleShot(1500, self.check_listener)
        log.info("steps started: region %d,%d %dx%d on screen %s, ring %s, number %s -> %s",
                 self.rect.x(), self.rect.y(), self.rect.width(), self.rect.height(), screen.name(),
                 mark["ring"], mark["number"], self.folder)

    def check_listener(self):
        """pynput reports a failed start only in its thread; macOS without permission listens to nothing."""
        if self.listener is None:
            return  # already stopped
        alive, listen = self.listener.is_alive(), mac_listen_allowed() if sys.platform == "darwin" else True
        log.info("steps: click listener alive %s, macOS Input Monitoring %s, Accessibility %s, clicks so far %d",
                 alive, listen, getattr(self.listener, "IS_TRUSTED", "-"), self.n)
        # pynput's IS_TRUSTED is Accessibility, which a listen-only tap does not need: it warned with working clicks
        if self.n == 0 and (not alive or not listen):
            self.problem.emit(
                "Steps cannot see your clicks, so no step images are made. Stop the recording."
                + ("\n\nmacOS: allow screenshot in System Settings > Privacy & Security > Accessibility"
                   " and > Input Monitoring, then quit and restart screenshot." if sys.platform == "darwin" else "")
                + "\n\nDetails in the log.")

    def _pynput_click(self, x, y, button, pressed):  # runs in the listener thread
        if pressed and button.name in ("left", "right"):
            self.clicked.emit(x, y, time.monotonic())

    def grab(self):
        return grab_region(self.screen, self.sel)

    def on_click(self, x, y, t):
        if self.listener is None:
            return  # queued before stop()
        hit = logical_rect(QtCore.QRect(round(x), round(y), 1, 1), native_scales())
        if hit is None or not self.rect.contains(hit.topLeft()):
            return
        # the listener reports a click before Qt does, so its position decides, not the event order;
        # only reachable if the window manager itself moved the window into the region (e.g. Alt+drag)
        if self.control.isVisible() and self.control.frameGeometry().contains(hit.topLeft()):
            log.info("steps: click on the control window ignored")
            return
        if QtWidgets.QApplication.activePopupWidget():
            log.info("steps: click on our own menu ignored")  # e.g. "Stop steps" in the tray menu
            return
        if self.paused or t < self.quiet_until:
            log.info("steps: click at %d,%d ignored: %s", hit.x(), hit.y(),
                     "paused" if self.paused else "pressed while the cancel question was open")
            return
        shot = self.grab()
        delay_ms = (time.monotonic() - t) * 1000  # how far the image is behind the click (F-13)
        self.n += 1
        draw_mark(shot, hit.topLeft() - self.rect.topLeft(), self.n, self.mark["ring"], self.mark["number"])
        path = self.save(shot)
        self.control.show_count(self.n)
        log.info("step %d: click at %d,%d, grabbed %.0f ms after the press, %dx%d dpr %s: %s",
                 self.n, hit.x(), hit.y(), delay_ms, shot.width(), shot.height(),
                 shot.devicePixelRatio(), path)

    def save(self, pixmap):
        try:
            return save_step(pixmap, self.folder, self.n)
        except OSError:
            log.exception("could not save step %d in %s", self.n, self.folder)
            self.problem.emit(f"Could not save step {self.n} in {self.folder}. Details in the log.")
            return None

    def stop(self):
        """End the recording; returns the final unmarked image (F-15) and its path."""
        self.listener.stop()
        self.listener = None
        shot = self.grab()
        self.frame.close()
        self.control.close()
        self.n += 1
        path = self.save(shot)
        log.info("steps stopped: %d images in %s", self.n, self.folder)
        return shot, path

    def toggle_pause(self):
        """F-18: while paused, clicks make no image; the numbering goes on after Resume."""
        self.paused = not self.paused
        self.control.pause.setText("Resume" if self.paused else "Pause")
        self.frame.show_paused(self.paused)
        log.info("steps %s after %d images", "paused" if self.paused else "resumed", self.n)

    def cancel(self):
        """F-18: end without a final image and delete the recording's own folder. Returns the
        deleted file names; raises OSError or ValueError if the folder cannot (or must not) go."""
        self.listener.stop()
        self.listener = None
        self.frame.close()
        self.control.close()
        return remove_steps_dir(self.folder, self.out)


# shortcut: always this arrow, not the real pointer (text beam, hand); ask each system for it if users miss that
POINTER = [(0, 0), (0, 16), (4, 12.5), (6.5, 18.5), (9, 17.5), (6.5, 11.5), (11.5, 11.5)]


def draw_pointer(p, pos, scale):
    """The mouse pointer with its tip at `pos`; grabbed images do not contain it."""
    p.save()
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.translate(pos)
    p.scale(scale, scale)
    p.setPen(QtGui.QPen(Qt.GlobalColor.white, 1))
    p.setBrush(Qt.GlobalColor.black)
    p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in POINTER]))
    p.restore()


class VideoRecorder(QtCore.QObject):
    """Video of the logical rect `sel` on `screen` (F-88). Every image carries the time it was taken at, so a
    slow computer makes fewer images, never a wrong running time; pauses are left out. `microphone` is
    settings["microphone"] (F-91)."""
    failed = QtCore.Signal()  # no further images possible; details in the log
    problem = QtCore.Signal(str)  # user-readable message
    sound_lost = QtCore.Signal(tuple, object)  # from the sound thread, so queued to this one: names, exception or None

    def __init__(self, screen, sel, out, microphone=None):
        super().__init__()
        from .video import VideoWriter  # loads FFmpeg, so only when it is needed
        self.new_writer, self.microphone = VideoWriter, microphone
        self.screen, self.sel = screen, sel
        self.rect = sel.translated(screen.geometry().topLeft())  # global logical
        self.writer = None  # from the first image on, which decides the size in pixels
        self.started = None  # time.monotonic() of the first image
        self.paused_at = time.monotonic()  # it waits for Start, so that the user can prepare the region
        self.paused_for = 0.0
        with new_file(out, "video", ".mp4") as f:
            self.path = Path(f.name)
        self.frame = Frame(self.rect)
        self.sound = None  # sound.Sound from the first switch on
        self.sounds = {key: False for key, _, _ in SOUNDS}  # F-89: off at each start, nobody is recorded by mistake
        self.control = ControlWindow(self.rect, "Video recording", "9:59:59", SOUNDS)
        self.control.show_mark(self.sounds)
        for key, button in self.control.marks.items():
            button.clicked.connect(lambda on, k=key: self.switch_sound(k, on))
        self.sound_lost.connect(self.on_sound_lost)
        self.control.label.setText(self.time_text())
        self.control.pause.setText("Start")
        self.frame.show_paused(True)
        if not self.control.place(self.rect, screen):
            log.info("video: no place for the control window outside the region, recording without it")
        self.control.pause.clicked.connect(self.toggle_pause)
        self.timer = QtCore.QTimer(self, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        log.info("video ready: region %d,%d %dx%d on screen %s -> %s", *self.rect.getRect(), screen.name(), self.path)

    def elapsed(self):
        """Seconds of the video so far, without the pauses."""
        if self.started is None:
            return 0.0
        return (self.paused_at or time.monotonic()) - self.started - self.paused_for

    def time_text(self):
        s = int(self.elapsed())
        return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"

    def tick(self):
        begin = time.monotonic()
        try:
            if self.writer is None or not self.writer.full():  # full: the encoder is behind, leave this one out
                self.add_image()
            if self.writer is not None and self.writer.error:
                raise self.writer.error
        except Exception:
            log.exception("video: recording failed after %.1f s", self.elapsed())
            self.failed.emit()
            return
        self.control.label.setText(self.time_text())
        spent = (time.monotonic() - begin) * 1000
        self.timer.start(max(5, round(VIDEO_INTERVAL_MS - spent)))  # at least 5 ms for clicks and the screen

    def add_image(self):
        if self.started is None:
            self.started = time.monotonic()
        ms = round(self.elapsed() * 1000)
        image = grab_region(self.screen, self.sel).toImage()
        if image.isNull():
            return
        scale = image.devicePixelRatio()
        image.setDevicePixelRatio(1)
        if self.writer is None:
            self.writer = self.new_writer(self.path, image.width() & ~1, image.height() & ~1)  # H.264: even sizes
            log.info("video: first image %dx%d dpr %s", image.width(), image.height(), scale)
        canvas = self.writer.image()  # keeps its size if the screen's scale changes meanwhile
        p = QtGui.QPainter(canvas)
        p.drawImage(0, 0, image)
        pos = QtGui.QCursor.pos()
        if self.rect.contains(pos):
            draw_pointer(p, QtCore.QPointF(pos - self.rect.topLeft()) * scale, scale)
        p.end()
        self.writer.add(canvas, ms)

    @property
    def paused(self):
        return self.paused_at is not None

    @property
    def waiting(self):
        """Not started yet: there is no image."""
        return self.paused and self.started is None

    def toggle_pause(self):
        """Start, Pause and Resume."""
        if self.paused:
            if self.started is not None:
                self.paused_for += time.monotonic() - self.paused_at
            self.paused_at = None
            self.timer.start(0)
        else:
            self.timer.stop()
            self.paused_at = time.monotonic()
        self.control.pause.setText("Resume" if self.paused else "Pause")
        self.frame.show_paused(self.paused)
        log.info("video %s at %.1f s", "paused" if self.paused else "resumed", self.elapsed())

    def switch_sound(self, name, on):
        """F-89: `microphone` or `system`, at any time, also before Start."""
        if self.sound is None:
            from .sound import Sound
            gc.disable()  # until _close(): not in the sound thread either, see VideoWriter
            self.sound = Sound(self.add_sound, self.sound_lost.emit, self.microphone and self.microphone["id"])
        self.sounds[name] = on
        self.sound.switch(name, on)
        self.control.show_mark(self.sounds)
        log.info("video: %s switched %s at %.1f s", name, "on" if on else "off", self.elapsed())

    def add_sound(self, pcm):  # runs in the sound thread
        writer = self.writer
        if writer is not None and not self.paused:
            writer.add_sound(pcm, self.elapsed())

    def on_sound_lost(self, names, error):
        self.sounds.update({n: False for n in names})
        self.control.show_mark(self.sounds)
        what = " and ".join(label + (f" ({self.microphone['name']})" if key == "microphone" and self.microphone else "")
                            for key, label, _ in SOUNDS if key in names)
        self.problem.emit(
            f"{what} could not be recorded" + (f": {error}" if error else "") + ". The video goes on without it."
            + (" macOS: allow screenshot in System Settings > Privacy & Security > "
               + ("Microphone." if "microphone" in names else "Screen & System Audio Recording.")
               if sys.platform == "darwin" else "") + " Details in the log.")

    def _close(self):
        self.timer.stop()
        self.frame.close()
        self.control.close()
        if self.sound is not None:
            self.sound.close()  # before the writer, which allows the garbage collection again
        if self.writer is not None:
            self.writer.close()
        gc.enable()

    def finish(self):
        """Complete the video. Returns its path, or None if there is no image to keep."""
        if not self.paused and not (self.writer and self.writer.error):
            try:
                self.add_image()  # the last one gives the video its full length
            except Exception:
                log.exception("video: no last image")
        seconds = self.elapsed()
        self._close()
        n, size = self.writer.frames if self.writer else 0, self.path.stat().st_size
        log.info("video stopped: %d images in %.1f s (%.1f per second), %d bytes, %s", n, seconds,
                 n / seconds if seconds else 0, size, self.path)
        if size:
            return self.path
        self.path.unlink()
        return None

    def cancel(self):
        """End and delete the video; raises OSError if that is impossible."""
        self._close()
        self.path.unlink()
        log.info("video cancelled: deleted %s", self.path)


def key_listener(keyboard, on_press):
    """pynput's listener for Esc, not started. On macOS one without the keyboard layout: pynput asks for it
    in the listener thread, but recent macOS allows that only in the main thread and ends the whole program
    without a message (client, 2026-12-29). Overrides private methods of pynput 1.8 (pinned in uv.lock);
    test_mac_esc_listener_never_asks_for_the_layout checks it on the build Mac."""
    if sys.platform != "darwin":
        return keyboard.Listener(on_press=on_press)
    from Quartz import CGEventGetIntegerValueField, kCGEventKeyDown, kCGKeyboardEventKeycode

    class EscListener(keyboard.Listener):
        def _run(self):
            super(keyboard.Listener, self)._run()  # past keyboard.Listener._run, which asks for the layout

        def _handle_message(self, _proxy, event_type, event, _refcon, injected):
            if event_type == kCGEventKeyDown and CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode) == 0x35:
                self.on_press(keyboard.Key.esc, injected)
    return EscListener(on_press=on_press)


class ScrollRecorder(QtCore.QObject):
    """Scrolling capture of the logical rect `sel` on `screen` (F-73): puts the pointer in the
    middle, scrolls down with synthesized wheel steps and joins the images (core.Stitcher) until
    nothing changes, the height limit, Esc, a mouse button or images that do not overlap. Mouse
    movement does not stop it (a touchpad or a settling hand moved the pointer 30-330 pixels
    right after the drag, 2026-12-21); the pointer is put back into the middle before each step.
    Emits `done` with the joined QImage (None if not even the first image was taken) and a
    message for the user ("" if there is nothing to tell)."""
    done = QtCore.Signal(object, str)
    esc = QtCore.Signal()  # from the pynput keyboard thread, so queued to this one
    clicked = QtCore.Signal()  # from the pynput mouse thread, likewise

    def __init__(self, screen, sel):
        super().__init__()
        from pynput import keyboard, mouse  # needs a reachable X server on Linux, so not at module level
        self.screen, self.sel = screen, sel
        self.rect = sel.translated(screen.geometry().topLeft())  # global logical
        self.centre = self.rect.center()
        self.home = QtGui.QCursor.pos()
        self.wheel = mouse.Controller()
        self.stitcher = None
        self.probe = 0  # index into SCROLL_PROBES until a step moved the content
        self.units = SCROLL_PROBES[0]
        self.stop_reason = None
        self.finished = False
        self.frame = Frame(self.rect)
        self.hint = QtWidgets.QLabel("Scrolling… Esc or click stops", None, OVERLAY_FLAGS | Qt.WindowType.WindowTransparentForInput)
        self.hint.setStyleSheet("background: white; color: #e61e1e; border: 1px solid #e61e1e; padding: 2px 6px;")
        self.hint.adjustSize()
        others = [s.availableGeometry() for s in QtGui.QGuiApplication.screens() if s is not screen]
        pos = control_pos(self.rect, self.hint.size(), screen.availableGeometry(), BORDER, others)
        if pos is not None:  # never over the region, it would be in the images
            self.hint.move(pos)
            self.hint.show()
        self.esc.connect(lambda: self.stop("Esc"))
        self.clicked.connect(lambda: self.stop("mouse click"))
        self.listener = key_listener(keyboard, self._pynput_key)
        self.listener.start()
        # the click also reaches the application; the capture stops before its next image
        self.clicks = mouse.Listener(on_click=lambda x, y, button, pressed: pressed and self.clicked.emit())
        self.clicks.start()
        QtGui.QCursor.setPos(self.centre)
        log.info("scroll started: region %d,%d %dx%d on screen %s, pointer from %d,%d to %d,%d",
                 self.rect.x(), self.rect.y(), self.rect.width(), self.rect.height(), screen.name(),
                 self.home.x(), self.home.y(), self.centre.x(), self.centre.y())
        QtCore.QTimer.singleShot(HIDE_DELAY_MS, self.first)  # the selection overlay must be gone from the screen

    def _pynput_key(self, key):  # runs in the listener thread
        if getattr(key, "name", None) == "esc":
            self.esc.emit()

    def grab(self):
        return grab_region(self.screen, self.sel)  # without the pointer

    def stop(self, reason):
        """Stop at the next step; what was joined so far is kept."""
        if self.stop_reason is None:
            self.stop_reason = reason
            log.info("scroll: stop requested (%s)", reason)

    def first(self):
        # compare later moves with where Qt reports the pointer now: on X11 with several screens it
        # reported another spot than the one set, and every capture stopped as "mouse moved"
        self.anchor = QtGui.QCursor.pos()
        log.info("scroll: pointer reported at %d,%d (set to %d,%d)",
                 self.anchor.x(), self.anchor.y(), self.centre.x(), self.centre.y())
        if sys.platform == "darwin" and not mac_listen_allowed():
            log.info("scroll: no macOS Input Monitoring, a click cannot stop the capture (Esc neither)")
        try:
            self.stitcher = Stitcher(self.grab())
        except Exception:
            log.exception("scroll: could not grab the first image")
            self.finish("The scrolling capture failed. Details in the log.")
            return
        self.step()

    def step(self):
        if self.stop_reason is not None:
            self.finish("")
            return
        pointer = QtGui.QCursor.pos()
        if pointer != self.anchor:  # the wheel must keep reaching the region
            QtGui.QCursor.setPos(self.centre)
            self.anchor = QtGui.QCursor.pos()
            log.info("scroll: pointer moved to %d,%d, put back to %d,%d", pointer.x(), pointer.y(),
                     self.anchor.x(), self.anchor.y())
        try:
            self.wheel.scroll(0, -self.units)  # down
        except Exception:
            log.exception("scroll: could not send the wheel step")
            self.finish("Scrolling failed, only the visible part was captured. Details in the log.")
            return
        QtCore.QTimer.singleShot(SCROLL_WAIT_MS, self.after_step)

    def after_step(self):
        if self.finished:
            return
        if self.stop_reason is not None:
            self.finish("")
            return
        moved = self.stitcher.add(self.grab())
        if moved is None:
            for i, image in enumerate(self.stitcher.failed or (), 1):  # for the diagnosis; overwritten each time
                path = config_dir() / f"scroll-no-overlap-{i}.png"
                log.info("scroll: image %d of the failed join kept as %s: %s", i, path, image.save(str(path)))
            self.finish("The scrolling capture stopped: two images did not overlap (a video or an animation in the"
                        " region?). The image keeps what fitted. Details in the log.")
        elif moved == 0 and self.probe is not None and self.probe + 1 < len(SCROLL_PROBES):
            self.probe += 1
            self.units = SCROLL_PROBES[self.probe]
            log.info("scroll: nothing moved, trying %d wheel units", self.units)
            self.step()
        elif moved == 0:
            self.finish("")  # the end of the content
        else:
            if self.probe is not None:  # first movement: choose the step so images overlap by a third
                self.units = max(1, int(self.units * self.stitcher.prev.height() * 2 / 3 / moved))
                log.info("scroll: %d wheel units moved %d rows, now %d units per step", SCROLL_PROBES[self.probe],
                         moved, self.units)
                self.probe = None
            if self.stitcher.height() >= core.MAX_SCROLL_HEIGHT:
                self.finish(f"The scrolling capture stopped at the limit of {core.MAX_SCROLL_HEIGHT} pixels.")
            else:
                self.step()

    def finish(self, message):
        self.finished = True
        self.listener.stop()
        self.clicks.stop()
        self.frame.close()
        self.hint.close()
        QtGui.QCursor.setPos(self.home)
        image = self.stitcher.image() if self.stitcher else None
        log.info("scroll finished (%s): %s, message %r", self.stop_reason or "end", image and image.size(), message)
        self.done.emit(image, message)


class App(QtCore.QObject):
    def __init__(self, settings, settings_path):
        super().__init__()
        self.out = Path(settings["capture_dir"]).expanduser()
        self.settings = settings
        self.settings_path = settings_path
        self.selector = None  # open RegionSelector or ScreenPicker
        self.countdown = None  # running Countdown (F-75)
        self.steps = None     # running StepsRecorder
        self.scroll = None    # running ScrollRecorder (F-73)
        self.video = None     # running VideoRecorder (F-88)
        self.box = None
        self.editor = Editor(settings, settings_path, self.out)
        self.editor.problem.connect(self.warn)
        self.restore_editor = False  # the editor was hidden for a capture (F-06)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.editor.leave)  # Quit saves like closing
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.editor.stop_ocr)  # F-70: no process or temp file left
        QtWidgets.QApplication.instance().aboutToQuit.connect(lambda: self.video and self.video.finish())  # F-88

        self.dialog = None    # open SettingsDialog
        menu = QtWidgets.QMenu()
        self.actions = {mode: menu.addAction(
            "", lambda m=mode: QtCore.QTimer.singleShot(MENU_DELAY_MS, lambda: self.capture(m))) for mode in LABELS}
        self.steps_action = self.actions["steps"]
        menu.addSeparator()
        menu.addAction("Settings...", self.open_settings)
        menu.addAction(f"Version {VERSION}").setEnabled(False)
        menu.addAction("Quit", QtWidgets.QApplication.quit)
        self.menu = menu
        self.update_menu()
        icon = app_icon()
        QtWidgets.QApplication.setWindowIcon(icon)  # editor and dialogs
        self.tray = QtWidgets.QSystemTrayIcon(icon)
        if sys.platform != "darwin":  # there macOS would open it on every click, see tray_activated
            self.tray.setContextMenu(menu)
        self.tray.setToolTip(f"screenshot {VERSION}")
        # F-45: same delay as a menu entry; a second click of a double click restarts it, so one capture
        self.tray_click = QtCore.QTimer(self, singleShot=True, interval=MENU_DELAY_MS)
        self.tray_click.timeout.connect(lambda: self.capture("region"))
        self.tray.activated.connect(self.tray_activated)
        if not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            log.warning("no system tray available; only the hotkeys work, quit with Ctrl+C or kill")
        self.tray.show()
        log.info("capture folder %s", self.out)

        self.hotkeys = None
        self.warned = []  # hotkey errors the user has seen, not repeated each time the settings close
        self.resume()

        self.monitors_seen = None     # F-85: the X server's monitors at the last check, if Qt's screens differed
        self.monitors_differ = False  # they differed twice in a row
        self.monitors_told = None     # monitors the user was told to restart for
        self.monitors_failed = False  # the last question to the X server failed
        self.restarted_for = json.loads(os.environ.pop(RESTARTED_FOR, "null"))
        self.monitor_timer = QtCore.QTimer(self, interval=MONITOR_CHECK_MS)
        self.monitor_timer.timeout.connect(self.check_monitors)
        if QtGui.QGuiApplication.platformName() == "xcb":
            self.monitor_timer.start()

    def check_monitors(self):
        """F-85: Qt can miss a monitor plugged in while screenshot runs (X11, client's log of
        2026-12-25); only a new process sees it. Restart if Qt's screens differ from the X server's
        monitors at two checks in a row, once per arrangement, and never while something is open."""
        try:
            monitors = windowlist.x11_monitors()
        except Exception:
            if not self.monitors_failed:  # once, not every 5 seconds
                log.exception("could not ask the X server for its monitors")
            self.monitors_failed, self.monitors_seen, self.monitors_differ = True, None, False
            return
        self.monitors_failed = False
        if monitors != self.restarted_for:
            self.restarted_for = None
        if not monitors or screens_match(monitors, native_scales()):  # none: all are off for a moment
            self.monitors_seen, self.monitors_differ = None, False
            return
        if monitors != self.monitors_seen:  # maybe they are just being set up
            self.monitors_seen, self.monitors_differ = monitors, False
            return
        if not self.monitors_differ:
            self.monitors_differ = True
            log.warning("monitors: the X server has %s, but Qt knows %s", monitors,
                        [(s.name(), *s.geometry().getRect(), s.devicePixelRatio())
                         for s in QtGui.QGuiApplication.screens()])
        if monitors == self.restarted_for:
            if monitors != self.monitors_told:
                self.monitors_told = monitors
                log.error("monitors: no (further) restart for this arrangement")
                self.tray.showMessage("screenshot", "screenshot does not see all monitors. Please quit it and start it"
                                      " again. Details in the log.", QtWidgets.QSystemTrayIcon.MessageIcon.Warning)
        elif not self.busy():
            self.restart(monitors)

    def busy(self):
        """Something a restart would take away from the user."""
        return bool(self.selector or self.countdown or self.steps or self.scroll or self.video or self.restore_editor
                    or self.editor.isVisible() or self.editor.ocr or self.menu.isVisible()
                    or (self.dialog and self.dialog.isVisible()) or (self.box and self.box.isVisible()))

    def restart(self, monitors):
        """Start screenshot anew and quit. If that is impossible, this process goes on and the next
        check tells the user."""
        exe = autostart.program()
        args, folder = ([exe], None) if exe else ([sys.executable, "-m", "screenshot"], Path(__file__).parent.parent)
        env = dict(outside_env(), **{RESTARTED_FOR: json.dumps(monitors)})
        if exe:  # PyInstaller: the new process must not take this one's unpacked files and libraries for its own
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        log.info("restarting for the monitors %s: %s", monitors, args)
        self.release()  # the new process reserves the same hotkeys
        try:
            # shortcut: --appimage-extract-and-run deletes its unpacked files when this process ends, under
            # the new one's feet; restart there too if someone really uses it all the time
            if "appimage_extracted_" in sys.executable:
                raise OSError("an AppImage run with --appimage-extract-and-run cannot restart itself")
            subprocess.Popen(args, cwd=folder, env=env, start_new_session=True)
        except OSError:
            log.exception("could not restart")
            self.restarted_for = monitors
            self.resume()
            return
        QtWidgets.QApplication.quit()

    def tell_monitors(self):
        """F-85: after a capture that brings the editor (back), why a monitor is still missing."""
        if self.monitors_differ and self.restarted_for is None:
            log.info("told the user to close the editor for the changed monitors")
            self.tray.showMessage("screenshot", "The monitors have changed. Close the editor so that screenshot can"
                                  " use all of them.")

    def resume(self):
        """Reserve the hotkeys of the settings unless they are in use: at the start, and when the
        settings dialog, which pauses them (F-82), closes."""
        if self.hotkeys is not None:
            return
        errors = self.reserve(self.settings["hotkeys"], self.settings["hotkey_codes"])
        known, self.warned = self.warned, errors
        if errors == known:
            return
        if self.hotkeys is None:
            self.warn(errors[0])
        elif errors:
            self.warn("These shortcuts could not be registered:\n\n" + "\n".join(errors)
                      + "\n\nChange them in the tray menu > Settings."
                      " The tray menu still offers every capture mode.")

    def tray_activated(self, reason):
        """F-45: a left click on the tray icon starts a region capture. Double and middle click do
        nothing. On macOS the menu is opened here, by a right click or Ctrl+click."""
        reasons = QtWidgets.QSystemTrayIcon.ActivationReason
        if sys.platform == "darwin" and (reason == reasons.Context or reason == reasons.Trigger and
                                         QtGui.QGuiApplication.queryKeyboardModifiers()
                                         & Qt.KeyboardModifier.MetaModifier):  # Qt's name for Ctrl on a Mac
            log.info("tray icon: menu opened")
            self.tray_click.stop()
            # at the pointer: the icon is in the menu bar of every screen, Qt knows the place of one
            QtCore.QTimer.singleShot(0, lambda: self.menu.popup(QtGui.QCursor.pos()))
        elif reason == reasons.Trigger:
            log.info("tray icon clicked")
            self.tray_click.start()

    def reserve(self, keys, codes):
        """Reserve `keys` with the system (F-42) and connect them; returns user-readable errors."""
        try:
            hk = hotkeys.Hotkeys(keys, codes)
        except Exception:
            log.exception("global hotkeys unavailable")
            return ["Global shortcuts are not available, use the tray menu.\n"
                    f"Details: {self.settings_path.parent / 'screenshot.log'}"]
        hk.triggered.connect(self.capture)
        self.hotkeys = hk
        for msg in hk.errors:
            log.warning("hotkey not registered: %s", msg)
        return list(hk.errors)

    def release(self):
        if self.hotkeys is not None:
            try:
                self.hotkeys.close()
            except Exception:
                log.exception("could not release the global hotkeys")
            self.hotkeys = None

    def set_hotkeys(self, keys, codes):
        """F-41: release the reserved shortcuts and reserve `keys` instead. If a changed one fails,
        the previous ones are reserved again, so no mode silently loses its working shortcut.
        An unchanged one that another program holds does not stop the others.
        Returns user-readable errors; empty if `keys` apply now."""
        old = self.settings["hotkeys"]
        self.release()
        errors = self.reserve(keys, codes)
        again = []
        if errors:
            self.release()
            again = self.reserve(old, self.settings["hotkey_codes"])
        if set(errors) <= set(again):  # none, or the previous shortcuts have the same ones
            self.settings["hotkeys"], self.settings["hotkey_codes"] = dict(keys), dict(codes)
            if errors:
                self.release()
                self.resume()  # reserves the new ones and warns, unless the user knows these errors
            else:
                self.warned = []
            log.info("hotkeys in use: %s, recorded key codes %s", keys, codes)
            errors = []
        else:
            self.warned = again  # shown below
            log.warning("hotkeys %s refused, back to %s", keys, old)
            errors.append("The previous shortcuts are kept: "
                          + ", ".join(f"{LABELS[m]} {old[m]}" for m in LABELS) + "."
                          + ("\n\nThese could not be reserved again either:\n" + "\n".join(again) if again else ""))
        self.update_menu()
        return errors

    def update_menu(self):
        """Tray menu labels with the current shortcuts (F-41)."""
        keys = self.settings["hotkeys"]
        for mode, label in LABELS.items():
            self.actions[mode].setText(f"{label}\t{keys[mode]}")
        if self.steps is not None:
            self.steps_action.setText(f"Stop steps\t{keys['steps']}")
        if self.video is not None:
            self.actions["video"].setText(f"{'Start' if self.video.waiting else 'Stop'} video\t{keys['video']}")

    def open_settings(self):
        if self.dialog is None or not self.dialog.isVisible():
            self.dialog = SettingsDialog(self)
            self.dialog.finished.connect(self.resume)
            self.release()  # F-82: a reserved hotkey would never reach its field
            log.info("settings dialog opened, hotkeys paused")
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def apply_settings(self, capture_dir, keys, delay, steps, autostart_on, codes={}, microphone=None):
        """Settings dialog (F-51): check the values, apply them at once (F-41) and store them,
        keeping every other key of the settings file. `codes`: key codes of recorded hotkeys
        (F-82). Returns user-readable errors; empty if everything went through. Invalid values
        change nothing."""
        errors = check_settings(capture_dir, keys, codes)
        if errors:
            return errors
        out = Path(capture_dir).expanduser()
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            log.exception("could not create the capture folder %s", out)
            return [f"The capture folder {out} cannot be created: {e}"]
        if (keys != self.settings["hotkeys"] or codes != self.settings["hotkey_codes"]
                or self.hotkeys is None or self.hotkeys.errors):
            errors = self.set_hotkeys(keys, codes)
        if out != self.editor.out:
            self.editor.strip_page = 0  # F-69: a new folder starts at page one
        self.out = self.editor.out = out
        self.settings["capture_dir"] = capture_dir
        self.settings["delay"] = delay
        self.settings["microphone"] = microphone  # F-91: from the next video on
        self.settings["steps"].update(steps)  # in place: a running recording uses this dict (F-86)
        if self.steps is not None:
            self.steps.control.show_mark(self.settings["steps"])
        if self.editor.isVisible():
            self.editor.refresh_strip()  # F-26 lists the new folder
        errors += self.set_autostart(autostart_on)
        changes = {k: self.settings[k] for k in ("capture_dir", "hotkeys", "hotkey_codes", "delay", "microphone", "steps")}
        try:
            update_settings(self.settings_path, changes)
            log.info("settings saved: %s", changes)
        except (OSError, ValueError) as e:
            log.exception("could not save the settings in %s", self.settings_path)
            errors.append(f"The settings apply until screenshot quits, but could not be saved: {e}")
        return errors

    def set_autostart(self, on):
        """F-44: make the autostart entry point at this program, or remove it. Returns errors."""
        exe = autostart.program()
        if exe is None:
            return []  # from source: not offered, the dialog says so
        try:
            current = autostart.read()
            if on and current != autostart.target(exe):
                if why := autostart.problem(exe):
                    log.error("autostart not set up for %s: %s", exe, why)
                    return [f"Autostart was not set up: {why}"]
                autostart.write(exe)
                log.info("autostart entry written for %s (it started %s before)", exe, current)
            elif not on and current is not None:
                autostart.remove()
                log.info("autostart entry removed (it started %s)", current)
        except (OSError, ValueError) as e:
            log.exception("could not change the autostart entry")
            return [f"Autostart could not be changed: {e}"]
        return []

    def warn(self, text):
        self.box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, "screenshot", text)
        self.box.show()  # non-modal: the app keeps running

    def show_editor(self):
        """F-60: tray entry and shortcut "Open editor"; not while a capture or recording runs."""
        log.info("open editor requested")
        if self.steps is not None or self.scroll is not None:
            log.info("open editor ignored: a step recording or scrolling capture is running")
        elif self.video is not None:
            log.info("open editor ignored: a video recording is running")
        elif self.countdown is not None:
            log.info("open editor ignored: a countdown is running")
        elif self.selector is not None or self.restore_editor:  # restore_editor: hidden for a capture starting now
            log.info("open editor ignored: a selection is open")
        else:
            self.open_editor(self.editor.open_latest)

    def capture(self, mode):
        if mode == "editor":
            self.show_editor()
            return
        log.info("capture requested: %s", mode)
        if self.selector is not None:
            log.info("%s ignored: a selection is open", mode)
            return
        if self.countdown is not None:  # F-75: its own shortcut cancels; Esc would close the open menu
            if mode == "delay":
                log.info("delay cancelled")
                self.countdown.cancel()
                self.countdown = None
                self.editor_back()
            else:
                log.info("%s ignored: a countdown is running", mode)
            return
        if self.scroll is not None:  # F-73: its own shortcut stops it, like Steps
            if mode == "scroll":
                self.scroll.stop("shortcut")
            else:
                log.info("%s ignored: a scrolling capture is running", mode)
            return
        for own, name, recorder, stop in (("steps", "step", self.steps, self.stop_steps),
                                          ("video", "video", self.video, self.stop_video)):
            if recorder is None:
                continue
            if mode == own == "video" and recorder.waiting:
                recorder.control.pause.click()  # Start, also if there is no room for the window
            elif mode == own:
                stop()
            else:  # an overlay over the region would itself be recorded
                log.info("%s ignored: a %s recording is running", mode, name)
                self.tray.showMessage("screenshot", f"A {name} recording is running. Stop it first with "
                                      f"{self.settings['hotkeys'][own]}, the tray menu"
                                      + (" or its Stop button." if recorder.control.isVisible() else "."))
            return
        if self.editor.isVisible():  # F-06: never in the image; hidden through a whole Steps or video recording
            self.editor.hide()
            self.restore_editor = True
            QtCore.QTimer.singleShot(HIDE_DELAY_MS, lambda: self.capture(mode))
            return
        screens = QtGui.QGuiApplication.screens()
        if mode == "fullscreen":  # F-03: the user clicks the screen to capture
            if len(screens) == 1:  # nothing to choose
                self.deliver(grab(screens[0]), mode)
                return
            self.selector = ScreenPicker(screens)
        elif mode == "last":  # F-77
            screen, rect, problem = self.last_region()
            if problem:
                log.info("last: %s", problem)
                self.capture("region")
                self.tray.showMessage("screenshot", problem)  # after the grab, so it is not in the image
            else:
                self.deliver(crop(grab(screen), rect), "region")
            return
        elif mode == "window":  # F-02
            try:
                native = windowlist.list_windows()  # before any overlay exists
            except Exception:
                log.exception("could not list the windows")
                self.tray.showMessage("screenshot", "Window capture failed. Details in the log.",
                                      QtWidgets.QSystemTrayIcon.MessageIcon.Warning)
                self.editor_back()
                return
            scales = native_scales()
            windows = [r for r in (logical_rect(n, scales) for n in native) if r is not None]
            log.info("window: %d windows listed, %d of them on a screen", len(native), len(windows))
            self.selector = ScreenPicker(screens, windows)
        else:  # region, delay, text, steps, video, scroll
            self.selector = RegionSelector(pointer_screen())
        selector = self.selector
        selector.done.connect(lambda pixmap: self.selection_done(pixmap, mode, selector))

    def countdown_done(self):
        """F-75: capture the region selected before the countdown as it looks now, open menus included."""
        self.countdown = None
        screen, rect, problem = self.last_region()  # selection_done stored it
        if problem:  # the screen was unplugged or changed meanwhile
            log.info("delay: %s", problem)
            self.tray.showMessage("screenshot", problem)
            self.editor_back()
        else:
            self.deliver(crop(grab(screen), rect), "region")

    def selection_done(self, pixmap, mode, selector):
        self.selector = None
        if pixmap is None:
            log.info("%s cancelled", mode)
            self.editor_back()
        elif mode == "steps":
            self.start_steps(selector.screen_, selector.sel)
        elif mode == "video":
            self.start_video(selector.screen_, selector.sel)
        elif mode == "scroll":
            self.start_scroll(selector.screen_, selector.sel, pixmap)
        elif mode == "text":  # F-74: no file, no editor; it comes back if it was open
            self.editor_back()
            self.editor.read_text(enlarged(pixmap.toImage()), lambda message: self.tray.showMessage("screenshot", message))
        elif mode == "delay":  # F-75: only the area counts, the image is taken after the countdown
            self.remember_region(selector.screen_, selector.sel)
            self.countdown = Countdown(self.settings["delay"],
                                       selector.sel.translated(selector.screen_.geometry().topLeft()))
            self.countdown.done.connect(self.countdown_done)
        else:
            if mode == "region":
                self.remember_region(selector.screen_, selector.sel)
            self.deliver(pixmap, mode)

    def remember_region(self, screen, sel):
        """F-77: kept in the settings file for Repeat last region."""
        self.settings["last_region"] = {"screen": screen.name(), "rect": list(sel.getRect())}
        try:
            update_settings(self.settings_path, {"last_region": self.settings["last_region"]})
        except (OSError, ValueError):  # the capture goes on; until Quit the region is known anyway
            log.exception("could not store the last region in %s", self.settings_path)

    def last_region(self):
        """F-77: (screen, rect on it, None), or (None, None, user-readable reason)."""
        last = self.settings["last_region"]
        if last is None:
            return None, None, "There is no last region yet. Select one now."
        rect = QtCore.QRect(*last["rect"])
        for screen in QtGui.QGuiApplication.screens():
            if screen.name() == last["screen"] and QtCore.QRect(QtCore.QPoint(), screen.geometry().size()).contains(rect):
                return screen, rect, None
        return None, None, "The last region no longer fits its screen. Select a new one."

    def start_scroll(self, screen, sel, visible):
        """F-73; `visible` is the selected part of the frozen screen, saved if scrolling is impossible."""
        if sel.height() < SCROLL_MIN_HEIGHT:
            log.info("scroll refused: region only %d pixels high", sel.height())
            self.tray.showMessage("screenshot", f"The region is lower than {SCROLL_MIN_HEIGHT} pixels. Select the"
                                  " scrolling content for a scrolling capture.")
            self.editor_back()
            return
        if sys.platform == "darwin" and not mac_accessibility_allowed():
            self.warn("screenshot cannot scroll without the Accessibility permission, so only the visible part was"
                      " captured.\n\nAllow it in System Settings > Privacy & Security > Accessibility, then quit and"
                      " restart screenshot.")
            self.deliver(visible, "scroll")
            return
        try:
            self.scroll = ScrollRecorder(screen, sel)
        except Exception:
            log.exception("could not start the scrolling capture")
            self.warn(f"The scrolling capture could not start.\n\nDetails: {self.settings_path.parent / 'screenshot.log'}")
            self.editor_back()
            return
        self.scroll.done.connect(self.scroll_done)

    def scroll_done(self, image, message):
        self.scroll = None
        if message:
            self.tray.showMessage("screenshot", message, QtWidgets.QSystemTrayIcon.MessageIcon.Warning)
        if image is None:
            self.editor_back()
        else:
            self.deliver(QtGui.QPixmap.fromImage(image), "scroll")

    def start_steps(self, screen, sel):
        try:
            self.steps = StepsRecorder(screen, sel, self.out, self.settings["steps"])
        except Exception:
            log.exception("could not start the step recording in %s", self.out)
            self.warn(f"The step recording could not start.\n\nDetails: {self.settings_path.parent / 'screenshot.log'}")
            self.editor_back()
            return
        self.steps.problem.connect(self.warn)
        self.steps.control.stop.clicked.connect(self.stop_steps)
        self.steps.control.cancel.clicked.connect(self.cancel_steps)
        for key, button in self.steps.control.marks.items():
            button.clicked.connect(lambda on, k=key: self.set_mark(k, on))
        self.update_menu()
        if self.steps.control.isHidden():  # F-18: no place outside the region on any screen
            log.info("steps: told the user to stop with %s or the tray menu", self.settings["hotkeys"]["steps"])
            self.tray.showMessage("screenshot", "The region leaves no room for the Steps control window. Stop the"
                                  f" recording with {self.settings['hotkeys']['steps']} or the tray menu.")

    def set_mark(self, key, on):
        """F-86: `ring` or `number` switched in the control window: from the next image on, and stored."""
        self.settings["steps"][key] = on
        self.steps.control.show_mark(self.settings["steps"])
        log.info("steps: %s switched %s after %d images", key, "on" if on else "off", self.steps.n)
        try:
            update_settings(self.settings_path, {"steps": {key: on}})
        except (OSError, ValueError):
            log.exception("could not save the click mark in %s", self.settings_path)
            self.tray.showMessage("screenshot", "The click mark applies until screenshot quits, but could not be"
                                  " saved. Details in the log.", QtWidgets.QSystemTrayIcon.MessageIcon.Warning)

    def editor_back(self):
        """A capture that was cancelled or failed brings back the editor it hid (F-06)."""
        if self.restore_editor:
            self.restore_editor = False
            self.editor.present()
            self.tell_monitors()

    def stop_steps(self):
        steps, self.steps = self.steps, None
        self.update_menu()
        shot, _path = steps.stop()
        self.tray.showMessage("screenshot", f"{steps.n} step images in {steps.folder}")
        self.restore_editor = False
        self.open_editor(self.editor.open_steps, steps.folder, shot)  # F-17: nothing into the clipboard

    def cancel_steps(self):
        """F-18 Cancel: discard the recording, its folder included; no final image, no editor.
        With images the user is asked once first."""
        steps = self.steps
        if steps.n:
            steps.quiet_until = float("inf")  # a click on the question is no step
            yes = self.ask_cancel(f"Discard this step recording? Its {steps.n} image{'' if steps.n == 1 else 's'} and"
                                  " folder are deleted.")
            steps.quiet_until = time.monotonic()  # also for its click still on the way from the listener
            if not yes or self.steps is not steps:  # kept, or stopped by the shortcut meanwhile
                log.info("steps cancel %s", "declined" if not yes else "dropped: the recording already stopped")
                return
        self.steps = None
        self.update_menu()
        try:
            names = steps.cancel()
            log.info("steps cancelled: deleted %s with %d images (%s)", steps.folder, len(names), ", ".join(names))
        except (OSError, ValueError) as e:
            log.exception("steps cancelled, but could not delete %s", steps.folder)
            # the folder itself, readable: str(OSError) shows it as an escaped repr on Windows
            self.warn(f"The step recording was cancelled, but its folder could not be deleted:\n{steps.folder}"
                      f"\n\n{getattr(e, 'strerror', None) or e}")
        self.editor_back()

    def start_video(self, screen, sel):
        """F-88: record the logical rect `sel` on `screen`."""
        if self.dialog is not None:
            self.dialog.microphone.stop()  # F-91: its end would allow the garbage collection during the video
        try:
            self.video = VideoRecorder(screen, sel, self.out, self.settings["microphone"])
        except Exception:
            log.exception("could not start the video recording in %s", self.out)
            self.warn(f"The video recording could not start.\n\nDetails: {self.settings_path.parent / 'screenshot.log'}")
            self.editor_back()
            return
        self.video.failed.connect(self.stop_video)
        self.video.problem.connect(lambda message: self.tray.showMessage(
            "screenshot", message, QtWidgets.QSystemTrayIcon.MessageIcon.Warning))
        self.video.control.pause.clicked.connect(self.update_menu)  # Start video becomes Stop video
        self.video.control.stop.clicked.connect(self.stop_video)
        self.video.control.cancel.clicked.connect(self.cancel_video)
        self.update_menu()
        if self.video.control.isHidden():  # as for Steps
            self.tray.showMessage("screenshot", "The region leaves no room for the video control window. Start"
                                  " and stop the recording with"
                                  f" {self.settings['hotkeys']['video']} or the tray menu.")

    def stop_video(self):
        """F-88: shortcut, tray entry, Stop button, or a recording that failed; what there is is kept."""
        if self.video is None:  # e.g. Stop clicked while the recording just failed
            return
        if self.video.waiting:  # nothing to keep
            self.cancel_video()
            return
        video, self.video = self.video, None
        self.update_menu()
        try:
            path, why = video.finish(), video.writer and video.writer.error
        except OSError as e:
            log.exception("could not complete the video %s", video.path)
            path, why = None, e
        if path is None:
            self.editor_back()
            self.warn("No video was saved" + (f": {why}" if why else ", because the screen could not be recorded.")
                      + f"\n\nDetails: {self.settings_path.parent / 'screenshot.log'}")
            return
        self.restore_editor = False
        self.open_editor(self.editor.open_capture, path, None)  # F-90
        if why:
            self.warn(f"The video {path.name} ends early: {why}\n\n"
                      f"Details: {self.settings_path.parent / 'screenshot.log'}")
        else:
            self.tray.showMessage("screenshot", f"Video saved: {path}")

    def cancel_video(self):
        """F-88 Cancel: ask if there is something to lose, then discard. The recording pauses, so that the question is not in the video."""
        video = self.video
        running = not video.paused
        if running:
            video.toggle_pause()
        yes = video.waiting or self.ask_cancel("Discard this video recording? The video is deleted.")
        if self.video is not video:
            log.info("video cancel dropped: the recording already stopped")
            return
        if not yes:
            log.info("video cancel declined")
            if running and video.paused:
                video.toggle_pause()
            return
        self.video = None
        self.update_menu()
        try:
            video.cancel()
        except OSError as e:
            log.exception("video cancelled, but could not delete %s", video.path)
            self.warn(f"The video recording was cancelled, but its file could not be deleted:\n{video.path}"
                      f"\n\n{e.strerror or e}")
        self.editor_back()

    def ask_cancel(self, question):
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, "screenshot", question,
                                    QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No)
        box.setDefaultButton(QtWidgets.QMessageBox.StandardButton.No)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)  # above the control window
        return box.exec() == QtWidgets.QMessageBox.StandardButton.Yes

    def open_editor(self, method, *args):
        try:
            method(*args)
        except Exception:
            log.exception("could not open the editor")
            self.tray.showMessage("screenshot", "The editor could not open. Details in the log.",
                                  QtWidgets.QSystemTrayIcon.MessageIcon.Warning)

    def deliver(self, pixmap, mode):
        """Save (F-30), clipboard, editor (F-05). Each step runs even if an earlier one fails,
        so the capture is not lost."""
        self.restore_editor = False
        path = None
        try:
            path = save_png(pixmap, self.out, mode)
            log.info("%s %dx%d dpr %s saved: %s", mode, pixmap.width(), pixmap.height(),
                     pixmap.devicePixelRatio(), path)
        except OSError:
            log.exception("could not save %s capture in %s", mode, self.out)
            self.tray.showMessage("screenshot", f"Could not save the capture in {self.out}. "
                                  "It is in the clipboard. Details in the log.",
                                  QtWidgets.QSystemTrayIcon.MessageIcon.Warning)
        try:
            QtGui.QGuiApplication.clipboard().setPixmap(pixmap)  # the unedited original (F-05, F-25)
        except Exception:
            log.exception("could not put the %s capture into the clipboard", mode)
            self.tray.showMessage("screenshot", "Could not put the capture into the clipboard. Details in the log.",
                                  QtWidgets.QSystemTrayIcon.MessageIcon.Warning)
        self.open_editor(self.editor.open_capture, path, pixmap)
        self.tell_monitors()


class SettingsDialog(QtWidgets.QDialog):
    """Settings (F-51): capture folder, shortcuts, Steps click mark, microphone, autostart. Save applies
    everything at once (F-41); after an error the dialog stays open and shows it."""

    def __init__(self, app):
        super().__init__()
        self.app, self.box = app, None
        self.setWindowTitle("screenshot settings")
        s = app.settings
        form = QtWidgets.QFormLayout(self)
        self.folder = QtWidgets.QLineEdit(s["capture_dir"])
        browse = QtWidgets.QPushButton("Browse...")
        browse.clicked.connect(self.browse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.folder)
        row.addWidget(browse)
        form.addRow("Capture folder", row)
        note = QtWidgets.QLabel("To change a shortcut, click its field and press the keys. All shortcuts pause while"
                                " this window is open.")
        note.setWordWrap(True)
        form.addRow(note)
        self.keys = {}
        for mode, label in LABELS.items():  # F-82
            text = s["hotkeys"][mode]
            edit = self.keys[mode] = HotkeyEdit(f"{label} shortcut", text, s["hotkey_codes"].get(text),
                                                default_settings()["hotkeys"][mode],
                                                lambda text, code, m=mode: self.refusal(m, text, code))
            edit.accepted.connect(self.clear_hints)
            row = QtWidgets.QGridLayout()
            row.addWidget(edit, 0, 0)
            row.addWidget(edit.reset, 0, 1)
            row.addWidget(edit.hint, 1, 0, 1, 2)
            form.addRow(f"{label} shortcut", row)
        self.delay = QtWidgets.QSpinBox(minimum=DELAYS[0], maximum=DELAYS[-1], suffix=" s", value=s["delay"])
        form.addRow("Countdown of Delayed region", self.delay)
        self.ring = QtWidgets.QCheckBox("Ring around the click")
        self.ring.setChecked(s["steps"]["ring"])
        self.number = QtWidgets.QCheckBox("Step number")
        self.number.setChecked(s["steps"]["number"])
        form.addRow("Steps click mark", self.ring)
        form.addRow("", self.number)
        self.microphone = MicrophoneChoice(s["microphone"], lambda: app.video is not None)
        self.finished.connect(self.microphone.stop)
        form.addRow("Microphone for videos", self.microphone)
        self.autostart = QtWidgets.QCheckBox("Start screenshot when I log in")
        self.autostart_state = QtWidgets.QLabel()
        self.autostart_state.setWordWrap(True)
        self.autostart_state.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("Autostart", self.autostart)
        form.addRow("", self.autostart_state)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Save
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.setMinimumWidth(520)
        self.show_autostart()

    def event(self, event):
        done = super().event(event)
        if event.type() in (QtCore.QEvent.Type.Show, QtCore.QEvent.Type.LayoutRequest):
            # Qt does not count wrapped labels (note, hints, autostart) into the height of a window
            self.resize(self.width(), max(self.height(), self.layout().totalHeightForWidth(self.width())))
        return done

    def show_autostart(self):
        """The real state of the entry (F-44), not a remembered setting."""
        exe = autostart.program()
        where = f"HKCU\\{autostart.RUN_KEY}" if sys.platform == "win32" else str(autostart.entry_file())
        try:
            current = autostart.read()
        except (OSError, ValueError) as e:
            log.exception("could not read the autostart entry")
            current, text = None, f"The autostart entry cannot be read: {e}"
        else:
            if current is None:
                text = "Off: there is no autostart entry."
            elif exe is not None and current == autostart.target(exe):
                text = "On: the entry starts this program."
            else:
                text = (f"An entry exists, but it starts {current}, not this program (folder moved,"
                        " or another copy). Save points it here; untick it to remove it.")
        if exe is None:
            text += ("\nAutostart is only offered by the portable program; this one runs from source"
                     f" ({sys.executable} -m screenshot).")
        self.autostart.setEnabled(exe is not None)
        self.autostart.setChecked(current is not None)
        self.autostart_state.setText(f"{text}\nEntry: {where}")

    def browse(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Capture folder",
                                                            str(Path(self.folder.text()).expanduser()))
        if folder:
            self.folder.setText(folder)

    def clear_hints(self):
        """A shortcut has changed, so 'already the shortcut of ...' below another field may be outdated."""
        for edit in self.keys.values():
            edit.show_hint("")

    def refusal(self, mode, text, code):
        """F-82: why `text` cannot be the shortcut of `mode`, or '' if it can."""
        try:
            new = hotkeys.parse(text, {} if code is None else {text: code})
        except ValueError as e:
            return f"{text} cannot be used ({e})."
        for other, edit in self.keys.items():
            try:
                if other != mode and hotkeys.parse(edit.spec, edit.codes()) == new:
                    return f"{text} is already the shortcut of {LABELS[other]}."
            except ValueError:
                pass  # an invalid one from the settings file; Save names it
        return ""

    def accept(self):
        codes = {}
        for edit in self.keys.values():
            codes |= edit.codes()
        errors = self.app.apply_settings(
            self.folder.text().strip(), {mode: edit.spec for mode, edit in self.keys.items()},
            self.delay.value(), {"ring": self.ring.isChecked(), "number": self.number.isChecked()},
            self.autostart.isChecked(), codes, self.microphone.chosen())
        self.show_autostart()
        if errors:
            self.app.release()  # F-82: Save has reserved the hotkeys; the dialog stays open, so pause them again
            log.warning("settings dialog: %s", " | ".join(errors))
            self.box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, "screenshot", "\n\n".join(
                [*errors, "All shortcuts stay paused until the settings window is closed."]), parent=self)
            self.box.show()  # non-modal; the dialog stays open for a correction
            return
        super().accept()


def mac_screen_capture_allowed():
    """macOS: without the Screen Recording permission, grabs silently show only the desktop
    background. Preflight checks without a prompt."""
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        return cg.CGPreflightScreenCaptureAccess()
    except Exception:
        log.exception("could not check the macOS Screen Recording permission")
        return True  # unknown: do not nag; the grab log lines still show a blank capture


def mac_listen_allowed():
    """macOS: Steps' listen-only click tap needs the Input Monitoring permission (macOS 10.15+)."""
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGPreflightListenEventAccess.restype = ctypes.c_bool
        return cg.CGPreflightListenEventAccess()
    except Exception:
        log.exception("could not check the macOS Input Monitoring permission")
        return True  # unknown: no warning; the log shows whether clicks arrive


def mac_accessibility_allowed():
    """macOS (F-73): synthesized wheel events need the Accessibility permission; without it
    they are dropped silently."""
    try:
        ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        ax.AXIsProcessTrusted.restype = ctypes.c_bool
        allowed = ax.AXIsProcessTrusted()
        log.info("macOS Accessibility permission: %s", allowed)
        return allowed
    except Exception:
        log.exception("could not check the macOS Accessibility permission")
        return True  # unknown: try; the log then shows whether anything moved


MAC_PERMISSIONS = {  # F-79: name in System Settings: (what needs it, its page there)
    "Screen Recording": ("all captures", "Privacy_ScreenCapture"),
    "Accessibility": ("Scrolling", "Privacy_Accessibility"),
    "Input Monitoring": ("Steps, and Esc or a click to stop Scrolling", "Privacy_ListenEvent")}


def mac_request(name):
    """macOS: show the system prompt for a permission, which also adds screenshot to its list, and
    open that page: macOS prompts only once, and only the user can switch the permission on."""
    log.info("macOS %s permission requested", name)
    try:
        if name == "Accessibility":
            import HIServices  # comes with pynput
            HIServices.AXIsProcessTrustedWithOptions({HIServices.kAXTrustedCheckOptionPrompt: True})
        else:
            cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            request = cg.CGRequestScreenCaptureAccess if name == "Screen Recording" else cg.CGRequestListenEventAccess
            request.restype = ctypes.c_bool
            request()
    except Exception:  # the page still opens, there screenshot can be added with +
        log.exception("could not request the macOS %s permission", name)
    url = "x-apple.systempreferences:com.apple.preference.security?" + MAC_PERMISSIONS[name][1]
    if not QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)):
        log.error("could not open %s", url)


class MacPermissions(QtWidgets.QDialog):
    """F-79: all macOS permissions in one window at the start, each missing one with a button."""

    def __init__(self, states, settings_path):
        # on top: a tray program has no Dock icon to find the window again behind System Settings
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.settings_path = settings_path
        self.setWindowTitle("screenshot: macOS permissions")
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel("screenshot needs these permissions. Click Allow... and switch screenshot on in"
                                          " System Settings, one after the other.", wordWrap=True))
        grid = QtWidgets.QGridLayout()
        layout.addLayout(grid)
        self.allow = {}
        for row, (name, allowed) in enumerate(states.items()):
            grid.addWidget(QtWidgets.QLabel(f"<b>{name}</b><br>for {MAC_PERMISSIONS[name][0]}"), row, 0)
            if allowed:
                grid.addWidget(QtWidgets.QLabel("✓ allowed"), row, 1)
            else:
                button = self.allow[name] = QtWidgets.QPushButton("Allow...", autoDefault=False)
                button.clicked.connect(lambda _=False, n=name: mac_request(n))
                grid.addWidget(button, row, 1)
        layout.addWidget(QtWidgets.QLabel("When all are switched on, quit screenshot and start it again: macOS applies"
                                          " them only then. If a switch is already on, it belongs to an older version:"
                                          " remove screenshot from that list with the minus button and click Allow...",
                                          wordWrap=True))
        buttons = QtWidgets.QDialogButtonBox()
        self.quit = buttons.addButton("Quit screenshot", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.later = buttons.addButton("Later", QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        self.quit.clicked.connect(QtWidgets.QApplication.quit)
        self.later.clicked.connect(self.ask_later)
        layout.addWidget(buttons)

    def ask_later(self):
        """Only this button counts as an answer: macOS itself restarts screenshot after Screen
        Recording was allowed, and then the window must come back for the other permissions."""
        try:
            update_settings(self.settings_path, {"permissions_asked": VERSION})
        except (OSError, ValueError):  # the window comes back at the next start
            log.exception("could not store the answer in %s", self.settings_path)
        self.reject()


def mac_permissions(settings, settings_path):
    """F-79: the window if a permission is missing, else None. Without Screen Recording it comes at
    every start; if only the others are missing, until Later was clicked in this version."""
    states = {"Screen Recording": mac_screen_capture_allowed(), "Accessibility": mac_accessibility_allowed(),
              "Input Monitoring": mac_listen_allowed()}
    log.info("macOS permissions: %s", states)
    if all(states.values()) or (states["Screen Recording"] and settings["permissions_asked"] == VERSION):
        return None
    window = MacPermissions(states, settings_path)
    window.show()  # non-modal: the tray starts anyway
    window.raise_()
    window.activateWindow()
    return window


def main():
    folder = config_dir()
    setup_logging(folder)
    log.info("screenshot %s starting (Python %s, %s)", VERSION, platform.python_version(), platform.platform())
    app = QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("screenshot")
    app.setQuitOnLastWindowClosed(False)
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C in the terminal quits
    log.info("Qt %s, platform %s, frozen %s, executable %s", QtCore.qVersion(), app.platformName(),
             getattr(sys, "frozen", False), sys.executable)
    watch_screens(app)

    if sys.platform == "linux" and os.environ.get("XDG_SESSION_TYPE") == "wayland":
        log.error("Wayland session detected, exiting")
        QtWidgets.QMessageBox.critical(None, "screenshot",
                                       "Wayland is not supported. Please log in with an X11 session.")
        return 1

    settings_path = folder / "settings.json"
    settings = load_settings(settings_path)
    _window = mac_permissions(settings, settings_path) if sys.platform == "darwin" else None  # noqa: F841 - must stay referenced
    _app = App(settings, settings_path)  # noqa: F841 - must stay referenced
    code = app.exec()
    log.info("screenshot quit")
    return code
