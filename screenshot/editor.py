"""Editor window (F-05, F-17, F-20 to F-28, F-32 to F-36, F-60 to F-72, F-80, F-83, F-84, F-90).

Scene coordinates are image pixels. The background is the capture; annotations are items on
top of it. Saving writes the rendered image and, next to it, the annotations (F-80).
"""
import hashlib
import html
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import autostart, ocr, sensitive
from .core import LABELS, PALETTE, SIZES, THUMBS, log, save_png, store_editor_settings

Qt = QtCore.Qt
# shortcut: fixed block size in image pixels; text much larger than ~40 px may stay guessable,
# make the block depend on the blurred height if users blur big headings.
BLOCK = 16
STRIP_SIZE = 20  # captures per page of the strip (F-26, F-69)
LABEL_H = 48     # strip height above the thumbnail: label and margins
ZOOM_STEP = 1.25  # F-61: one key press or wheel notch
MAX_ZOOM = 8.0
OCR_TIMEOUT = 30000  # ms
CAPTURE_NAME = re.compile(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_((region|window|fullscreen|scroll|paste)(_\d+)?\.png|video(_\d+)?\.mp4|steps(_\d+)?)")
TOOLS = [("select", "Select", "V"), ("frame", "Frame", "R"), ("arrow", "Arrow", "A"), ("text", "Text", "T"),
         ("number", "Number", "N"), ("blur", "Blur", "B"), ("redact", "Redact", "X"), ("crop", "Crop", "C")]
AREAS = ("blur", "redact")  # they hide what is below: hit on their whole area, no colour or size
LIGHT = {"#ffd400", "#ffffff"}  # palette colours that need black digits on a number marker
ARROWS = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: 0, Qt.Key.Key_Down: 0}
# F-64: the area with the focus gets a 2 px frame in the blue of the app icon; the other keeps a
# transparent one of the same width, so the layout does not move when the focus changes
FOCUS_FRAME = ("QGraphicsView, QListWidget { border: 2px solid transparent; }"
               " QGraphicsView:focus, QListWidget:focus { border-color: #0078d4; }"
               # F-66: an image of a Steps recording (property `steps`, set in show_paging) is framed green
               " QGraphicsView[steps=\"end\"]:focus { border-color: #5fd35f; }"
               " QGraphicsView[steps=\"mid\"]:focus { border-color: #1e7d32; }")
SK = QtGui.QKeySequence.StandardKey
# F-65: keys of the editor besides the tools (TOOLS), for the help window (F1). README.md
# repeats each text in its key table; tests check that, and that every toolbar shortcut is listed.
HELP_KEYS = [
    ((SK.Undo, SK.Redo), "Undo / redo"),
    ((SK.Delete, "Backspace"), "Delete the selected annotations"),
    ((SK.Delete,), "In the image, with nothing selected: move the image shown to the trash"),
    ((SK.Copy,), "Copy the edited image to the clipboard"),
    ((SK.Paste,), "Open the image of the clipboard as a new capture"),
    (("Ctrl+T",), "Copy the text of the image to the clipboard (German and English)"),
    (("Shift+X",), "Redact e-mail addresses, IBANs and phone numbers found in the image"),
    ((SK.Save,), "Save the edited image"),
    (("Ctrl+Shift+S",), "Save as PNG or JPG"),
    (("Ctrl++", "Ctrl+-"), "Zoom in / out"),
    (("Ctrl+0", "Ctrl+1"), "Fit the image into the window / show it at 100 %"),
    (("Ctrl+Left", "Ctrl+Right", "PgUp", "PgDown"), "Previous / next image of a Steps recording"),
    (("Home", "End"), "In the image: first / last image of a Steps recording"),
    (("Left", "Right"), "In the image: open the previous / next capture of the strip"),
    (("Down", "F6"), "In the image: focus to the strip"),
    (("Left", "Right", "Home", "End"), "In the strip: move the mark"),
    (("P",), "Play the video shown, like a double-click on it"),
    (("Return", "Space"), "In the strip: open the marked capture"),
    ((SK.Delete, "Backspace"), "In the strip: move the marked capture to the trash"),
    (("Return", "Space"), "In the strip, on a triangle: show the newer / older captures"),
    (("Left", "Right"), "In the strip, on the left / right triangle: show the newer / older captures"),
    (("Up", "F6"), "In the strip: focus to the image"),
    (("Ctrl++", "Ctrl+-"), "In the strip: change the thumbnail size"),
    (("Esc",), "Close the key help, end editing a text, back to Select, otherwise close the editor"),
    (("F1",), "Show or close this key help"),
]
# F-68: toolbar icons on a 24 px grid, keyed by the action text. "line" is a polyline of x, y
# pairs, "fill" a filled polygon, "rect" an outline x, y, w, h, "box" a filled one, "circle"
# and "dot" an outline and a filled circle x, y, r, "arc" x, y, w, h, start, span in degrees.
# A string draws that icon mirrored.
ICONS = {
    "Select": [("fill", 7, 3, 7, 19, 11, 15.5, 14, 21.5, 16.5, 20.3, 13.6, 14.5, 18.5, 14.5)],
    "Frame": [("rect", 4, 6, 16, 12)],
    "Arrow": [("line", 5, 19, 13.5, 10.5), ("fill", 19, 5, 10.5, 7.8, 16.2, 13.5)],
    "Text": [("line", 6, 5, 18, 5), ("line", 12, 5, 12, 19), ("line", 9, 19, 15, 19)],
    "Number": [("circle", 12, 12, 9), ("line", 10, 9, 13, 7, 13, 17), ("line", 10, 17, 16, 17)],
    "Blur": [("rect", 4, 4, 16, 16), *(("box", 4 + 4 * c, 4 + 4 * r, 4, 4) for r in range(4) for c in range(4) if (r + c) % 2)],
    "Redact": [("rect", 4, 4, 16, 16), ("box", 4, 9, 16, 6)],
    "Suggest redactions": [("line", 3, 4, 20, 4), ("box", 2, 8, 9, 6), ("line", 3, 18, 8, 18), ("circle", 16, 14, 4), ("line", 19, 17, 22, 21)],
    "Crop": [("line", 7, 2, 7, 17, 22, 17), ("line", 2, 7, 17, 7, 17, 22)],
    "Reset crop": [("line", 3, 9, 3, 3, 9, 3), ("line", 15, 3, 21, 3, 21, 9), ("line", 21, 15, 21, 21, 15, 21),
                   ("line", 9, 21, 3, 21, 3, 15), ("rect", 8, 8, 8, 8)],
    "Undo": [("line", 8, 9, 13, 9), ("arc", 8, 9, 10, 10, 90, -180), ("line", 13, 19, 8, 19), ("fill", 3, 9, 9, 4, 9, 14)],
    "Redo": "Undo",
    "Delete": [("line", 4, 6, 20, 6), ("line", 9, 6, 9, 3, 15, 3, 15, 6), ("line", 6, 6, 7, 21, 17, 21, 18, 6),
               ("line", 10, 10, 10, 17), ("line", 14, 10, 14, 17)],
    "Copy": [("rect", 9, 8, 11, 13), ("line", 15, 8, 15, 3, 4, 3, 4, 16, 9, 16)],
    "Paste": [("line", 8, 5, 5, 5, 5, 21, 19, 21, 19, 5, 16, 5), ("box", 8, 3, 8, 4), ("line", 12, 10, 12, 14),
              ("fill", 12, 18, 8, 13.5, 16, 13.5)],
    "Copy text": [("rect", 3, 3, 18, 18), ("line", 7.5, 8, 16.5, 8), ("line", 12, 8, 12, 17)],
    "Save": [("line", 4, 4, 17, 4, 20, 7, 20, 20, 4, 20, 4, 4), ("rect", 8, 4, 7, 5), ("rect", 7, 13, 10, 7)],
    "Save as": [("line", 3, 3, 13, 3, 16, 6, 16, 16, 3, 16, 3, 3), ("rect", 6, 3, 6, 4), ("rect", 6, 10, 7, 6),
                ("line", 19, 16, 19, 22), ("line", 16, 19, 22, 19)],
    "< Prev": [("line", 15, 5, 8, 12, 15, 19)],
    "Next >": "< Prev",
    "Always on top": [("line", 9, 3, 15, 3), ("line", 10, 3, 10, 10, 7, 14, 17, 14, 14, 10, 14, 3), ("line", 12, 14, 12, 21)],
    "?": [("arc", 7, 3, 10, 10, 180, -270), ("line", 12, 13, 12, 16), ("dot", 12, 20, 1.5)],
    # F-69: the strip entries that page, drawn at thumbnail size
    "Older captures": [("fill", 8, 4, 18, 12, 8, 20)],
    "Newer captures": "Older captures",
    "Play": [("fill", 7, 4, 20, 12, 7, 20)],
    # F-89: the control window of a video
    "Microphone": [("line", 12, 5, 12, 12), ("rect", 9, 3, 6, 11), ("arc", 5, 5, 14, 13, 180, 180), ("line", 12, 18, 12, 21),
                   ("line", 8, 21, 16, 21)],
    "System sound": [("fill", 3, 9, 7, 9, 12, 4, 12, 20, 7, 15, 3, 15), ("arc", 11, 8, 6, 8, -70, 140), ("arc", 10, 4, 12, 16, -60, 120)],
    # F-86: the Steps control window, next to "Number": a ring with the pointer at its centre
    "Click ring": [("circle", 10, 10, 8), ("fill", 10, 9, 10, 20.5, 12.8, 18.2, 14.8, 22.3, 16.8, 21.3, 14.8, 17.3, 18.3, 17)],
}


def toolbar_icon(name, palette, size=QtCore.QSize(24, 24)):
    """F-68: the icon `name` of ICONS in the palette's button text colour, normal and disabled,
    for 1x and 2x screens. A larger `size` scales the 24 px grid to its height, centred (F-69)."""
    mirrored = isinstance(ICONS[name], str)
    commands = ICONS[ICONS[name]] if mirrored else ICONS[name]
    icon = QtGui.QIcon()
    for mode, group in ((QtGui.QIcon.Mode.Normal, QtGui.QPalette.ColorGroup.Active),
                        (QtGui.QIcon.Mode.Disabled, QtGui.QPalette.ColorGroup.Disabled)):
        colour = palette.color(group, QtGui.QPalette.ColorRole.ButtonText)
        pen = QtGui.QPen(colour, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        for ratio in (1, 2):
            pixmap = QtGui.QPixmap(size * ratio)
            pixmap.setDevicePixelRatio(ratio)
            pixmap.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(pixmap)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.translate((size.width() - size.height()) / 2, 0)
            p.scale(size.height() / 24, size.height() / 24)
            if mirrored:
                p.translate(24, 0)
                p.scale(-1, 1)
            for kind, *v in commands:
                p.setPen(Qt.PenStyle.NoPen if kind == "box" else pen)
                p.setBrush(colour if kind in ("fill", "box", "dot") else Qt.BrushStyle.NoBrush)
                points = [QtCore.QPointF(x, y) for x, y in zip(v[::2], v[1::2])]
                if kind == "line":
                    p.drawPolyline(points)
                elif kind == "fill":
                    p.drawPolygon(points)
                elif kind in ("rect", "box"):
                    p.drawRect(QtCore.QRectF(*v))
                elif kind in ("circle", "dot"):
                    p.drawEllipse(QtCore.QPointF(v[0], v[1]), v[2], v[2])
                else:  # arc
                    p.drawArc(QtCore.QRectF(*v[:4]), v[4] * 16, v[5] * 16)
            p.end()
            icon.addPixmap(pixmap, mode)
    return icon


def edited_path(path):
    """The one edited version of a capture (F-32): 2026-..._region.png -> 2026-..._region_edited.png."""
    return path.with_name(f"{path.stem}_edited.png")


def source_path(path):
    """How a capture looks now: its edited version if there is one, otherwise the original."""
    edited = edited_path(path)
    return edited if edited.exists() else path


def annotations_path(path):
    """F-80: the annotations of the edited version: ..._region.png -> ..._region_edited.json."""
    return edited_path(path).with_suffix(".json")


def is_video(path):
    return path is not None and path.suffix == ".mp4"


def read_image(path, size=None):
    """The image `path`, or the first one of a video with a play sign on it (F-90); fitted into `size`."""
    if is_video(path):
        from .video import first_image  # loads FFmpeg, so only when it is needed
        image = first_image(path)
    else:
        image = QtGui.QImage(str(path))
    if image.isNull():
        return image
    if size is not None:
        image = image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if is_video(path):
        r = max(10.0, min(image.width(), image.height()) / 8)
        p = QtGui.QPainter(image)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.translate(QtCore.QRectF(image.rect()).center())
        p.setPen(QtGui.QPen(Qt.GlobalColor.white, r / 10))
        p.setBrush(QtGui.QColor(0, 0, 0, 160))
        p.drawEllipse(QtCore.QPointF(), r, r)
        p.setBrush(Qt.GlobalColor.white)
        p.drawPolygon([QtCore.QPointF(-r * 0.3, -r * 0.5), QtCore.QPointF(r * 0.55, 0), QtCore.QPointF(-r * 0.3, r * 0.5)])
        p.end()
    return image


def outside_env():
    """Environment for another program: without the library path of the PyInstaller build (Linux)."""
    env = dict(os.environ)
    if autostart.program():
        env.pop("LD_LIBRARY_PATH", None)
        if original := env.pop("LD_LIBRARY_PATH_ORIG", None):
            env["LD_LIBRARY_PATH"] = original
    return env


def open_outside(path):
    """Open the file `path` with the system's program for it (F-90). Raises OSError."""
    if sys.platform == "linux":  # not openUrl(): it would hand our libraries to the other program
        subprocess.Popen(["xdg-open", str(path)], env=outside_env(), start_new_session=True)
    elif not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path))):
        raise OSError("the system did not open it")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def step_images(folder):
    """001.png, 002.png ... of a Steps folder, without the edited versions."""
    return sorted(p for p in folder.glob("*.png") if p.stem.isdigit())


def move_to_trash(path):
    """F-72: move a file or folder to the system trash; None, or Qt's error text (e.g. no trash
    on a network drive or USB stick)."""
    f = QtCore.QFile(str(path))
    return None if f.moveToTrash() else f.errorString()


def latest_captures(folder, n=STRIP_SIZE):
    """The newest `n` captures in `folder` (all for None), newest first: image files and Steps
    folders named by screenshot. Names start with the time stamp, so name order is time order."""
    try:
        entries = [p for p in folder.iterdir()
                   if CAPTURE_NAME.fullmatch(p.name) and p.is_dir() == p.name.split("_")[2].startswith("steps")]
    except OSError:
        return []
    return sorted(entries, key=lambda p: p.name, reverse=True)[:n]


def write_image(image, path):
    """Write `image` as JPG (suffix .jpg/.jpeg) or PNG. QSaveFile replaces an existing file
    only when the new one is complete, so a failed save never destroys the older version."""
    jpg = path.suffix.lower() in (".jpg", ".jpeg")
    f = QtCore.QSaveFile(str(path))
    if not f.open(QtCore.QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(f"could not write {path}: {f.errorString()}")
    if not image.save(f, "JPG" if jpg else "PNG", 90 if jpg else -1):
        f.cancelWriting()
        raise OSError(f"could not encode {path.name}")
    if not f.commit():
        raise OSError(f"could not write {path}: {f.errorString()}")


def enlarged(image):
    """Twice the size for Tesseract, see Editor.ocr_image."""
    return image.scaled(image.size() * 2, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def clipboard_image():
    """F-78: (image, None) from the clipboard, or (None, user-readable reason). Copied files
    come first: file managers may add a picture of the file's icon. Transparent areas turn white."""
    clipboard = QtGui.QGuiApplication.clipboard()
    files = [u.toLocalFile() for u in clipboard.mimeData().urls() if u.isLocalFile()]
    if files:
        reader = QtGui.QImageReader(files[0])  # shortcut: only the first copied file, loop if users copy several
        reader.setDecideFormatFromContent(True)
        reader.setAutoTransform(True)  # photos: apply the rotation stored in the file
        image = reader.read()
        if image.isNull():
            log.info("editor: %s is not a readable image: %s", files[0], reader.errorString())
            return None, f"{Path(files[0]).name} is not an image that can be opened"
    else:
        image = clipboard.image()
        if image.isNull():
            return None, "There is no image in the clipboard"
    image.setDevicePixelRatio(1)
    flat = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
    flat.fill(Qt.GlobalColor.white)
    p = QtGui.QPainter(flat)
    p.drawImage(0, 0, image)
    p.end()
    return flat, None


def pixelate(image, rect, block=BLOCK):
    """Coarse pixelation of the part `rect` (QRect, image pixels) of `image` (F-21): each block
    becomes one average colour. For looks only: text can sometimes be reconstructed from the
    blocks, Redact (F-76) is for confidential content. Returns the pixelated part and the rect
    it covers (`rect` cut to the image)."""
    rect = rect.intersected(image.rect())
    if rect.isEmpty():
        return QtGui.QImage(), rect
    small = image.copy(rect).scaled(math.ceil(rect.width() / block), math.ceil(rect.height() / block),
                                    Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    big = small.scaled(small.width() * block, small.height() * block,
                       Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    return big.copy(0, 0, rect.width(), rect.height()), rect


def tesseract():
    """F-71: the version of the bundled Tesseract, or None if it cannot be loaded (logged).
    The editor calls this once; tests replace it."""
    try:
        found = ocr.version()
    except Exception:
        log.exception("editor: the bundled Tesseract cannot be loaded, Copy text is disabled")
        return None
    log.info("editor: Tesseract %s (bundled), %s from %s", found, ocr.LANGS, ocr.TESSDATA)
    return found


def ocr_text(raw):
    """F-70: Tesseract's output without the empty lines at the start and the end (it ends with a form feed)."""
    lines = raw.splitlines()
    filled = [i for i, line in enumerate(lines) if line.strip()]
    return "\n".join(lines[filled[0]:filled[-1] + 1]) if filled else ""


class Command(QtGui.QUndoCommand):
    """One undo step (F-23): `do` and `undo` are callables."""

    def __init__(self, text, do, undo):
        super().__init__(text)
        self.do, self.undo_ = do, undo

    def redo(self):
        self.do()

    def undo(self):
        self.undo_()


# Every annotation has `kind` and `state()` / `set_state()`; the state ends with colour and size.

class Shape(QtWidgets.QGraphicsItem):
    """Frame, arrow, blur, redact (or the crop outline while dragging) from p1 to p2 in item
    coordinates. Selected, it shows a handle at both points; dragging one resizes (F-22)."""

    def __init__(self, editor, kind, p1, p2, colour=None, size=None):
        super().__init__()
        self.editor, self.kind, self.p1, self.p2, self.colour, self.size = editor, kind, p1, p2, colour, size
        self.handle = None
        self.setFlags(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        # frames and arrows stay visible over a blur; a blur shows blocks of the capture itself, so
        # over a redacted area it would uncover them (F-76)
        self.setZValue({"blur": 0, "redact": 0.5}.get(kind, 1))

    def state(self):
        return (self.pos(), QtCore.QPointF(self.p1), QtCore.QPointF(self.p2), self.colour, self.size)

    def set_state(self, state):
        self.prepareGeometryChange()
        pos, self.p1, self.p2, self.colour, self.size = state
        self.setPos(pos)
        self.update()

    def set_point(self, i, point):
        self.prepareGeometryChange()
        if i:
            self.p2 = point
        else:
            self.p1 = point
        self.update()

    def rect(self):
        return QtCore.QRectF(self.p1, self.p2).normalized()

    def pixels(self):
        """The whole image pixels a blur or redact covers."""
        return self.mapRectToScene(self.rect()).toAlignedRect()

    def boundingRect(self):
        pad = self.editor.handle_r * 2 + (self.size or 1) * 3 + 8
        return self.rect().adjusted(-pad, -pad, pad, pad)

    def shape(self):
        path = QtGui.QPainterPath()
        if self.kind == "arrow":
            path.moveTo(self.p1)
            path.lineTo(self.p2)
        else:
            path.addRect(self.rect())
        if self.kind not in AREAS:  # frame and arrow are hit on their line only, with some tolerance
            stroker = QtGui.QPainterPathStroker()
            stroker.setWidth((self.size or 1) + 2 * self.editor.handle_r)
            path = stroker.createStroke(path)
        if self.isSelected():
            r = self.editor.handle_r * 1.5
            for p in (self.p1, self.p2):
                path.addEllipse(p, r, r)
        return path

    def paint(self, p, _option, _widget=None):
        if self.kind == "blur":
            part, rect = pixelate(self.editor.image, self.pixels())
            if not part.isNull():
                p.drawImage(self.mapRectFromScene(QtCore.QRectF(rect)), part)
        elif self.kind == "redact":
            p.fillRect(self.mapRectFromScene(QtCore.QRectF(self.pixels())), Qt.GlobalColor.black)
        elif self.kind == "crop":
            p.setPen(QtGui.QPen(Qt.GlobalColor.white, 0))
            p.drawRect(self.rect())
            p.setPen(QtGui.QPen(Qt.GlobalColor.black, 0, Qt.PenStyle.DashLine))
            p.drawRect(self.rect())
        else:
            colour = QtGui.QColor(self.colour)
            p.setPen(QtGui.QPen(colour, self.size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                                Qt.PenJoinStyle.MiterJoin))
            if self.kind == "frame":
                p.drawRect(self.rect())
            else:
                self.paint_arrow(p, colour)
        if self.isSelected():
            if self.kind in AREAS:
                p.setPen(QtGui.QPen(Qt.GlobalColor.black if self.kind == "blur" else Qt.GlobalColor.white, 0,
                                    Qt.PenStyle.DashLine))
                p.drawRect(self.rect())
            p.setPen(QtGui.QPen(Qt.GlobalColor.black, 0))
            p.setBrush(Qt.GlobalColor.white)
            for point in (self.p1, self.p2):
                p.drawEllipse(point, self.editor.handle_r, self.editor.handle_r)

    def paint_arrow(self, p, colour):
        line = QtCore.QLineF(self.p1, self.p2)
        if line.length() == 0:
            return
        head = min(self.size * 3 + 8, line.length())
        unit = line.unitVector()
        d = QtCore.QPointF(unit.dx(), unit.dy())
        n = QtCore.QPointF(-d.y(), d.x()) * head / 2
        base = self.p2 - d * head
        p.drawLine(QtCore.QLineF(self.p1, base))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawPolygon(QtGui.QPolygonF([self.p2, base + n, base - n]))

    def itemChange(self, change, value):
        if change == QtWidgets.QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            return QtCore.QPointF(round(value.x()), round(value.y()))  # whole pixels: blur blocks stay exact
        return super().itemChange(change, value)

    def mousePressEvent(self, e):
        if self.isSelected() and e.button() == Qt.MouseButton.LeftButton:
            for i, point in enumerate((self.p1, self.p2)):
                if QtCore.QLineF(point, e.pos()).length() <= self.editor.handle_r * 1.5:
                    self.handle = i
                    e.accept()
                    return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.handle is None:
            super().mouseMoveEvent(e)
        else:
            self.set_point(self.handle, self.mapFromScene(self.editor.clamp(e.scenePos())))

    def mouseReleaseEvent(self, e):
        self.handle = None
        super().mouseReleaseEvent(e)


class Number(QtWidgets.QGraphicsItem):
    """Numbered marker (F-20): a filled circle with the number, centred on its position."""
    kind = "number"

    def __init__(self, n, pos, colour, size):
        super().__init__()
        self.n, self.colour, self.size = n, colour, size
        self.setPos(pos)
        self.setFlags(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(1)

    def state(self):
        return (self.pos(), self.n, self.colour, self.size)

    def set_state(self, state):
        self.prepareGeometryChange()
        pos, self.n, self.colour, self.size = state
        self.setPos(pos)
        self.update()

    def boundingRect(self):
        r = self.size * 0.85 + 2
        return QtCore.QRectF(-r, -r, 2 * r, 2 * r)

    def paint(self, p, _option, _widget=None):
        r = self.size * 0.85
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtGui.QPen(Qt.GlobalColor.black if self.colour == "#ffffff" else Qt.GlobalColor.white, 2))
        p.setBrush(QtGui.QColor(self.colour))
        p.drawEllipse(QtCore.QPointF(0, 0), r, r)
        font = p.font()
        font.setBold(True)
        font.setPixelSize(self.size)
        p.setFont(font)
        p.setPen(Qt.GlobalColor.black if self.colour in LIGHT else Qt.GlobalColor.white)
        p.drawText(QtCore.QRectF(-r, -r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, str(self.n))
        if self.isSelected():
            p.setPen(QtGui.QPen(Qt.GlobalColor.black, 0, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(self.boundingRect())


class Text(QtWidgets.QGraphicsTextItem):
    """Caption (F-20). Double-click edits it again; editing ends when it loses the focus."""
    kind = "text"

    def __init__(self, editor, pos, colour, size, text=""):
        super().__init__(text)
        self.editor, self.colour, self.size = editor, colour, size
        self.new = True  # not on the undo stack yet
        self.before = None  # state when editing started; None while not editing
        self.setPos(pos)
        self.setFlags(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(1)
        self.apply()

    def apply(self):
        self.setDefaultTextColor(QtGui.QColor(self.colour))
        font = self.font()
        font.setBold(True)
        font.setPixelSize(self.size)
        self.setFont(font)

    def state(self):
        return (self.pos(), self.toPlainText(), self.colour, self.size)

    def set_state(self, state):
        pos, text, self.colour, self.size = state
        self.setPos(pos)
        if text != self.toPlainText():
            self.setPlainText(text)
        self.apply()

    def edit(self):
        self.before = self.state()
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        self.setFocus()

    def finish(self):
        if self.before is None:
            return
        before, self.before = self.before, None
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        cursor = self.textCursor()
        cursor.clearSelection()
        self.setTextCursor(cursor)
        self.editor.text_done(self, before)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        if e.reason() != Qt.FocusReason.ActiveWindowFocusReason:  # switching windows keeps editing
            self.finish()

    def mouseDoubleClickEvent(self, e):
        if self.before is None:
            self.edit()
        super().mouseDoubleClickEvent(e)


class View(QtWidgets.QGraphicsView):
    """Shows the scene fitted into the window; turns drags and clicks into annotations."""

    def __init__(self, editor):
        super().__init__(editor.scene)
        self.editor = editor
        self.temp = None    # shape being dragged out
        self.before = None  # states of the selected items when a move or resize started
        self.pan = None     # last point of a middle button drag (F-61)
        self.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        self.setBackgroundBrush(QtGui.QColor(90, 90, 90))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.editor.zoom is None:  # F-61: a zoom stays as it is
            self.editor.fit()

    def wheelEvent(self, e):
        """F-61: Ctrl zooms at the pointer, Shift scrolls sideways, the plain wheel scrolls."""
        mods = e.modifiers()
        delta = e.angleDelta().y() or e.angleDelta().x()  # some platforms turn Shift+wheel into x
        if mods & Qt.KeyboardModifier.ControlModifier:
            self.editor.zoom_by(ZOOM_STEP ** (e.angleDelta().y() / 120), e.position().toPoint())
        elif mods & Qt.KeyboardModifier.ShiftModifier:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - delta * bar.singleStep() * QtWidgets.QApplication.wheelScrollLines() // 120)
        else:
            super().wheelEvent(e)
            return
        e.accept()

    def keyPressEvent(self, e):
        """F-63, F-64: Home/End page to the first/last image, Ctrl+Left/Right page, Left/Right open
        the neighbouring capture of the strip, Down moves the focus to the strip. The arrows never
        scroll. While a caption is edited all these keys only move its text cursor."""
        ed, key = self.editor, e.key()
        editing = self.scene().focusItem() is not None
        if key in ARROWS:
            if editing:  # to the caption only: the scroll area would scroll if the cursor cannot move
                QtWidgets.QApplication.sendEvent(self.scene(), e)
            else:
                mods = e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier  # macOS marks arrows as keypad keys
                step = ARROWS[key]
                if key == Qt.Key.Key_Down and mods == Qt.KeyboardModifier.NoModifier:
                    ed.strip.setFocus()
                elif step and mods == Qt.KeyboardModifier.ControlModifier:
                    ed.go(step)
                elif step and mods == Qt.KeyboardModifier.NoModifier:
                    ed.open_neighbour(step)
            e.accept()
            return
        if key in (Qt.Key.Key_Home, Qt.Key.Key_End) and not editing:
            ed.go_to(0 if key == Qt.Key.Key_Home else len(ed.pages) - 1)
            return
        super().keyPressEvent(e)

    def drawForeground(self, p, rect):
        path = QtGui.QPainterPath()  # grey out everything outside the crop
        path.addRect(rect)
        path.addRect(self.editor.crop)
        p.fillPath(path, self.backgroundBrush())

    def mousePressEvent(self, e):
        ed = self.editor
        if e.button() == Qt.MouseButton.MiddleButton:  # F-61: pan; the left button stays with the tools
            self.pan, self.cursor_before = e.position().toPoint(), self.viewport().cursor()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if ed.background is None:  # no image (F-60): nothing to draw on
            return
        tool = ed.tool
        hit = self.itemAt(e.position().toPoint())
        on_annotation = hit is not None and hit is not ed.background
        if e.button() == Qt.MouseButton.LeftButton and tool != "select" and (tool == "crop" or not on_annotation):
            ed.commit()
            self.scene().clearSelection()
            pos = ed.clamp(self.mapToScene(e.position().toPoint()))
            pos = QtCore.QPointF(round(pos.x()), round(pos.y()))
            style = ed.styles.get(tool, {})
            if tool == "number":
                item = Number(ed.next_number(), pos, style["colour"], style["size"])
                ed.add_items("Number", [item])
                item.setSelected(True)
            elif tool == "text":
                item = Text(ed, pos, style["colour"], style["size"])
                self.scene().addItem(item)
                item.setSelected(True)
                item.edit()
            else:
                self.temp = Shape(ed, tool, pos, pos, style.get("colour"), style.get("size"))
                self.scene().addItem(self.temp)
            return
        super().mousePressEvent(e)
        self.before = {i: i.state() for i in self.scene().selectedItems()}

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and is_video(self.editor.path):
            self.editor.play()
        else:
            super().mouseDoubleClickEvent(e)

    def mouseMoveEvent(self, e):
        if self.pan is not None:
            pos = e.position().toPoint()
            d, self.pan = pos - self.pan, pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - d.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - d.y())
        elif self.temp is None:
            super().mouseMoveEvent(e)
        else:
            self.temp.set_point(1, self.editor.clamp(self.mapToScene(e.position().toPoint())))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.MiddleButton:
            if self.pan is not None:
                self.pan = None
                self.viewport().setCursor(self.cursor_before)
            return
        if self.temp is None:
            super().mouseReleaseEvent(e)
            if self.before:
                self.editor.push_change("Move", self.before)
            self.before = None
            return
        self.mouseMoveEvent(e)  # the release point is the final corner
        shape, self.temp = self.temp, None
        self.scene().removeItem(shape)
        r = shape.rect()
        if (QtCore.QLineF(shape.p1, shape.p2).length() < 4 if shape.kind == "arrow"
                else r.width() < 4 or r.height() < 4):
            return  # a click, not a drag
        if shape.kind == "crop":
            self.editor.crop_to(r)
        else:
            self.editor.add_items(shape.kind.capitalize(), [shape])
            shape.setSelected(True)


class Strip(QtWidgets.QListWidget):
    """F-84: an entry can be dragged into another program, always as a copy of its files."""

    def __init__(self, files):
        super().__init__()
        self.files = files  # entry path -> files to hand over

    def startDrag(self, _actions):
        item = self.currentItem()
        data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(data, str):
            return  # a triangle (F-69)
        icon = item.icon().pixmap(self.iconSize())  # before files(): its message may let the strip be rebuilt
        files = self.files(Path(data))
        if not files:
            return
        mime = QtCore.QMimeData()
        mime.setUrls([QtCore.QUrl.fromLocalFile(str(f)) for f in files])
        drag = QtGui.QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(icon)
        result = drag.exec(Qt.DropAction.CopyAction)  # copy only: a move would take the capture out of the folder
        log.info("editor: dragged %s: %s", ", ".join(f.name for f in files), result.name)


class Editor(QtWidgets.QMainWindow):
    """The one editor window (F-05). Shows one entry at a time: a capture, or a Steps recording
    whose images the user pages through (F-17). Signal `problem` carries user-readable errors."""
    problem = QtCore.Signal(str)

    def __init__(self, settings, settings_path, out):
        super().__init__()
        self.settings, self.settings_path, self.out = settings, settings_path, out  # settings: F-65 shows the hotkeys
        self.styles = settings["editor"]  # remembered styles and always_on_top, stored on change
        self.stack = QtGui.QUndoStack(self)
        self.scene = QtWidgets.QGraphicsScene(self)
        self.image = QtGui.QImage()
        self.crop = QtCore.QRectF()
        self.background = None
        self.handle_r = 5.0
        self.entry = None     # capture file or Steps folder shown
        self.pages = []       # image paths of the entry; [None] for a capture that could not be saved
        self.page = 0
        self.fallback = None  # pixmap of a capture that could not be saved
        self.path = None      # original of the image shown
        self.flat = False     # F-80: the image shown is an edited version, older annotations are part of it
        self.warned = False   # a failed silent save was reported for this image
        self.thumbs = {}
        self.clicked = None   # strip entry of the last click, for the double-click (F-90)
        self.captures = []   # all captures of the folder as listed for the strip, newest first
        self.strip_page = 0   # F-69: page of the strip, 0 = newest
        self.tool = "select"
        self.zoom = None      # F-61: scale of the view; None while the image is fitted
        self.strip_wheel = 0  # Ctrl+wheel over the strip not yet turned into a size step (F-62)
        self.view = View(self)
        self.tesseract = tesseract()  # F-71: checked once
        self.ocr = None       # running recognition: (QProcess, temporary PNG, report, found); the result goes to PNG.txt

        bar = self.addToolBar("Tools")
        bar.setMovable(False)
        self.play_action = self.add_action(bar, "Play", self.play, "P")  # F-90: visible for a video only
        group =QtGui.QActionGroup(self)
        self.tool_actions = {}
        for name, label, key in TOOLS:
            act = group.addAction(label)
            act.setCheckable(True)
            act.setShortcut(key)
            act.setToolTip(f"{label} ({key})")
            act.triggered.connect(lambda _=False, n=name: self.set_tool(n))
            bar.addAction(act)
            self.tool_actions[name] = act
            if name == "redact":
                self.suggest_action = self.add_action(
                    bar, "Suggest redactions", self.suggest_redactions, "Shift+X",
                    None if self.tesseract else "Text recognition is not available, details in the log")
                self.suggest_action.setEnabled(self.tesseract is not None)
        self.reset_crop_action = self.add_action(bar, "Reset crop", self.reset_crop)
        self.reset_crop_action.setEnabled(False)
        self.colour_box = QtWidgets.QComboBox()
        self.colour_box.setToolTip("Colour")
        for colour in PALETTE:
            swatch = QtGui.QPixmap(16, 16)
            swatch.fill(QtGui.QColor(colour))
            self.colour_box.addItem(QtGui.QIcon(swatch), "")
        self.colour_box.activated.connect(lambda i: self.style_changed(colour=PALETTE[i]))
        self.size_box = QtWidgets.QComboBox()
        self.size_box.setToolTip("Line width or font size")
        self.size_box.addItems(["", "", ""])
        self.size_box.activated.connect(lambda i: self.style_changed(size=i))
        bar.addWidget(self.colour_box)
        bar.addWidget(self.size_box)
        bar.addSeparator()
        undo = self.stack.createUndoAction(self, "Undo")
        undo.setShortcuts(QtGui.QKeySequence.StandardKey.Undo)
        redo = self.stack.createRedoAction(self, "Redo")
        redo.setShortcuts(QtGui.QKeySequence.StandardKey.Redo)
        for act, label in ((undo, "Undo"), (redo, "Redo")):  # F-68: the text changes with the stack, the tooltip stays
            act.setToolTip(f"{label} ({act.shortcut().toString(QtGui.QKeySequence.SequenceFormat.NativeText)})")
        bar.addActions([undo, redo])
        delete = self.add_action(bar, "Delete", self.delete_or_trash, QtGui.QKeySequence.StandardKey.Delete)
        delete.setAutoRepeat(False)  # F-81: a held key must not empty the folder
        bar.addSeparator()
        self.add_action(bar, "Copy", self.copy, QtGui.QKeySequence.StandardKey.Copy)
        self.add_action(bar, "Paste", self.paste, QtGui.QKeySequence.StandardKey.Paste)
        self.ocr_action = self.add_action(bar, "Copy text", self.copy_text, QtGui.QKeySequence("Ctrl+T"),
                                          None if self.tesseract else "Text recognition is not available, details in the log")
        self.ocr_action.setEnabled(self.tesseract is not None)
        self.save_action = self.add_action(bar, "Save", self.save_clicked, QtGui.QKeySequence.StandardKey.Save)
        self.save_action.setEnabled(False)
        self.stack.cleanChanged.connect(self.save_action.setDisabled)
        self.add_action(bar, "Save as", self.save_as, QtGui.QKeySequence("Ctrl+Shift+S"))
        bar.addSeparator()
        self.prev_action = self.add_action(bar, "< Prev", lambda: self.go(-1), Qt.Key.Key_PageUp, "Previous image")
        self.page_label = QtWidgets.QLabel()
        self.page_label_action = bar.addWidget(self.page_label)
        self.next_action = self.add_action(bar, "Next >", lambda: self.go(1), Qt.Key.Key_PageDown, "Next image")
        bar.addSeparator()
        self.top_action = self.add_action(bar, "Always on top", self.set_on_top)
        self.top_action.setCheckable(True)
        self.top_action.setChecked(self.styles["always_on_top"])
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.styles["always_on_top"])
        self.add_action(bar, "?", self.show_help, Qt.Key.Key_F1, "Key help")
        # F-68: icons only; the texts stay as accessible names
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        bar.setIconSize(QtCore.QSize(24, 24))
        for act in bar.actions():
            if act.text() in ICONS:
                act.setIcon(toolbar_icon(act.text(), self.palette()))
        # window-wide keys without a button; one action per key, two for the same key would be ambiguous
        zoom_in = {QtGui.QKeySequence(k).toString(): QtGui.QKeySequence(k) for k in [
            *QtGui.QKeySequence.keyBindings(QtGui.QKeySequence.StandardKey.ZoomIn), "Ctrl++", "Ctrl+="]}
        zoom_out = {QtGui.QKeySequence(k).toString(): QtGui.QKeySequence(k) for k in [
            *QtGui.QKeySequence.keyBindings(QtGui.QKeySequence.StandardKey.ZoomOut), "Ctrl+-"]}
        for keys, slot in ((QtGui.QKeySequence(Qt.Key.Key_Escape), self.escape),
                           (QtGui.QKeySequence(Qt.Key.Key_Backspace), self.delete),  # F-81: annotations only
                           (QtGui.QKeySequence(Qt.Key.Key_F6), self.toggle_focus),
                           (list(zoom_in.values()), lambda: self.zoom_key(1)),
                           (list(zoom_out.values()), lambda: self.zoom_key(-1)),
                           (QtGui.QKeySequence("Ctrl+0"), lambda: self.set_zoom(0)),
                           (QtGui.QKeySequence("Ctrl+1"), lambda: self.set_zoom(1))):
            act = QtGui.QAction(self)
            act.setShortcuts(keys if isinstance(keys, list) else [keys])
            act.triggered.connect(slot)
            self.addAction(act)

        self.strip = Strip(self.drag_files)
        self.strip.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.strip.setFlow(QtWidgets.QListView.Flow.LeftToRight)
        self.strip.setWrapping(False)
        self.strip.setMovement(QtWidgets.QListView.Movement.Static)
        self.strip.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragOnly)  # F-84; after setMovement, which turns it off
        self.strip.viewport().installEventFilter(self)  # Ctrl+wheel changes the size (F-62)
        self.strip.itemClicked.connect(self.item_clicked)
        # F-29: not itemActivated, which fires on a single or double click depending on the platform
        # and not for Enter on macOS; a shortcut on the strip only acts while it has the focus.
        # F-64: Up and Ctrl+Left/Right replace the list's own meaning of these keys, F-69 the space bar's.
        for keys, slot in (((Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space), lambda: self.open_item(self.strip.currentItem())),
                           ((Qt.Key.Key_Up,), lambda: self.view.setFocus()),
                           (("Ctrl+Left",), lambda: self.go(-1)),
                           (("Ctrl+Right",), lambda: self.go(1))):
            act = QtGui.QAction(self.strip)
            act.setShortcuts([QtGui.QKeySequence(k) for k in keys])
            act.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            act.triggered.connect(slot)
            self.strip.addAction(act)
        # F-65: a tool window of the editor stays in front of it; the event filter closes it
        self.help = QtWidgets.QLabel(self, Qt.WindowType.Tool)
        self.help.setWindowTitle("screenshot - keys")
        self.help.setTextFormat(Qt.TextFormat.RichText)
        self.help.setMargin(12)
        self.help.installEventFilter(self)
        self.strip.installEventFilter(self)  # F-69: Left/Right on a triangle page; only now, the filter reads self.help
        central = QtWidgets.QWidget()
        central.setStyleSheet(FOCUS_FRAME)
        box = QtWidgets.QVBoxLayout(central)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.view)
        box.addWidget(self.strip)
        self.setCentralWidget(central)
        self.set_tool("select")
        self.show_paging()
        screen = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(screen.width() * 7 // 10, screen.height() * 7 // 10)  # only once: kept until the program ends (F-28)
        self.fit_strip()

    def add_action(self, bar, label, slot, keys=None, tip=None):
        """A toolbar button; its tooltip is `tip` (default: `label`) with the first key."""
        act = bar.addAction(label)
        act.triggered.connect(lambda: slot(act.isChecked()) if act.isCheckable() else slot())
        if keys is not None:
            keys = keys if isinstance(keys, list) else [keys]
            act.setShortcuts([k if isinstance(k, QtGui.QKeySequence) else QtGui.QKeySequence(k) for k in keys])
            act.setToolTip(f"{tip or label} ({act.shortcut().toString(QtGui.QKeySequence.SequenceFormat.NativeText)})")
        return act

    # --- entries and pages ------------------------------------------------------------------

    def open_capture(self, path, pixmap):
        """Show a capture (F-05): its file `path`, or `pixmap` if it could not be saved (path None)."""
        if self.leave():
            self.show_entry(path, [path], pixmap)
        else:
            self.present()  # it may be hidden for the capture; the unsaved image must stay reachable

    def open_steps(self, folder, final=None):
        """Show a Steps recording as one entry, at its first image (F-17). `final` stands in if no image was saved."""
        images = step_images(folder)
        if not images and final is None:
            log.error("editor: no step images in %s", folder)
            self.problem.emit(f"There are no step images in {folder}.")
            return
        if self.leave():
            self.show_entry(folder, images or [None], final)
        else:
            self.present()

    def open_latest(self):
        """F-60: an open window only comes to the front and keeps its image; otherwise the
        newest capture of the folder (a Steps recording at its first image), or no image.
        Either way the strip returns to page one (F-69)."""
        if self.isVisible():
            if self.strip_page:
                self.strip_page = 0
                self.refresh_strip()
        else:
            latest = latest_captures(self.out, 1)
            log.info("editor: open %s", latest[0] if latest else "without an image, the capture folder is empty")
            if not latest:
                if self.leave():
                    self.show_empty()
            elif latest[0].is_dir():
                self.open_steps(latest[0])
            else:
                self.open_capture(latest[0], None)
        self.present()

    def show_empty(self):
        self.stack.clear()
        self.scene.clear()
        self.entry, self.pages, self.page, self.fallback, self.path = None, [], 0, None, None
        self.image, self.background, self.crop, self.zoom = QtGui.QImage(), None, QtCore.QRectF(), None
        self.reset_crop_action.setEnabled(False)
        self.view.resetTransform()
        self.update_title()
        self.show_paging()
        self.refresh_strip()

    def item_clicked(self, item):
        self.clicked = item.data(Qt.ItemDataRole.UserRole)  # first: open_item() rebuilds the strip
        self.open_item(item)

    def play(self):
        """F-90: the video shown, in the system's program for it."""
        if not is_video(self.path):
            return
        try:
            open_outside(self.path)
            log.info("editor: playing %s", self.path)
            self.statusBar().showMessage(f"Opening {self.path.name}…", 5000)
        except OSError as err:
            log.exception("editor: could not play %s", self.path)
            self.problem.emit(f"Could not open {self.path}: {err}\n\nDetails in the log.")

    def open_item(self, item):
        """A strip entry: a capture (its path) or a triangle (its page step, F-69)."""
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, int):
            self.page_strip(data)
        else:
            self.open_entry(Path(data))

    def open_entry(self, path):
        """A click in the strip (F-26) or Enter on its marked entry (F-29). The focus stays where
        it was (F-29, F-64), although present() moves it into the image (F-66)."""
        if path == self.entry:
            return
        focus = self.focusWidget()
        if path.is_dir():
            self.open_steps(path)
        else:
            self.open_capture(path, None)
        if focus is not None:
            focus.setFocus()

    def show_entry(self, entry, pages, fallback):
        old = (self.entry, self.pages, self.fallback)
        self.entry, self.pages, self.fallback = entry, pages, fallback
        if not self.show_page(0):
            self.entry, self.pages, self.fallback = old
            return
        self.refresh_strip(follow=True)
        self.present()

    def go(self, step):
        """Page through a Steps recording."""
        self.go_to(self.page + step)

    def go_to(self, i):
        """Show image `i` of the Steps recording; zoom and scroll position stay (F-61)."""
        if not (0 <= i < len(self.pages)) or i == self.page or not self.leave():
            return
        zoom, x, y = self.zoom, self.view.horizontalScrollBar().value(), self.view.verticalScrollBar().value()
        if self.show_page(i) and zoom is not None:
            self.set_zoom(zoom)
            self.view.horizontalScrollBar().setValue(x)
            self.view.verticalScrollBar().setValue(y)

    def show_page(self, i):
        if not self.load(self.pages[i], self.fallback):
            return False
        self.page = i
        self.update_title()
        self.show_paging()
        return True

    def update_title(self):
        """File name, page and zoom (F-61); the zoom only when it is not fitted."""
        if self.background is None:
            self.setWindowTitle("screenshot")
            return
        name = self.entry.name if self.entry else "not saved"
        if len(self.pages) > 1:
            name += f" - {self.page + 1} / {len(self.pages)}"
        zoom = f" – {round(self.zoom * 100)} %" if self.zoom else ""
        self.setWindowTitle(f"screenshot - {name}{zoom}")

    def show_paging(self):
        video = is_video(self.path)  # F-90: it can be played, not edited
        if video:
            self.set_tool("select")
        self.play_action.setVisible(video)
        for name, act in self.tool_actions.items():
            act.setEnabled(not video or name == "select")
        steps = len(self.pages) > 1
        for act in (self.prev_action, self.page_label_action, self.next_action):
            act.setVisible(steps)
        self.prev_action.setEnabled(self.page > 0)
        self.next_action.setEnabled(self.page < len(self.pages) - 1)
        self.page_label.setText(f"{self.page + 1} / {len(self.pages)}")
        # F-66: the frame colour of the image; a recording is the only entry that is a folder
        recording = self.entry is not None and self.entry.is_dir()
        self.view.setProperty("steps", "" if not recording else "end" if self.page in (0, len(self.pages) - 1) else "mid")
        self.view.style().unpolish(self.view)  # Qt applies a changed property only after a new polish
        self.view.style().polish(self.view)
        # polish does not repaint, and a new image repaints only the viewport inside the frame
        self.view.update()

    def load(self, path, pixmap=None):
        """Show the capture `path` or `pixmap`. A capture with an edited version opens as the original
        with its annotations on top, still editable (F-80); without usable annotations it opens as
        the edited version, with them as part of the image."""
        items, crop, flat, hint = [], None, False, None
        if path is None:
            image = pixmap.toImage()
            source = "unsaved capture"
        else:
            source = source_path(path)
            if source != path:
                try:
                    items, crop = self.read_annotations(path)
                    source = path
                except FileNotFoundError:  # edited before 1.10.0
                    flat = True
                except (OSError, ValueError, KeyError, TypeError, OverflowError) as err:
                    log.warning("editor: annotations in %s not usable: %r", annotations_path(path), err)
                    flat, hint = True, "The earlier annotations are part of the image now, details in the log"
            image = read_image(source)
            if image.isNull():
                log.error("editor: could not read %s", source)
                self.problem.emit(f"Could not open {source}.")
                return False
        image.setDevicePixelRatio(1)  # scene units are image pixels
        self.stack.clear()
        self.scene.clear()
        self.path, self.image, self.flat, self.warned = path, image, flat, False
        self.handle_r = max(5.0, max(image.width(), image.height()) / 200)  # about 6 to 8 screen pixels when fitted
        self.background = self.scene.addPixmap(QtGui.QPixmap.fromImage(image))
        self.background.setZValue(-1)
        self.put(items, True)  # not an undo step: undoing everything leads back to the saved state
        self.set_crop(QtCore.QRectF(crop or image.rect()))
        log.info("editor: opened %s (%dx%d), %d annotations", source, image.width(), image.height(), len(items))
        if hint:
            self.statusBar().showMessage(hint, 5000)
        return True

    def read_annotations(self, path):
        """F-80: the items and the crop saved for the capture `path`. Raises OSError, ValueError, KeyError, TypeError or OverflowError if they are missing,
        broken or belong to another version of the edited image."""
        data = json.loads(annotations_path(path).read_text(encoding="utf-8"))
        if data["version"] != 1:
            raise ValueError(f"unknown version {data['version']!r}")
        if data["image_sha256"] != digest(edited_path(path)):
            raise ValueError("the edited image was changed afterwards")
        crop = QtCore.QRect(*data["crop"])
        # an unreadable original has no size, so it is refused here too
        if crop.isEmpty() or not QtCore.QRect(QtCore.QPoint(), QtGui.QImageReader(str(path)).size()).contains(crop):
            raise ValueError(f"crop {data['crop']} is outside the capture")

        def point(value):
            x, y = value
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError(f"bad position {value}")
            return QtCore.QPointF(x, y)

        items = []
        for d in data["items"]:
            kind = d["kind"]
            if kind in AREAS:
                items.append(Shape(self, kind, point(d["from"]), point(d["to"])))
                continue
            colour, size = d["colour"], d["size"]
            if kind not in SIZES or not QtGui.QColor.isValidColorName(colour) or type(size) is not int or not 0 < size < 1000:
                raise ValueError(f"bad annotation {d}")
            if kind == "text":
                item = Text(self, point(d["at"]), colour, size, d["text"])
                item.new = False
            elif kind == "number":
                item = Number(int(d["number"]), point(d["at"]), colour, size)
            else:
                item = Shape(self, kind, point(d["from"]), point(d["to"]), colour, size)
            items.append(item)
        return items, crop

    def write_annotations(self):
        """F-80: store the items and the crop next to the edited image just written. Raises OSError.
        An interrupted write leaves a file that read_annotations refuses."""
        def xy(p):
            return [p.x(), p.y()]

        items = []
        for i in self.scene.items(Qt.SortOrder.AscendingOrder):  # the lowest first, so that the order stays
            if i is self.background or i.kind not in (*SIZES, *AREAS):
                continue
            d = {"kind": i.kind}
            if isinstance(i, Shape):
                d |= {"from": xy(i.mapToScene(i.p1)), "to": xy(i.mapToScene(i.p2))}
            else:
                d |= {"at": xy(i.pos())} | ({"number": i.n} if isinstance(i, Number) else {"text": i.toPlainText()})
            if i.kind in SIZES:
                d |= {"colour": i.colour, "size": i.size}
            items.append(d)
        data = {"version": 1, "image_sha256": digest(edited_path(self.path)),
                "crop": list(self.crop.toAlignedRect().getRect()), "items": items}
        annotations_path(self.path).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    def present(self):
        """Show the window in front with the focus in the image (F-66); size and position stay as
        they are (F-28)."""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        self.view.setFocus()

    def fit(self):
        """Fit the image into the window; small images stay at 100 %. This "fitted" state is the
        smallest zoom (F-61)."""
        self.zoom = None
        if self.crop.isEmpty():
            return
        self.view.setSceneRect(self.crop)
        self.view.fitInView(self.crop, Qt.AspectRatioMode.KeepAspectRatio)
        if self.view.transform().m11() > 1:
            self.view.resetTransform()

    def fitted_scale(self):
        # the viewport without scroll bars, with fitInView's margin of 2 pixels
        size = self.view.maximumViewportSize() - QtCore.QSize(4, 4)
        return min(1.0, size.width() / self.crop.width(), size.height() / self.crop.height())

    def set_zoom(self, scale, pos=None):
        """F-61: show the image at `scale`, from fitted (anything at or below it) to 800 %.
        `pos` (view point) stays over the same image point; otherwise the view centre does."""
        if self.crop.isEmpty():
            return
        if scale <= self.fitted_scale() * 1.001:
            self.fit()
        else:
            anchor = self.view.mapToScene(pos) if pos is not None else None
            self.zoom = min(scale, MAX_ZOOM)
            self.view.setTransform(QtGui.QTransform.fromScale(self.zoom, self.zoom))
            if anchor is not None:
                d = self.view.mapFromScene(anchor) - pos
                self.view.horizontalScrollBar().setValue(self.view.horizontalScrollBar().value() + d.x())
                self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().value() + d.y())
        self.update_title()

    def zoom_by(self, factor, pos=None):
        if not self.crop.isEmpty():
            self.set_zoom((self.zoom or self.view.transform().m11()) * factor, pos)

    def zoom_key(self, step):
        """Ctrl++ / Ctrl+-: the strip size while the strip has the focus (F-62), else the zoom (F-61)."""
        if self.strip.hasFocus():
            self.strip_step(step)
        else:
            self.zoom_by(ZOOM_STEP ** step)

    # --- keyboard (F-63) --------------------------------------------------------------------

    def escape(self):
        """F-67, the first that applies, in the image and in the strip: close the key help (F-65),
        end editing a caption, back to the Select tool, close the window as its close button does."""
        if self.help.isVisible():  # the help window may not have got the focus
            self.help.close()
        elif any(isinstance(i, Text) and i.before is not None for i in self.scene.items()):
            self.commit()
        elif self.tool != "select":
            self.set_tool("select")
        else:
            self.close()  # closeEvent saves silently (F-36); the program stays in the tray

    def toggle_focus(self):
        (self.view if self.strip.hasFocus() else self.strip).setFocus()

    def open_neighbour(self, step):
        """F-64: open the capture before (-1) or after (+1) the one shown in the strip's order, as
        a click would (F-36); across the strip's pages, the strip follows (F-69). An image not in
        the folder (unsaved capture, no image, another capture folder) counts as standing before
        the first capture: Right opens the newest."""
        i = (self.captures.index(self.entry) if self.entry in self.captures else -1) + step
        if 0 <= i < len(self.captures):
            self.open_entry(self.captures[i])

    def show_help(self):
        """F-65: the editor keys and the global shortcuts as currently set; F1, Esc or a click closes it."""
        if self.help.isVisible():
            self.help.close()
            return
        native = QtGui.QKeySequence.SequenceFormat.NativeText
        rows = [("Tools", None), *((key, f"{label} tool") for _, label, key in TOOLS), ("Keys", None)]
        rows += [(" / ".join(QtGui.QKeySequence(k).toString(native) for k in keys), text) for keys, text in HELP_KEYS]
        # the hotkeys as stored: on macOS their Ctrl is the Control key, which Qt's native text would show as Cmd
        rows += [("Global shortcuts", None), *((self.settings["hotkeys"][m], label) for m, label in LABELS.items())]
        self.help.setText("<table cellspacing='4'>" + "".join(
            f"<tr><td colspan='2'><br><b>{html.escape(k)}</b></td></tr>" if t is None
            else f"<tr><td>{html.escape(k)}&nbsp;&nbsp;</td><td>{html.escape(t)}</td></tr>" for k, t in rows) + "</table>")
        self.help.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.styles["always_on_top"])  # F-27: above the editor
        self.help.adjustSize()
        self.help.move(self.geometry().center() - self.help.rect().center())
        self.help.show()
        self.help.raise_()
        self.help.activateWindow()

    def hideEvent(self, e):
        self.help.close()  # F-06: never left behind in front of a capture
        super().hideEvent(e)

    # --- strip (F-26) -----------------------------------------------------------------------

    def refresh_strip(self, follow=False):
        """List the folder and show the strip's page (F-69): a triangle for newer captures first,
        one for older ones last. `follow`: the page with the entry shown, page one if it is not
        in the folder."""
        self.strip.clear()
        self.captures = latest_captures(self.out, None)
        if follow:
            self.strip_page = self.captures.index(self.entry) // STRIP_SIZE if self.entry in self.captures else 0
        self.strip_page = min(self.strip_page, max(0, len(self.captures) - 1) // STRIP_SIZE)
        start = self.strip_page * STRIP_SIZE
        if start:
            self.add_triangle(-1, "Newer captures")
        thumbs = {}
        for path in self.captures[start:start + STRIP_SIZE]:
            icon = self.thumb(path, thumbs)
            label = path.name[11:19].replace("-", ":") + " " + path.stem[20:]
            item = QtWidgets.QListWidgetItem(icon, label)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(path.name)
            self.strip.addItem(item)
            if path == self.entry:
                self.strip.setCurrentItem(item)
        if start + STRIP_SIZE < len(self.captures):
            self.add_triangle(1, "Older captures")
        self.thumbs = thumbs  # keep only what is still shown

    def add_triangle(self, step, name):
        """F-69: a strip entry that pages by `step`; it has no label, its name is the tooltip."""
        item = QtWidgets.QListWidgetItem(toolbar_icon(name, self.palette(), self.strip.iconSize()), "")
        item.setData(Qt.ItemDataRole.UserRole, step)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, name)
        item.setToolTip(name)
        self.strip.addItem(item)

    def page_strip(self, step, arrow=False):
        """F-69: show the next older (+1) or newer (-1) page; the image shown stays. After an
        arrow key on a triangle the mark is on the first capture of the new page (going back:
        the last), so a held key runs through the pages. Otherwise (Enter, space, click) it stays
        on the triangle of the same direction, or without one on the last capture (going back:
        the first). The strip is scrolled to the marked end."""
        self.strip_page += step
        self.refresh_strip()
        rows = [r for r in range(self.strip.count()) if isinstance(self.strip.item(r).data(Qt.ItemDataRole.UserRole), str)]
        if rows:
            start = (step > 0) == arrow  # the mark is at the start of the page
            self.strip.setCurrentRow((rows[0] if arrow else 0) if start else (rows[-1] if arrow else self.strip.count() - 1))
            self.strip.doItemsLayout()  # the list lays out later; the scroll range must be the new one now
            bar = self.strip.horizontalScrollBar()
            bar.setValue(bar.minimum() if start else bar.maximum())
        log.info("editor: strip page %d of %d", self.strip_page + 1, max(1, math.ceil(len(self.captures) / STRIP_SIZE)))

    def drag_files(self, path):
        """F-84: the files a drag of the strip entry `path` hands over: the edited version where
        there is one, for a Steps recording of every image. Unsaved annotations are saved first;
        if that fails nothing is dragged, or the image would go out without its redactions."""
        self.commit()
        if path == self.entry and not self.stack.isClean():
            try:
                self.save()
            except OSError as err:
                log.exception("editor: could not save the edited image of %s, nothing dragged", self.path)
                self.problem.emit(f"Could not save the edited image: {err}\n\nNothing was dragged."
                                  "\n\nDetails in the log.")
                return []
        files = [source_path(p) for p in (step_images(path) if path.is_dir() else [path])]
        files = [f for f in files if f.exists()]
        if not files:
            log.warning("editor: nothing to drag, no image at %s", path)
            self.statusBar().showMessage(f"{path.name} is no longer there", 5000)
        return files

    def trash(self):
        """F-72: move the capture marked in the strip to the system trash, a capture with its
        edited version and annotations, a Steps recording as its folder. Then the mark is on the next older entry
        (the newer one at the end); if the deleted entry was shown, that one opens instead,
        without saving its annotations."""
        item = self.strip.currentItem()
        data = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(data, str):
            return  # no mark, or a triangle (F-69)
        self.trash_entry(Path(data))

    def trash_files(self, path):
        """Move an image with its edited version and annotations, or a folder, to the trash;
        False if nothing was deleted."""
        extra = [p for p in (edited_path(path), annotations_path(path)) if path.is_file() and p.exists()]
        for p in [path, *extra]:
            err = move_to_trash(p)
            if err is not None:
                log.error("editor: could not move %s to the trash: %s", p, err)
                self.problem.emit(f"Could not move {p.name} to the trash: {err}\n\nDetails in the log.")
                return p != path
            log.info("editor: moved %s to the trash", p)
        return True

    def trash_shown(self):
        """F-81: move the image shown to the trash; of a Steps recording only this image, the
        others keep their numbers, and with its last image the whole folder."""
        if not is_video(self.path) and self.no_image():
            return
        if self.path is None:
            self.statusBar().showMessage("This image is not saved, there is no file to delete", 5000)
            return
        if len(self.pages) == 1:
            self.trash_entry(self.entry)
            return
        path, entry, i = self.path, self.entry, self.page
        if not self.trash_files(path):
            return
        rest = [p for p in self.pages if p != path]
        self.show_empty()  # discards the annotations instead of saving them next to the deleted file
        self.entry, self.pages = entry, rest
        if self.show_page(min(i, len(rest) - 1)):
            self.refresh_strip(follow=True)
        else:
            self.show_empty()
        self.statusBar().showMessage(f"Moved to the trash: {entry.name}/{path.name}", 5000)

    def trash_entry(self, path):
        if not self.trash_files(path):
            return
        i = self.captures.index(path) if path in self.captures else 0
        rest = [c for c in self.captures if c != path]
        target = rest[min(i, len(rest) - 1)] if rest else None
        if path == self.entry:
            self.show_empty()  # discards the annotations instead of saving them next to the deleted file
            if target is not None:
                self.open_entry(target)  # keeps the focus where it is
        else:
            self.strip_page = rest.index(target) // STRIP_SIZE if target is not None else 0
            self.refresh_strip()
            for r in range(self.strip.count()):
                if self.strip.item(r).data(Qt.ItemDataRole.UserRole) == str(target):
                    self.strip.setCurrentRow(r)
        self.statusBar().showMessage(f"Moved to the trash: {path.name}", 5000)

    def fit_strip(self):
        """F-62: the remembered size, or the largest smaller one that keeps the strip at most
        half the window height; the smallest if none does. The remembered size stays the wish."""
        size = next((QtCore.QSize(w, h) for w, h in reversed(THUMBS)
                     if w <= self.styles["strip"] and h + LABEL_H <= self.height() / 2), QtCore.QSize(*THUMBS[0]))
        if size == self.strip.iconSize():
            return
        self.strip.setIconSize(size)
        self.strip.setFixedHeight(size.height() + LABEL_H)
        self.thumbs = {}  # rendered for the old size
        if self.strip.count():
            self.refresh_strip()

    def strip_step(self, step):
        """One size larger or smaller (F-62); larger only while it fits into half the window."""
        widths = [w for w, _ in THUMBS]
        i = widths.index(self.strip.iconSize().width()) + step
        if not 0 <= i < len(THUMBS) or THUMBS[i][1] + LABEL_H > self.height() / 2:
            return
        self.styles["strip"] = widths[i]
        store_editor_settings(self.settings_path, self.styles)
        self.fit_strip()
        log.info("editor: strip size %dx%d", *THUMBS[i])

    def eventFilter(self, obj, e):
        if obj is self.help and (e.type() == QtCore.QEvent.Type.MouseButtonPress or (
                e.type() == QtCore.QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_F1, Qt.Key.Key_Escape))):
            self.help.close()  # F-65
            return True
        if (obj is self.strip and e.type() in (QtCore.QEvent.Type.ShortcutOverride, QtCore.QEvent.Type.KeyPress)
                and e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace)
                and not e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier):
            e.accept()  # F-72: an accepted override keeps the key from the toolbar's Delete (annotations)
            if e.type() == QtCore.QEvent.Type.KeyPress:
                self.trash()
            return True
        if obj is self.strip.viewport() and e.type() == QtCore.QEvent.Type.MouseButtonPress:
            self.clicked = None
        # F-90: not itemDoubleClicked: the first click opens the entry, which builds new items in the strip
        if (obj is self.strip.viewport() and e.type() == QtCore.QEvent.Type.MouseButtonDblClick
                and e.button() == Qt.MouseButton.LeftButton and is_video(self.path) and self.clicked == str(self.path)):
            self.play()
            return True
        if (obj is self.strip.viewport() and e.type() == QtCore.QEvent.Type.Wheel
                and e.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self.strip_wheel += e.angleDelta().y()  # touchpads send many small steps
            while abs(self.strip_wheel) >= 120:
                step = 1 if self.strip_wheel > 0 else -1
                self.strip_wheel -= step * 120
                self.strip_step(step)
            return True
        if (obj is self.strip and e.type() == QtCore.QEvent.Type.KeyPress and ARROWS.get(e.key())
                and not e.modifiers() & ~Qt.KeyboardModifier.KeypadModifier  # macOS marks arrows as keypad keys
                and self.strip.currentItem() is not None
                and self.strip.currentItem().data(Qt.ItemDataRole.UserRole) == ARROWS[e.key()]):
            self.page_strip(ARROWS[e.key()], arrow=True)  # F-69: Right on "Older", Left on "Newer"
            return True
        return super().eventFilter(obj, e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit_strip()

    def thumb(self, path, thumbs):
        first = (step_images(path) if path.is_dir() else [path])[:1]
        if not first:
            return QtGui.QIcon()
        source = source_path(first[0])
        try:
            key = (source, source.stat().st_mtime_ns)
        except OSError:
            return QtGui.QIcon()
        if key not in self.thumbs:
            image = read_image(source, self.strip.iconSize())
            self.thumbs[key] = QtGui.QIcon() if image.isNull() else QtGui.QIcon(QtGui.QPixmap.fromImage(image))
        thumbs[key] = self.thumbs[key]
        return thumbs[key]

    # --- tools and styles (F-20, F-24) -------------------------------------------------------

    def set_tool(self, name):
        self.commit()
        self.tool = name
        self.tool_actions[name].setChecked(True)
        self.view.setDragMode(QtWidgets.QGraphicsView.DragMode.RubberBandDrag if name == "select"
                              else QtWidgets.QGraphicsView.DragMode.NoDrag)
        self.view.viewport().setCursor(Qt.CursorShape.ArrowCursor if name == "select" else Qt.CursorShape.CrossCursor)
        if name == "select":
            self.scene.clearSelection()
        styled = name in SIZES or name == "select"
        self.colour_box.setEnabled(styled)
        self.size_box.setEnabled(styled)
        if name in SIZES:
            unit = "px font" if name in ("text", "number") else "px line"
            for i, size in enumerate(SIZES[name]):
                self.size_box.setItemText(i, f"{size} {unit}")
            self.colour_box.setCurrentIndex(PALETTE.index(self.styles[name]["colour"]))
            self.size_box.setCurrentIndex(SIZES[name].index(self.styles[name]["size"]))
        elif name == "select":  # applies to the selected annotations, each with its own sizes
            for i, label in enumerate(("Small", "Medium", "Large")):
                self.size_box.setItemText(i, label)

    def style_changed(self, colour=None, size=None):
        """A colour or size choice: remembered for the current tool, applied to the selection."""
        self.commit()
        if self.tool in SIZES:
            style = self.styles[self.tool]
            style["colour"] = colour or style["colour"]
            style["size"] = SIZES[self.tool][size] if size is not None else style["size"]
            store_editor_settings(self.settings_path, self.styles)
        items = [i for i in self.scene.selectedItems() if i.kind in SIZES]
        before = {i: i.state() for i in items}
        for i in items:
            *rest, old_colour, old_size = i.state()
            i.set_state((*rest, colour or old_colour, SIZES[i.kind][size] if size is not None else old_size))
        self.push_change("Style", before)

    def set_on_top(self, on):
        """F-27: remembered in the settings file."""
        self.styles["always_on_top"] = on
        store_editor_settings(self.settings_path, self.styles)
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)  # hides the window
        if visible:
            self.show()
        log.info("editor: always on top %s", on)

    def clamp(self, p):
        c = self.crop
        return QtCore.QPointF(min(max(p.x(), c.left()), c.right()), min(max(p.y(), c.top()), c.bottom()))

    def next_number(self):
        return 1 + max((i.n for i in self.scene.items() if isinstance(i, Number)), default=0)

    # --- editing steps (F-22, F-23) --------------------------------------------------------

    def put(self, items, present):
        for i in items:
            if present and i.scene() is None:
                self.scene.addItem(i)
            elif not present and i.scene() is not None:
                self.scene.removeItem(i)  # the undo command keeps the item alive

    def add_items(self, text, items):
        self.stack.push(Command(text, lambda: self.put(items, True), lambda: self.put(items, False)))

    def remove_items(self, items):
        self.stack.push(Command("Delete", lambda: self.put(items, False), lambda: self.put(items, True)))

    def push_change(self, text, before):
        """Record changes already made to the items in `before` (item -> old state)."""
        after = {i: i.state() for i in before}
        if after == before:
            return
        self.stack.push(Command(text, lambda: [i.set_state(s) for i, s in after.items()],
                                lambda: [i.set_state(s) for i, s in before.items()]))

    def delete(self):
        self.commit()
        items = self.scene.selectedItems()
        if items:
            self.remove_items(items)

    def delete_or_trash(self):
        """F-81: the selected annotations, otherwise the image shown. A caption being edited or a
        shape being drawn never costs the image."""
        if self.scene.selectedItems() or any(isinstance(i, Text) and i.before is not None for i in self.scene.items()):
            self.delete()
        elif self.view.temp is None:
            self.trash_shown()

    def text_done(self, item, before):
        if not item.toPlainText().strip():  # an empty caption is no annotation
            if item.new:
                self.scene.removeItem(item)
            else:
                item.set_state(before)
                self.remove_items([item])
        elif item.new:
            item.new = False
            self.add_items("Text", [item])
        else:
            self.push_change("Edit text", {item: before})

    def commit(self):
        """End text editing, so that the caption is on the undo stack and in the image."""
        for i in self.scene.items():
            if isinstance(i, Text):
                i.finish()

    def crop_to(self, rect):
        old = QtCore.QRectF(self.crop)
        new = QtCore.QRectF(rect.intersected(old).toAlignedRect())
        if new.isEmpty() or new == old:
            return
        self.stack.push(Command("Crop", lambda: self.set_crop(new), lambda: self.set_crop(old)))
        self.set_tool("select")

    def reset_crop(self):
        """F-80: show the whole image again, also after a crop that was saved earlier."""
        old, new = QtCore.QRectF(self.crop), QtCore.QRectF(self.image.rect())
        self.stack.push(Command("Reset crop", lambda: self.set_crop(new), lambda: self.set_crop(old)))

    def set_crop(self, rect):
        self.crop = QtCore.QRectF(rect)
        self.reset_crop_action.setEnabled(self.crop != QtCore.QRectF(self.image.rect()))
        self.scene.setSceneRect(self.crop)
        self.fit()
        self.update_title()
        self.view.viewport().update()

    # --- output (F-25, F-32, F-33, F-36) ----------------------------------------------------

    def render(self):
        """The image as it is saved: capture and annotations, cut to the crop, at 1:1."""
        self.commit()
        selected = self.scene.selectedItems()
        self.scene.clearSelection()  # no handles in the image
        rect = self.crop.toAlignedRect()
        image = QtGui.QImage(rect.size(), QtGui.QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.white)
        p = QtGui.QPainter(image)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.scene.render(p, QtCore.QRectF(image.rect()), QtCore.QRectF(rect))
        p.end()
        for i in selected:
            i.setSelected(True)
        return image

    def save(self):
        """Write the edited image next to the original as ..._edited.png, replacing an older
        one (F-32), and its annotations (F-80). Raises OSError if the image could not be written;
        without the annotations it still counts as saved."""
        if self.path is None:
            raise OSError("the capture itself could not be saved, so there is no file to save it next to")
        target = edited_path(self.path)
        write_image(self.render(), target)
        if not self.flat:  # they would be drawn on the original, without the older ones
            try:
                self.write_annotations()
            except OSError as err:
                log.exception("editor: could not save the annotations of %s", self.path)
                self.problem.emit(f"{target.name} is saved, but its annotations can not be edited after it is"
                                  f" opened again: {err}\n\nDetails in the log.")
        self.stack.setClean()
        log.info("editor: saved %s", target)
        self.statusBar().showMessage(f"Saved {target.name}", 5000)
        return target

    def no_image(self):
        """The window opened on an empty capture folder (F-60), or shows a video (F-90): nothing to copy or save."""
        why = ("No image is open" if self.background is None else
               "This is a video: double-click it to play it, or drag it out of the strip" if is_video(self.path) else None)
        if why:
            log.info("editor: nothing to copy or save: %s", why)
            self.statusBar().showMessage(why, 5000)
        return why is not None

    def save_clicked(self):
        if self.path is None:
            self.save_as()
            return
        try:
            self.save()
        except OSError as err:
            log.exception("editor: could not save the edited image of %s", self.path)
            self.problem.emit(f"Could not save the edited image: {err}\n\nDetails in the log.")

    def save_as(self):
        """Save a variant as PNG or JPG anywhere (F-33); the ..._edited.png is not affected."""
        if self.no_image():
            return
        self.commit()
        start = edited_path(self.path) if self.path else self.out / "edited.png"
        name, chosen = QtWidgets.QFileDialog.getSaveFileName(self, "Save as", str(start),
                                                             "PNG image (*.png);;JPG image (*.jpg *.jpeg)")
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            path = path.with_name(path.name + (".jpg" if chosen.startswith("JPG") else ".png"))
        try:
            write_image(self.render(), path)
        except OSError as err:
            log.exception("editor: could not save as %s", path)
            self.problem.emit(f"Could not save {path}: {err}\n\nDetails in the log.")
            return
        log.info("editor: saved as %s", path)
        self.statusBar().showMessage(f"Saved {path}", 5000)

    def copy(self):
        """F-25: only now does the clipboard get the edited image."""
        if self.no_image():
            return
        image = self.render()
        QtGui.QGuiApplication.clipboard().setImage(image)
        log.info("editor: edited image %dx%d copied to the clipboard", image.width(), image.height())
        self.statusBar().showMessage("Copied to the clipboard", 5000)

    def paste(self):
        """F-78: the clipboard's image, or an image file copied in the file manager, as a new capture."""
        image, problem = clipboard_image()
        if image is None:
            log.info("editor: nothing pasted: %s", problem)
            self.statusBar().showMessage(problem, 5000)
            return
        path = None
        try:
            path = save_png(image, self.out, "paste")
            log.info("editor: pasted image %dx%d saved: %s", image.width(), image.height(), path)
        except OSError as err:
            log.exception("editor: could not save the pasted image in %s", self.out)
            self.problem.emit(f"Could not save the pasted image in {self.out}: {err}\n\nDetails in the log.")
        self.open_capture(path, QtGui.QPixmap.fromImage(image))

    def ocr_image(self, hidden=AREAS):
        """F-70: what Tesseract reads: the capture without annotations, but with the areas under Blur
        and Redact (`hidden`) left empty (F-76), cut to the crop, at twice its size (measured: better
        on 8 to 11 pt screen text, never worse)."""
        image = self.image.convertToFormat(QtGui.QImage.Format.Format_RGB32)
        p = QtGui.QPainter(image)
        for i in self.scene.items():
            if i is not self.background and i.kind in hidden:
                p.fillRect(i.pixels(), Qt.GlobalColor.white)
        p.end()
        return enlarged(image.copy(self.crop.toAlignedRect()))

    def copy_text(self):
        """F-70: recognise the text of the image shown; the status bar tells the result."""
        if self.no_image():
            return
        self.statusBar().showMessage("Recognising text…")
        self.read_text(self.ocr_image(), lambda message: self.statusBar().showMessage(message, 5000))

    def suggest_redactions(self):
        """F-83: cover e-mail addresses, IBANs and phone numbers found in the image shown with
        Redact, as one undo step. What lies under a blur is searched too: a blur can sometimes be
        read. The new areas are not selected, so that `Delete` does not remove them all."""
        if self.no_image():
            return
        image, crop = self.image, self.crop.toAlignedRect()

        def report(message):
            self.statusBar().showMessage(message, 10000)

        def found(tsv):
            if self.image is not image:  # load() sets a new one each time
                log.info("editor: redaction suggestions dropped, another image is shown")
                report("Another image was opened meanwhile, nothing was redacted")
                return
            items = []
            for area in sensitive.find(tsv):
                left, top, right, bottom = (v / 2 for v in area)  # ocr_image() doubled the size
                rect = QtCore.QRectF(QtCore.QPointF(left - 2, top - 2), QtCore.QPointF(right + 2, bottom + 2))
                rect = QtCore.QRectF(rect.translated(crop.topLeft()).toAlignedRect().intersected(crop))
                items.append(Shape(self, "redact", rect.topLeft(), rect.bottomRight()))
            if items:
                self.add_items("Suggest redactions", items)
            log.info("editor: %d redactions suggested", len(items))
            report(f"{len(items)} area{'s' * (len(items) != 1)} redacted, please check the image" if items else
                   "No e-mail address, IBAN or phone number found, please check the image")

        report("Looking for e-mail addresses, IBANs and phone numbers…")
        self.read_text(self.ocr_image(hidden=("redact",)), report, found)

    def read_text(self, image, report, found=None):
        """F-70, F-74: recognise the text of `image` in the background; ocr_done copies it, or
        hands the word table to `found` instead (F-83).
        `report` gets the one message for the user: the result, or why there is none."""
        if self.tesseract is None or self.ocr is not None:
            report("Text recognition is not available, details in the log" if self.tesseract is None
                   else "A text recognition is still running, try again in a moment")
            return
        fd, name = tempfile.mkstemp(prefix="screenshot-ocr-", suffix=".png")
        os.close(fd)
        if not image.save(name, "PNG"):
            Path(name).unlink(missing_ok=True)
            log.error("editor: could not write %s for the text recognition", name)
            report("Could not recognise the text: the temporary image could not be written")
            return
        proc = QtCore.QProcess(self)
        self.ocr = (proc, name, report, found)
        proc.finished.connect(lambda: self.ocr_done(proc))
        proc.errorOccurred.connect(lambda err: err == QtCore.QProcess.ProcessError.FailedToStart and self.ocr_done(
            proc, f"Could not start the text recognition: {proc.errorString()}"))
        QtCore.QTimer.singleShot(OCR_TIMEOUT, proc, lambda: self.ocr_done(
            proc, f"Text recognition took longer than {OCR_TIMEOUT // 1000} seconds and was aborted"))
        self.ocr_action.setEnabled(False)
        self.suggest_action.setEnabled(False)
        exe, args = ocr.command(name, name + ".txt")
        if found is not None:
            args = [*args, "words"]
        proc.setWorkingDirectory(str(Path(ocr.__file__).resolve().parent.parent))  # from source: -m screenshot
        log.info("editor: text recognition started: %s %s", exe, " ".join(args))
        proc.start(exe, args)

    def ocr_done(self, proc, failure=None):
        """F-70: the recognition `proc` ended, or is aborted with the message `failure`."""
        if self.ocr is None or self.ocr[0] is not proc:
            return  # already handled: a killed process reports its end as well
        (_, name, report, found), self.ocr = self.ocr, None
        if failure and proc.state() != QtCore.QProcess.ProcessState.NotRunning:
            proc.kill()
            proc.waitForFinished(2000)  # Windows cannot delete the files while the process has them open
        result = Path(name + ".txt")
        result_found = result.exists()
        try:
            out = result.read_text(encoding="utf-8", errors="replace") if result.exists() else ""
        except OSError:
            log.exception("editor: could not read %s", result)
            out = ""
        for path in (Path(name), result):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.exception("editor: could not delete %s", path)
        proc.deleteLater()
        self.ocr_action.setEnabled(True)
        self.suggest_action.setEnabled(True)
        err = bytes(proc.readAllStandardError()).decode("utf-8", "replace")
        if failure is None and (proc.exitStatus() != QtCore.QProcess.ExitStatus.NormalExit or proc.exitCode()
                                or not result_found):  # recognise() always writes its result file
            failure = "Text recognition failed, details in the log"
            normal = proc.exitStatus() == QtCore.QProcess.ExitStatus.NormalExit
            log.error("editor: text recognition ended with exit code %d (%s), result file %s:\n%s%s",
                      proc.exitCode(), proc.exitStatus().name, "written" if result_found else "missing",
                      out if normal and proc.exitCode() == 1 else "",  # its error; else recognised text (F-74: never logged)
                      err)
        if failure:
            log.error("editor: %s", failure)
            report(failure)
            return
        if found is not None:
            found(out)
            return
        text = ocr_text(out)
        if not text:
            log.info("editor: text recognition found no text%s", f"; Tesseract says:\n{err}" if err.strip() else "")
            report("No text found in the image")
            return
        QtGui.QGuiApplication.clipboard().setText(text)
        log.info("editor: %d characters of recognised text copied to the clipboard", len(text))
        report(f"Copied {len(text)} characters")

    def stop_ocr(self):
        """F-70: on Quit a running recognition is killed and its temporary image deleted."""
        if self.ocr is not None:
            self.ocr_done(self.ocr[0], "Text recognition was aborted because screenshot quits")

    def leave(self):
        """Before another image is shown or the window closes: save unsaved annotations
        silently (F-36). Returns False if that failed for the first time; the user is told,
        and the next attempt goes ahead without them."""
        self.commit()
        if self.stack.isClean():  # nothing edited, or all undone: no _edited.png
            return True
        try:
            self.save()
            return True
        except OSError as err:
            log.exception("editor: could not save the edited image of %s", self.path)
            if self.warned:
                log.warning("editor: unsaved annotations of %s discarded", self.path)
                return True
            self.warned = True
            self.problem.emit(f"Could not save the edited image: {err}\n\nThe editor keeps it open: use Save as"
                              " to keep it. Closing it or opening another image again discards the annotations."
                              "\n\nDetails in the log.")
            return False

    def closeEvent(self, e):
        if self.leave():
            e.accept()
        else:
            e.ignore()
