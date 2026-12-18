#!/usr/bin/env python3
"""screenshot - feasibility prototype for Linux/X11. Throwaway code, not the app.

Proves three risky parts: region capture, global hotkeys, step recording
(one image per mouse click inside a region).

Usage:
    python3 prototype.py [--out DIR]   run (tray icon + hotkeys)
    python3 prototype.py --selftest    check the pure logic without a display

Hotkeys: Ctrl+Alt+R region capture, Ctrl+Alt+S start/stop step recording.
In the region overlay: drag to select, Esc or right click cancels.
"""
import argparse
import logging
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    Signal = QtCore.Signal
except ImportError:  # Debian ships PyQt6; the real app targets PySide6 (LGPL)
    from PyQt6 import QtCore, QtGui, QtWidgets
    Signal = QtCore.pyqtSignal

Qt = QtCore.Qt
log = logging.getLogger("screenshot")
OVERLAY_FLAGS = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.X11BypassWindowManagerHint)
RED = QtGui.QColor(230, 30, 30)
BORDER = 3


def stamp():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def to_logical(x, y, dpr):
    """pynput reports X11 device pixels, Qt works in logical pixels."""
    # shortcut: one scale factor for the whole desktop; revisit for mixed-DPI multi-monitor
    return QtCore.QPoint(round(x / dpr), round(y / dpr))


def crop(shot, sel):
    """Cut the logical rect `sel` out of a (possibly HiDPI) pixmap."""
    dpr = shot.devicePixelRatio()
    return shot.copy(QtCore.QRect(round(sel.x() * dpr), round(sel.y() * dpr),
                                  round(sel.width() * dpr), round(sel.height() * dpr)))


def draw_marker(pixmap, pos, number=None):
    """Ring at the click position, optional step number in a badge next to it."""
    p = QtGui.QPainter(pixmap)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setPen(QtGui.QPen(RED, 3))
    p.drawEllipse(pos, 14, 14)
    if number is not None:
        badge = QtCore.QRect(pos.x() + 12, pos.y() - 30, 22, 22)
        p.setBrush(RED)
        p.drawEllipse(badge)
        p.setPen(Qt.GlobalColor.white)
        font = p.font()
        font.setBold(True)
        font.setPixelSize(13)
        p.setFont(font)
        p.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(number))
    p.end()


class RegionSelector(QtWidgets.QWidget):
    """Full-screen overlay showing a frozen screenshot; drag selects a rectangle."""
    selected = Signal(object, object)  # QRect (logical, screen-relative), frozen QPixmap
    cancelled = Signal()

    def __init__(self, screen):
        super().__init__(None, OVERLAY_FLAGS)
        self.shot = screen.grabWindow(0)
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
            self.sel = QtCore.QRect(self.origin, e.position().toPoint()).normalized()
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.origin is not None:
            ok = self.sel.width() > 4 and self.sel.height() > 4
            self._finish(self.sel if ok else None)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self._finish(None)

    def _finish(self, sel):
        self.releaseKeyboard()
        self.close()
        if sel is None:
            self.cancelled.emit()
        else:
            self.selected.emit(sel, self.shot)


class Frame(QtWidgets.QWidget):
    """Red border around the recorded region. Lies outside the region, so it is
    never in the pictures; the mask keeps the inside clickable without a compositor."""

    def __init__(self, global_rect):
        super().__init__(None, OVERLAY_FLAGS | Qt.WindowType.WindowTransparentForInput)
        outer = global_rect.adjusted(-BORDER, -BORDER, BORDER, BORDER)
        self.setGeometry(outer)
        inner = QtCore.QRect(BORDER, BORDER, global_rect.width(), global_rect.height())
        self.setMask(QtGui.QRegion(self.rect()) - QtGui.QRegion(inner))
        self.show()

    def paintEvent(self, _):
        QtGui.QPainter(self).fillRect(self.rect(), RED)


class Proto(QtCore.QObject):
    hotkey = Signal(str)               # emitted from the pynput thread
    clicked = Signal(int, int, float)  # x, y (device px), time.monotonic()

    def __init__(self, out):
        super().__init__()
        self.out = out
        self.selector = None
        self.steps = None      # dict while a step recording runs
        self.previews = []     # keep preview windows alive
        self.hotkey.connect(self.on_hotkey)
        self.clicked.connect(self.on_click)

        from pynput import keyboard  # needs a reachable X server, so not at module level
        # shortcut: pynput only listens (XRecord); the keys still reach the focused app and
        # conflicts cannot be detected. The real app should grab the keys (XGrabKey).
        self.hk = keyboard.GlobalHotKeys({
            "<ctrl>+<alt>+r": lambda: self.hotkey.emit("region"),
            "<ctrl>+<alt>+s": lambda: self.hotkey.emit("steps"),
        })
        self.hk.start()

        icon = QtWidgets.QApplication.style().standardIcon(
            QtWidgets.QStyle.StandardPixmap.SP_DesktopIcon)
        self.tray = QtWidgets.QSystemTrayIcon(icon)
        menu = QtWidgets.QMenu()
        # delay: let the tray menu disappear before the screen is grabbed
        menu.addAction("Region (Ctrl+Alt+R)",
                       lambda: QtCore.QTimer.singleShot(400, lambda: self.on_hotkey("region")))
        menu.addAction("Steps start/stop (Ctrl+Alt+S)",
                       lambda: QtCore.QTimer.singleShot(400, lambda: self.on_hotkey("steps")))
        menu.addAction("Quit", QtWidgets.QApplication.quit)
        self.menu = menu
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("screenshot prototype")
        self.tray.show()
        log.info("ready, output dir %s", out)

    # --- hotkeys -----------------------------------------------------------
    def on_hotkey(self, mode):
        log.info("hotkey: %s", mode)
        if self.selector is not None:
            return
        if mode == "steps" and self.steps is not None:
            self.stop_steps()
            return
        if mode == "region" and self.steps is not None:
            return
        screen = (QtGui.QGuiApplication.screenAt(QtGui.QCursor.pos())
                  or QtGui.QGuiApplication.primaryScreen())
        self.selector = RegionSelector(screen)
        self.selector.cancelled.connect(self.on_cancel)
        handler = self.save_region if mode == "region" else self.start_steps
        self.selector.selected.connect(lambda sel, shot: handler(screen, sel, shot))

    def on_cancel(self):
        log.info("selection cancelled")
        self.selector = None

    # --- region ------------------------------------------------------------
    def save_region(self, _screen, sel, shot):
        self.selector = None
        pm = crop(shot, sel)
        path = self.out / f"{stamp()}_region.png"
        if not pm.save(str(path)):
            log.error("could not write %s", path)
            return
        QtGui.QGuiApplication.clipboard().setPixmap(pm)
        log.info("region %dx%d saved: %s", sel.width(), sel.height(), path)
        self.preview(pm, str(path))

    # --- steps -------------------------------------------------------------
    def start_steps(self, screen, sel, _shot):
        self.selector = None
        from pynput import mouse
        folder = self.out / f"{stamp()}_steps"
        folder.mkdir(parents=True)
        global_rect = sel.translated(screen.geometry().topLeft())
        listener = mouse.Listener(on_click=self._pynput_click)
        self.steps = dict(screen=screen, sel=sel, rect=global_rect, dir=folder, n=0,
                          frame=Frame(global_rect), listener=listener)
        listener.start()
        log.info("steps started: region %s -> %s", global_rect, folder)

    def _pynput_click(self, x, y, button, pressed):  # runs in the pynput thread
        if pressed and button.name in ("left", "right"):
            self.clicked.emit(int(x), int(y), time.monotonic())

    def grab_step(self):
        s = self.steps
        r = s["sel"]
        return s["screen"].grabWindow(0, r.x(), r.y(), r.width(), r.height())

    def save_step(self, pm):
        s = self.steps
        s["n"] += 1
        path = s["dir"] / f"{s['n']:03d}.png"
        if not pm.save(str(path)):
            log.error("could not write %s", path)
        return path

    def on_click(self, x, y, t):
        s = self.steps
        if s is None:
            return
        pt = to_logical(x, y, s["screen"].devicePixelRatio())
        if not s["rect"].contains(pt):
            return
        pm = self.grab_step()
        delay_ms = (time.monotonic() - t) * 1000  # how far "moment of the click" is off
        draw_marker(pm, pt - s["rect"].topLeft(), s["n"] + 1)
        path = self.save_step(pm)
        log.info("step %d at %d,%d, grabbed %.0f ms after the click: %s",
                 s["n"], pt.x(), pt.y(), delay_ms, path.name)

    def stop_steps(self):
        s = self.steps
        s["listener"].stop()
        s["frame"].close()
        QtWidgets.QApplication.processEvents()
        pm = self.grab_step()  # final state, no marker
        path = self.save_step(pm)
        self.steps = None
        log.info("steps stopped: %d images in %s", s["n"], s["dir"])
        self.tray.showMessage("screenshot", f"{s['n']} step images in {s['dir']}")
        self.preview(pm, str(path))

    def preview(self, pm, title):
        w = QtWidgets.QLabel()
        w.setWindowTitle(title)
        w.setPixmap(pm)
        w.show()
        self.previews.append(w)


def selftest():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QtWidgets.QApplication(sys.argv[:1])
    assert to_logical(200, 101, 2.0) == QtCore.QPoint(100, 50)

    shot = QtGui.QPixmap(400, 200)  # 200x100 logical at 2x
    shot.setDevicePixelRatio(2.0)
    shot.fill(Qt.GlobalColor.white)
    part = crop(shot, QtCore.QRect(10, 20, 50, 30))
    assert (part.width(), part.height()) == (100, 60), part.size()

    pm = QtGui.QPixmap(100, 100)
    pm.fill(Qt.GlobalColor.white)
    draw_marker(pm, QtCore.QPoint(50, 50), 7)
    img = pm.toImage()
    assert img.pixelColor(50, 50) == QtGui.QColor("white"), "click target must stay visible"
    assert img.pixelColor(64, 50).red() > 200 and img.pixelColor(64, 50).green() < 120, "ring"
    assert img.pixelColor(66, 24).green() < 120, "badge"

    frame = Frame(QtCore.QRect(100, 100, 50, 40))
    assert frame.geometry() == QtCore.QRect(97, 97, 56, 46), frame.geometry()
    assert not frame.mask().contains(QtCore.QPoint(20, 20)), "inside must stay clickable"
    assert frame.mask().contains(QtCore.QPoint(1, 1))
    del app
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, help="output directory (default: Pictures/screenshot)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()

    app = QtWidgets.QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C in the terminal quits

    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        QtWidgets.QMessageBox.critical(None, "screenshot",
                                       "Wayland is not supported. Please log in with an X11 session.")
        return 1

    pictures = QtCore.QStandardPaths.writableLocation(
        QtCore.QStandardPaths.StandardLocation.PicturesLocation)
    out = args.out or Path(pictures) / "screenshot"
    out.mkdir(parents=True, exist_ok=True)
    cfg = Path.home() / ".config" / "screenshot"
    cfg.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(cfg / "prototype.log", encoding="utf-8")])
    sys.excepthook = lambda *exc: log.critical("unhandled error", exc_info=exc)

    proto = Proto(out)  # noqa: F841 - must stay referenced
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
