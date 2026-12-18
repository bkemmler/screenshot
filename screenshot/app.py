"""Tray icon, capture flow and preview window."""
import os
import platform
import signal
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import VERSION, hotkeys_x11
from .core import config_dir, crop, load_settings, log, save_png, setup_logging

Qt = QtCore.Qt
OVERLAY_FLAGS = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.X11BypassWindowManagerHint)
RED = QtGui.QColor(230, 30, 30)
MENU_DELAY_MS = 400  # let the tray menu disappear before the screen is grabbed


class RegionSelector(QtWidgets.QWidget):
    """Full-screen overlay showing a frozen screenshot; drag selects a rectangle (F-01).
    Emits `done` with the cropped pixmap, or None if cancelled by Esc or right click."""
    done = QtCore.Signal(object)

    def __init__(self, screen):
        super().__init__(None, OVERLAY_FLAGS)
        self.shot = screen.grabWindow(0)  # X11 grabs carry no mouse cursor (F-04)
        self.origin = None
        self.sel = QtCore.QRect()
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.show()
        self.grabKeyboard()  # bypass-WM windows get no focus, Esc needs the grab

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
            self.hotkeys = hotkeys_x11.X11Hotkeys(keys)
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
        screen = QtGui.QGuiApplication.screenAt(QtGui.QCursor.pos()) or QtGui.QGuiApplication.primaryScreen()
        if mode == "fullscreen":  # F-03: the screen under the mouse pointer
            self.deliver(screen.grabWindow(0), mode)
        else:
            self.selector = RegionSelector(screen)
            self.selector.done.connect(self.region_done)

    def region_done(self, pixmap):
        self.selector = None
        if pixmap is None:
            log.info("region cancelled")
        else:
            self.deliver(pixmap, "region")

    def deliver(self, pixmap, mode):
        """Save (F-30), clipboard and preview. The latter two also run if saving fails,
        so the capture is not lost."""
        path = None
        try:
            path = save_png(pixmap, self.out, mode)
            log.info("%s %dx%d saved: %s", mode, pixmap.width(), pixmap.height(), path)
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


def main():
    folder = config_dir()
    setup_logging(folder)
    log.info("screenshot %s starting (Python %s, %s)", VERSION, platform.python_version(), platform.platform())
    app = QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("screenshot")
    app.setQuitOnLastWindowClosed(False)
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C in the terminal quits

    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        log.error("Wayland session detected, exiting")
        QtWidgets.QMessageBox.critical(None, "screenshot",
                                       "Wayland is not supported. Please log in with an X11 session.")
        return 1

    settings_path = folder / "settings.json"
    _app = App(load_settings(settings_path), settings_path)  # noqa: F841 - must stay referenced
    code = app.exec()
    log.info("screenshot quit")
    return code
