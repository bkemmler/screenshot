"""Logic without a display: settings, log, file names, cropping."""
import copy
import json
import logging
import sys
import threading
from datetime import datetime
from itertools import count
from pathlib import Path

from PySide6 import QtCore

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


def parse_hotkey(text, modifiers, keys):
    """'Ctrl+Alt+R' -> (modifier mask, key code) using the platform tables `modifiers`
    (lower-case names) and `keys` (upper-case names). Raises ValueError with a readable reason."""
    *mods, key = [part.strip() for part in text.split("+")]
    mask = 0
    for m in mods:
        if m.lower() not in modifiers:
            raise ValueError(f"unknown modifier '{m}'")
        mask |= modifiers[m.lower()]
    if key.upper() not in keys:
        raise ValueError(f"unknown key '{key}'")
    if len(key) == 1 and not mask:
        raise ValueError("a single key needs at least one modifier")
    return mask, keys[key.upper()]


def default_settings():
    pictures = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.PicturesLocation)
    return {"capture_dir": str(Path(pictures) / "screenshot"),
            "hotkeys": {"region": "Ctrl+Alt+R", "fullscreen": "Ctrl+Alt+F"}}


def save_settings(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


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
    return result


def save_png(pixmap, folder, mode, now=None):
    """Write `pixmap` as YYYY-MM-DD_HH-MM-SS_<mode>.png into `folder` and return the path.
    A second capture in the same second gets _2, _3 ...; an existing file is never overwritten."""
    data = QtCore.QByteArray()
    buf = QtCore.QBuffer(data)
    buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    if not pixmap.save(buf, "PNG"):
        raise OSError("PNG encoding failed")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    for n in count(1):
        path = folder / (f"{stamp}_{mode}.png" if n == 1 else f"{stamp}_{mode}_{n}.png")
        try:
            with open(path, "xb") as f:  # "x": fails instead of overwriting
                f.write(data.data())
            return path
        except FileExistsError:
            continue


def crop(shot, sel):
    """Cut the logical rect `sel` out of a (possibly HiDPI) pixmap. Edges are rounded, not
    the size, so neighbouring selections meet without a gap at fractional scale factors."""
    dpr = shot.devicePixelRatio()
    x0, y0 = round(sel.x() * dpr), round(sel.y() * dpr)
    x1, y1 = round((sel.x() + sel.width()) * dpr), round((sel.y() + sel.height()) * dpr)
    return shot.copy(QtCore.QRect(x0, y0, x1 - x0, y1 - y0))
