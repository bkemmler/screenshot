"""Logic without a display: settings, log, file names, cropping, coordinates, click mark."""
import copy
import json
import logging
import os
import re
import sys
import threading
from datetime import datetime
from itertools import count
from pathlib import Path

from PySide6 import QtCore, QtGui

log = logging.getLogger("screenshot")


def config_dir():
    """Linux ~/.config/screenshot, Windows %LOCALAPPDATA%/screenshot, macOS ~/Library/Preferences/screenshot."""
    base = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.GenericConfigLocation)
    return Path(base) / "screenshot"


def setup_logging(folder):
    """Log file in the settings folder (F-52); also catches unhandled errors and Qt warnings."""
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(folder / "screenshot.log", encoding="utf-8")]
                        # frozen windowed builds (Windows, macOS) have no stderr
                        + ([logging.StreamHandler()] if sys.stderr else []))
    sys.excepthook = lambda *exc: log.critical("unhandled error", exc_info=exc)
    threading.excepthook = lambda a: log.critical(
        "unhandled error in thread %s", a.thread.name if a.thread else "?",
        exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    QtCore.qInstallMessageHandler(lambda _mode, _ctx, msg: log.warning("Qt: %s", msg))


def split_hotkey(text):
    """'Ctrl+Alt+R' -> (['Ctrl', 'Alt'], 'R'); the key itself may be a plus: 'Ctrl++'."""
    text = text.strip()
    mods, _, key = text[:-1].rpartition("+")
    return [m.strip() for m in mods.split("+")] if mods else [], (key + text[-1:]).strip()


def parse_hotkey(text, modifiers, keys, codes):
    """'Ctrl+Alt+R' -> (modifier mask, key code) using the platform tables `modifiers`
    (lower-case names) and `keys` (upper-case names). A key code recorded for exactly this text
    in `codes` wins over the table (F-82). Raises ValueError with a readable reason."""
    mods, key = split_hotkey(text)
    mask = 0
    for m in mods:
        if m.lower() not in modifiers:
            raise ValueError(f"unknown modifier '{m}'")
        mask |= modifiers[m.lower()]
    code = codes.get(text, keys.get(key.upper()))
    if code is None:
        raise ValueError(f"unknown key '{key}'")
    if len(key) == 1 and not mask:
        raise ValueError("a single key needs at least one modifier")
    return mask, code


# Editor styles (F-24): fixed palette; per tool three line widths or font sizes, in image pixels
PALETTE = ["#e61e1e", "#ffd400", "#2fb344", "#1e6fe6", "#000000", "#ffffff"]  # red yellow green blue black white
SIZES = {"frame": [2, 4, 8], "arrow": [2, 4, 8], "text": [16, 24, 36], "number": [16, 24, 36]}
THUMBS = [(120, 72), (180, 108), (240, 144), (300, 180)]  # thumbnail sizes of the editor strip (F-62)
DELAYS = range(1, 31)  # seconds of the countdown (F-75)
LABELS = {"region": "Region", "delay": "Delayed region", "last": "Repeat last region", "text": "Region as text", "window": "Window", "fullscreen": "Fullscreen",
          "steps": "Steps", "video": "Video", "scroll": "Scrolling", "editor": "Open editor"}  # global shortcuts; F-60: not a capture, capture() hands it to show_editor()


def default_settings():
    pictures = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.PicturesLocation)
    return {"capture_dir": str(Path(pictures) / "screenshot"),
            "delay": 5,  # F-75: seconds from the selection to the capture of Delayed region, see DELAYS
            "last_region": None,  # F-77: {"screen": name, "rect": [x, y, width, height]}, logical pixels on that screen
            "permissions_asked": None,  # F-79, macOS: the version whose permissions window was closed with Later
            "hotkeys": {"region": "Ctrl+Alt+R", "delay": "Ctrl+Alt+D", "last": "Ctrl+Alt+G", "text": "Ctrl+Alt+O", "window": "Ctrl+Alt+W",
                        "fullscreen": "Ctrl+Alt+F", "steps": "Ctrl+Alt+S", "video": "Ctrl+Alt+V", "scroll": "Ctrl+Alt+L",
                        "editor": "Ctrl+Alt+E"},
            "hotkey_codes": {},  # F-82: {text of a recorded hotkey: native key code}
            "microphone": None,  # F-91: {"id": the system's, "name": shown}, None: the system's default
            "steps": {"ring": True, "number": True},  # click mark in step images (F-14)
            "editor": {"always_on_top": False,  # F-27
                       "strip": THUMBS[0][0],  # F-62: thumbnail width
                       **{tool: {"colour": PALETTE[0], "size": sizes[1]} for tool, sizes in SIZES.items()}}}


def save_settings(path, settings):
    """Write via a temporary file, so a failed write never leaves a half-written settings file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def update_settings(path, changes):
    """Write the top-level sections in `changes` into the settings file and keep everything
    else as it is, including keys this version does not know. A file that cannot be read is
    left untouched for the user to fix: raises OSError or ValueError with a readable reason."""
    data = {}
    if path.exists():
        text = path.read_text(encoding="utf-8")
        try:
            data = json.loads(text)
        except ValueError as e:
            raise ValueError(f"{path} is not valid JSON ({e}); fix or delete it") from e
        if not isinstance(data, dict):
            raise ValueError(f"{path} does not contain a JSON object; fix or delete it")
    for key, value in changes.items():  # merge sections, so unknown entries inside them survive too
        merge = key != "hotkey_codes" and isinstance(value, dict) and isinstance(data.get(key), dict)  # no stale codes
        data[key] = {**data[key], **value} if merge else value
    save_settings(path, data)


def store_editor_settings(path, editor):
    """Write the `editor` section into the settings file and keep everything else as it is.
    A file that cannot be read stays untouched: load_settings leaves it for the user to fix."""
    try:
        update_settings(path, {"editor": editor})
    except (OSError, ValueError):
        log.exception("could not store the editor settings in %s", path)


def load_settings(path):
    """Settings from `path`, every missing or invalid value replaced by its default.
    A missing file is created with the defaults; a broken one is left alone for the user to fix."""
    settings = default_settings()
    if not path.exists():
        try:
            save_settings(path, settings)
            log.info("created settings file %s", path)
        except OSError:
            log.exception("could not create settings file %s, using defaults", path)
        return settings
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.exception("could not read settings file %s, using defaults", path)
        return settings
    if not isinstance(data, dict):
        log.error("settings file %s does not contain a JSON object, using defaults", path)
        return settings
    result = copy.deepcopy(settings)
    if isinstance(data.get("capture_dir"), str) and data["capture_dir"].strip():
        result["capture_dir"] = data["capture_dir"]
    elif "capture_dir" in data:
        log.error("settings: capture_dir must be a non-empty string, using %s", settings["capture_dir"])
    delay = data.get("delay", settings["delay"])
    if type(delay) is int and delay in DELAYS:
        result["delay"] = delay
    else:
        log.error("settings: delay must be a whole number from %d to %d, using %d", DELAYS[0], DELAYS[-1], settings["delay"])
    last = data.get("last_region")
    rect = last.get("rect") if isinstance(last, dict) else None
    if (isinstance(rect, list) and [type(v) for v in rect] == [int] * 4 and min(rect) >= 0
            and min(rect[2:]) > 0 and max(rect) < 2**30 and isinstance(last.get("screen"), str)):
        result["last_region"] = {"screen": last["screen"], "rect": rect}
    elif last is not None:
        log.error("settings: last_region needs a screen name and a rect [x, y, width, height], ignored")
    result["permissions_asked"] = data.get("permissions_asked")  # only compared with VERSION, so any value is safe
    hotkeys = data.get("hotkeys", {})
    if not isinstance(hotkeys, dict):
        log.error("settings: hotkeys must be an object, using defaults")
        hotkeys = {}
    for mode, default in settings["hotkeys"].items():
        value = hotkeys.get(mode, default)
        if isinstance(value, str):
            result["hotkeys"][mode] = value
        else:
            log.error("settings: hotkey for %s must be a string, using %s", mode, default)
    codes = data.get("hotkey_codes", {})
    if isinstance(codes, dict) and all(type(c) is int and 0 <= c < 2**32 for c in codes.values()):
        result["hotkey_codes"] = codes
    else:
        log.error("settings: hotkey_codes must map hotkeys to key codes, ignored")
    mic = data.get("microphone")
    if isinstance(mic, dict) and all(isinstance(mic.get(k), str) and mic[k] for k in ("id", "name")):
        result["microphone"] = {"id": mic["id"], "name": mic["name"]}
    elif mic is not None:
        log.error("settings: microphone needs an id and a name, using the system's default")
    steps = data.get("steps", {})
    if not isinstance(steps, dict):
        log.error("settings: steps must be an object, using defaults")
        steps = {}
    for key, default in settings["steps"].items():
        value = steps.get(key, default)
        if isinstance(value, bool):
            result["steps"][key] = value
        else:
            log.error("settings: steps.%s must be true or false, using %s", key, default)
    editor = data.get("editor", {})
    if not isinstance(editor, dict):
        log.error("settings: editor must be an object, using defaults")
        editor = {}
    if isinstance(editor.get("always_on_top", False), bool):
        result["editor"]["always_on_top"] = editor.get("always_on_top", False)
    else:
        log.error("settings: editor.always_on_top must be true or false, using false")
    widths = [w for w, _ in THUMBS]
    if editor.get("strip", widths[0]) in widths and not isinstance(editor.get("strip"), bool):
        result["editor"]["strip"] = editor.get("strip", widths[0])
    else:
        log.error("settings: editor.strip must be one of %s, using %s", widths, widths[0])
    for tool, sizes in SIZES.items():
        style = editor.get(tool, {})
        default = settings["editor"][tool]
        colour = style.get("colour", default["colour"]) if isinstance(style, dict) else None
        size = style.get("size", default["size"]) if isinstance(style, dict) else None
        if isinstance(colour, str) and colour.lower() in PALETTE and size in sizes and not isinstance(size, bool):
            result["editor"][tool] = {"colour": colour.lower(), "size": size}
        else:
            log.error("settings: editor.%s needs a colour from %s and a size from %s, using %s",
                      tool, PALETTE, sizes, default)
    return result


def new_file(folder, mode, suffix, now=None):
    """Create YYYY-MM-DD_HH-MM-SS_<mode><suffix> in `folder` and return it open for writing.
    A second one in the same second gets _2, _3 ...; an existing file is never overwritten."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    for n in count(1):
        try:  # "x": fails instead of overwriting
            return open(folder / (f"{stamp}_{mode}{suffix}" if n == 1 else f"{stamp}_{mode}_{n}{suffix}"), "xb")
        except FileExistsError:
            continue


def save_png(pixmap, folder, mode, now=None):
    """Write `pixmap` as PNG into `folder`, named as in new_file(), and return the path."""
    data = QtCore.QByteArray()
    buf = QtCore.QBuffer(data)
    buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    if not pixmap.save(buf, "PNG"):
        raise OSError("PNG encoding failed")
    with new_file(folder, mode, ".png", now) as f:
        f.write(data.data())
    return Path(f.name)


def make_steps_dir(folder, now=None):
    """Create and return the folder of a step recording, YYYY-MM-DD_HH-MM-SS_steps (F-16).
    A second recording in the same second gets _2, _3 ...; an existing folder is never reused."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    for n in count(1):
        path = folder / (f"{stamp}_steps" if n == 1 else f"{stamp}_steps_{n}")
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue


STEPS_NAME = re.compile(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d_steps(_\d+)?")
STEP_NAME = re.compile(r"\d{3,}\.png")


def remove_steps_dir(folder, out):
    """Delete the folder of a cancelled recording (F-18, F-35) and return the names of the
    deleted images. Refuses anything but a Steps folder directly in `out` (ValueError); only
    its 001.png, 002.png ... are deleted, so a file someone else put there makes the final
    rmdir fail (OSError) instead of being lost."""
    if folder.parent != out or not STEPS_NAME.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"refusing to delete {folder}: not a Steps folder in {out}")
    names = sorted(p.name for p in folder.iterdir() if STEP_NAME.fullmatch(p.name) and p.is_file())
    for name in names:
        (folder / name).unlink()
    folder.rmdir()
    return names


def control_pos(region, size, avail, border, others=(), gap=6):
    """Top-left of the Steps control window (F-18), all in global logical pixels, or None if
    there is no place. It never touches `region` or its frame (`border` wide): below the frame,
    right-aligned, otherwise above, right or left of it, within the region screen's available
    area `avail`; otherwise in the bottom-right corner of the nearest other screen's available
    area in `others`."""
    w, h = size.width(), size.height()
    frame = region.adjusted(-border, -border, border, border)
    x = min(max(frame.right() - w + 1, avail.left()), avail.right() - w + 1)
    y = min(max(frame.bottom() - h + 1, avail.top()), avail.bottom() - h + 1)
    near = [(avail, QtCore.QPoint(x, frame.bottom() + gap + 1)), (avail, QtCore.QPoint(x, frame.top() - gap - h)),
            (avail, QtCore.QPoint(frame.right() + gap + 1, y)), (avail, QtCore.QPoint(frame.left() - gap - w, y))]
    far = [(a, QtCore.QPoint(a.right() - w - gap + 1, a.bottom() - h - gap + 1))
           for a in sorted(others, key=lambda a: (a.center() - region.center()).manhattanLength())]
    for area, pos in near + far:
        box = QtCore.QRect(pos, size)
        if area.contains(box) and not box.intersects(frame):  # mirrored screens overlap the region
            return pos
    return None


def save_step(pixmap, folder, n):
    """Write step `n` as 001.png, 002.png ... into `folder` and return the path."""
    path = folder / f"{n:03d}.png"
    if not pixmap.save(str(path), "PNG"):
        raise OSError(f"could not write {path}")
    return path


MARK = QtGui.QColor(230, 30, 30)
RING = 14  # radius in logical pixels; the inside stays untouched, so the clicked element stays readable


def draw_mark(pixmap, pos, number, ring=True, show_number=True):
    """Mark the click at logical `pos` on `pixmap` (F-14): a hollow ring around it and the
    step number in a badge beside the ring, moved to the side where it fits in the image."""
    p = QtGui.QPainter(pixmap)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    if ring:
        for colour, width in ((QtCore.Qt.GlobalColor.white, 5), (MARK, 3)):  # white halo: visible on red too
            p.setPen(QtGui.QPen(colour, width))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            p.drawEllipse(QtCore.QPointF(pos), RING, RING)
    if show_number:
        font = p.font()
        font.setBold(True)
        font.setPixelSize(13)
        p.setFont(font)
        text = str(number)
        w = max(22, QtGui.QFontMetrics(font).horizontalAdvance(text) + 10)
        size = pixmap.deviceIndependentSize()
        x = pos.x() + RING - 2 if pos.x() + RING - 2 + w <= size.width() else pos.x() - RING + 2 - w
        y = pos.y() - RING - 16 if pos.y() - RING - 16 >= 0 else pos.y() + RING - 6
        badge = QtCore.QRectF(x, y, w, 22)
        p.setPen(QtGui.QPen(QtCore.Qt.GlobalColor.white, 1.5))
        p.setBrush(MARK)
        p.drawRoundedRect(badge, 11, 11)
        p.setPen(QtCore.Qt.GlobalColor.white)
        p.drawText(badge, QtCore.Qt.AlignmentFlag.AlignCenter, text)
    p.end()


def logical_rect(native, screens):
    """Map a rect in native pixels (X11 root, Windows physical pixels) to Qt's global logical
    coordinates. Qt keeps each screen's top-left corner and scales from there, so the screen
    holding the rect's centre decides. `screens`: [(logical geometry, scale)]; None if off-screen."""
    centre = native.center()
    for geo, scale in screens:
        origin = geo.topLeft()
        if QtCore.QRect(origin, geo.size() * scale).contains(centre):
            return QtCore.QRect(origin + (native.topLeft() - origin) / scale, native.size() / scale)
    return None


def window_at(windows, pos):
    """The topmost of `windows` (rects, topmost first) containing `pos`, or None."""
    return next((w for w in windows if w.contains(pos)), None)


def crop(shot, sel):
    """Cut the logical rect `sel` out of a (possibly HiDPI) pixmap. Edges are rounded, not
    the size, so neighbouring selections meet without a gap at fractional scale factors."""
    dpr = shot.devicePixelRatio()
    x0, y0 = round(sel.x() * dpr), round(sel.y() * dpr)
    x1, y1 = round((sel.x() + sel.width()) * dpr), round((sel.y() + sel.height()) * dpr)
    return shot.copy(QtCore.QRect(x0, y0, x1 - x0, y1 - y0))


MAX_SCROLL_HEIGHT = 20000  # F-73: image pixels


def image_rows(image):
    """One hash per pixel row of `image` (RGB32), to compare rows without numpy. Up to 32 pixels
    at each side are left out: a scrollbar thumb, line marks or a border there change with every
    step (seen in a Linux terminal) while the content between them only moves."""
    data, bpl = bytes(image.constBits())[:image.sizeInBytes()], image.bytesPerLine()
    a = min(32, image.width() // 8) * 4
    b = image.width() * 4 - a
    return [hash(data[i + a:i + b]) for i in range(0, image.height() * bpl, bpl)]


class Stitcher:
    """F-73: joins images of one region scrolled downward into one tall image. Rows that stay
    in place at the top and bottom (a fixed bar spanning the region) are left out of the
    comparison and appear once. A new image is joined where its rows (without the side margins,
    see image_rows) match the previous image exactly, over at least a quarter of the compared
    height; failing that, where at least half of the distinct rows agree (see vote)."""

    def __init__(self, first):
        self.dpr = first.devicePixelRatio()
        self.prev = self.image_of(first)
        self.rows = image_rows(self.prev)
        self.pieces = []  # (image, first row, end row) in order
        self.end = None   # row of self.prev where the joined content ends; None until a step moved
        self.expect = None  # rows moved by the last step; picks among equally good matches
        self.failed = None  # (previous, new) image when they did not overlap, kept for the log folder

    @staticmethod
    def image_of(frame):
        image = (frame.toImage() if isinstance(frame, QtGui.QPixmap) else QtGui.QImage(frame)).convertToFormat(
            QtGui.QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(1)  # rows are image pixels; the ratio is set again on the result
        return image

    def add(self, frame):
        """Join `frame`; returns the rows it moved: 0 if nothing changed, None if it does not
        overlap the previous image (nothing joined)."""
        new = self.image_of(frame)
        rows, h = image_rows(new), len(self.rows)
        if new.size() != self.prev.size():
            log.error("scroll: image size changed from %s to %s", self.prev.size(), new.size())
            return None
        top = next((y for y in range(h) if rows[y] != self.rows[y]), h)
        if top == h:
            return 0
        bottom = next(y for y in range(h) if rows[h - 1 - y] != self.rows[h - 1 - y])
        old, cur = self.rows[top:h - bottom], rows[top:h - bottom]
        m = len(old)
        matches = [d for d in range(1, m - max(1, m // 4) + 1) if cur[0] == old[d] and cur[:m - d] == old[d:]]
        if not matches:
            matches = self.vote(old, cur)
        if not matches:  # diagnosis only, so the slow count is fine: which offset came closest
            equal = {d: sum(a == b for a, b in zip(cur, old[d:])) for d in range(1, m)}
            best = max(equal, key=equal.get)
            log.info("scroll: no overlap (fixed rows top %d, bottom %d, compared %d); closest offset %d with %d of %d"
                     " rows equal", top, bottom, m, best, equal[best], m - best)
            self.failed = (self.prev, new)
            return None
        d = min(matches, key=lambda d: abs(d - self.expect)) if self.expect else matches[0]
        if len(matches) > 1:
            log.info("scroll: %d possible offsets %s..., took %d", len(matches), matches[:5], d)
        if self.end is None:
            self.pieces.append((self.prev, 0, h - bottom))
            self.end = h - bottom
        self.pieces.append((new, max(0, self.end - d), h - bottom))  # row `end` of prev is row end-d of new
        self.prev, self.rows, self.end, self.expect = new, rows, h - bottom, d
        return d

    @staticmethod
    def vote(old, cur):
        """Second choice when no offset matches exactly (a browser shades the top once scrolled,
        a hover highlight follows the pointer): every row that occurs once in `old` votes for
        the offset at which `cur` has it. The winner needs at least a quarter of the height as
        overlap and half of the distinct rows there; returns [offset] or []."""
        m, where = len(old), {}
        for y, r in enumerate(old):
            where[r] = None if r in where else y  # None: the row repeats (blank lines), no vote
        votes = {}
        for y, r in enumerate(cur):
            if where.get(r) is not None and where[r] > y:
                votes[where[r] - y] = votes.get(where[r] - y, 0) + 1
        best = max((d for d in votes if d <= m - max(1, m // 4)), key=votes.get, default=None)
        if best is None:
            return []
        distinct = sum(where[r] is not None for r in old[best:])
        log.info("scroll: no exact overlap; offset %d has %d of %d distinct rows", best, votes[best], distinct)
        return [best] if votes[best] * 2 >= distinct and votes[best] >= 4 else []

    def height(self):
        if self.end is None:
            return self.prev.height()
        return sum(max(0, b - a) for _, a, b in self.pieces) + self.prev.height() - self.end

    def image(self):
        """The joined image, at most MAX_SCROLL_HEIGHT rows, with the device pixel ratio of the frames."""
        parts = self.pieces + [(self.prev, self.end or 0, self.prev.height())]
        if self.end is None:
            parts = parts[-1:]
        result = QtGui.QImage(self.prev.width(), min(self.height(), MAX_SCROLL_HEIGHT), QtGui.QImage.Format.Format_RGB32)
        p = QtGui.QPainter(result)
        y = 0
        for image, a, b in parts:
            if b > a:
                p.drawImage(QtCore.QPoint(0, y), image, QtCore.QRect(0, a, image.width(), b - a))
                y += b - a
        p.end()
        result.setDevicePixelRatio(self.dpr)
        return result
