"""Tray icon, capture flow and preview window."""
import ctypes
import os
import platform
import signal
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import VERSION
from .core import config_dir, crop, load_settings, log, save_png, setup_logging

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
MENU_DELAY_MS = 400  # let the tray menu disappear before the screen is grabbed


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


def take_keyboard(overlay):
    overlay.grabKeyboard()  # X11: bypass-WM windows get no focus, Esc needs the grab
    if sys.platform != "linux":  # elsewhere the grab is Qt-internal: the window must be active for Esc
        overlay.raise_()
        overlay.activateWindow()
        QtCore.QTimer.singleShot(300, lambda: log.info("overlay active: %s", overlay.isActiveWindow()))


class RegionSelector(QtWidgets.QWidget):
    """Full-screen overlay showing a frozen screenshot; drag selects a rectangle (F-01).
    Emits `done` with the cropped pixmap, or None if cancelled by Esc or right click."""
    done = QtCore.Signal(object)

    def __init__(self, screen):
        super().__init__(None, OVERLAY_FLAGS)
        self.shot = grab(screen)
        self.origin = None
        self.sel = QtCore.QRect()
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.show()
        take_keyboard(self)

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
            self._finish(crop(self.shot, self.sel) if ok else None)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self._finish(None)

    def _finish(self, pixmap):
        self.releaseKeyboard()
        self.close()
        self.done.emit(pixmap)


class ScreenPicker(QtCore.QObject):
    """One overlay per screen, each showing its screen frozen; a left click captures the
    clicked screen (F-03). Emits `done` with its pixmap, or None if cancelled by Esc or right click."""
    done = QtCore.Signal(object)

    def __init__(self, screens):
        super().__init__()
        shots = [grab(s) for s in screens]  # grab all before any overlay covers a screen
        self.overlays = [ScreenOverlay(self, s, shot) for s, shot in zip(screens, shots)]
        take_keyboard(self.overlays[0])  # one suffices: Esc arrives there wherever the pointer is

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
        self.show()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        # asking the cursor instead of tracking enter/leave also covers the pointer already being here at show()
        if self.geometry().contains(QtGui.QCursor.pos()):
            p.setPen(QtGui.QPen(RED, 4))
            p.drawRect(self.rect().adjusted(2, 2, -2, -2))
        else:
            p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 110))

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            log.info("fullscreen: screen %s picked", self.name)
            self.picker.finish(self.shot)
        else:
            self.picker.finish(None)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.picker.finish(None)


class App(QtCore.QObject):
    def __init__(self, settings, settings_path):
        super().__init__()
        self.out = Path(settings["capture_dir"]).expanduser()
        self.settings_path = settings_path
        self.selector = None
        self.box = None
        self.preview = QtWidgets.QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        keys = settings["hotkeys"]
        menu = QtWidgets.QMenu()
        for mode, label in (("region", "Region"), ("fullscreen", "Fullscreen")):
            menu.addAction(f"{label}\t{keys[mode]}",
                           lambda m=mode: QtCore.QTimer.singleShot(MENU_DELAY_MS, lambda: self.capture(m)))
        menu.addSeparator()
        menu.addAction(f"Version {VERSION}").setEnabled(False)
        menu.addAction("Quit", QtWidgets.QApplication.quit)
        self.menu = menu
        icon = QtWidgets.QApplication.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DesktopIcon)
        self.tray = QtWidgets.QSystemTrayIcon(icon)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip(f"screenshot {VERSION}")
        if not QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            log.warning("no system tray available; only the hotkeys work, quit with Ctrl+C or kill")
        self.tray.show()
        log.info("capture folder %s", self.out)

        try:
            self.hotkeys = hotkeys.Hotkeys(keys)
        except Exception:
            log.exception("global hotkeys unavailable")
            self.warn("Global shortcuts are not available, use the tray menu.\n"
                      f"Details: {settings_path.parent / 'screenshot.log'}")
            return
        self.hotkeys.triggered.connect(self.capture)
        if self.hotkeys.errors:
            for msg in self.hotkeys.errors:
                log.warning("hotkey not registered: %s", msg)
            self.warn("These shortcuts could not be registered:\n\n" + "\n".join(self.hotkeys.errors)
                      + f"\n\nChange them in {settings_path} and restart screenshot."
                      " The tray menu still offers every capture mode.")

    def warn(self, text):
        self.box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, "screenshot", text)
        self.box.show()  # non-modal: the app keeps running

    def capture(self, mode):
        log.info("capture requested: %s", mode)
        if self.selector is not None:
            return
        if mode == "fullscreen":  # F-03: the user clicks the screen to capture
            screens = QtGui.QGuiApplication.screens()
            if len(screens) == 1:  # nothing to choose
                self.deliver(grab(screens[0]), mode)
                return
            self.selector = ScreenPicker(screens)
        else:
            screen = QtGui.QGuiApplication.screenAt(QtGui.QCursor.pos()) or QtGui.QGuiApplication.primaryScreen()
            self.selector = RegionSelector(screen)
        self.selector.done.connect(lambda pixmap: self.selection_done(pixmap, mode))

    def selection_done(self, pixmap, mode):
        self.selector = None
        if pixmap is None:
            log.info("%s cancelled", mode)
        else:
            self.deliver(pixmap, mode)

    def deliver(self, pixmap, mode):
        """Save (F-30), clipboard and preview. The latter two also run if saving fails,
        so the capture is not lost."""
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
        QtGui.QGuiApplication.clipboard().setPixmap(pixmap)
        self.show_preview(pixmap, path)

    def show_preview(self, pixmap, path):
        # shortcut: plain preview window until the editor arrives in M4
        dpr = pixmap.devicePixelRatio()
        box = self.preview.screen().availableGeometry().size() * 0.7 * dpr  # device pixels
        if pixmap.width() > box.width() or pixmap.height() > box.height():
            pixmap = pixmap.scaled(box, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
            pixmap.setDevicePixelRatio(dpr)
        self.preview.setPixmap(pixmap)
        self.preview.setWindowTitle(f"screenshot - {path.name if path else 'not saved'}")
        self.preview.adjustSize()
        self.preview.show()
        self.preview.raise_()
        self.preview.activateWindow()


def mac_screen_capture_allowed():
    """macOS: without the Screen Recording permission, grabs silently show only the desktop
    background. Preflight checks without a prompt; Request shows the system prompt (once)."""
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGPreflightScreenCaptureAccess.restype = cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
        allowed = cg.CGPreflightScreenCaptureAccess()
        log.info("macOS Screen Recording permission: %s", allowed)
        if not allowed:
            cg.CGRequestScreenCaptureAccess()
        return allowed
    except Exception:
        log.exception("could not check the macOS Screen Recording permission")
        return True  # unknown: do not nag; the grab log lines still show a blank capture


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
    for s in app.screens():
        g = s.geometry()
        log.info("screen %s at %d,%d %dx%d dpr %s", s.name(), g.x(), g.y(), g.width(), g.height(),
                 s.devicePixelRatio())

    if sys.platform == "linux" and os.environ.get("XDG_SESSION_TYPE") == "wayland":
        log.error("Wayland session detected, exiting")
        QtWidgets.QMessageBox.critical(None, "screenshot",
                                       "Wayland is not supported. Please log in with an X11 session.")
        return 1

    box = None
    if sys.platform == "darwin" and not mac_screen_capture_allowed():
        box = QtWidgets.QMessageBox(
            QtWidgets.QMessageBox.Icon.Warning, "screenshot",
            "screenshot has no Screen Recording permission, so captures show only the desktop"
            " background.\n\nAllow it in System Settings > Privacy & Security > Screen Recording,"
            " then quit and restart screenshot.")
        box.show()  # non-modal: the tray starts anyway

    settings_path = folder / "settings.json"
    _app = App(load_settings(settings_path), settings_path)  # noqa: F841 - must stay referenced
    code = app.exec()
    log.info("screenshot quit")
    return code
