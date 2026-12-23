"""Global hotkeys on Windows with RegisterHotKey (F-40, F-42).

RegisterHotKey reserves the combination system-wide; if another program holds it already,
Windows refuses with ERROR_HOTKEY_ALREADY_REGISTERED, which we report. With no window
handle, Windows posts WM_HOTKEY to the registering (Qt main) thread; Qt's event
dispatcher hands every thread message to the native event filters.
"""
import ctypes
import logging
import string
from ctypes import wintypes

from PySide6 import QtCore

from .core import parse_hotkey

log = logging.getLogger("screenshot")

MODIFIERS = {"ctrl": 0x2, "control": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8, "super": 0x8, "meta": 0x8}
MOD_NOREPEAT = 0x4000  # holding the keys fires once
KEYS = ({c: ord(c) for c in string.ascii_uppercase + string.digits}  # virtual-key code = ASCII
        | {f"F{n}": 0x6F + n for n in range(1, 25)} | {"PRINT": 0x2C, "SPACE": 0x20})
WM_HOTKEY = 0x0312
ERROR_HOTKEY_ALREADY_REGISTERED = 1409


def parse(text, codes={}):
    return parse_hotkey(text, MODIFIERS, KEYS, codes)


def _register(hotkey_id, mask, vk):
    """RegisterHotKey for the calling thread; returns 0 or the Windows error code."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if user32.RegisterHotKey(None, hotkey_id, mask | MOD_NOREPEAT, vk):
        return 0
    return ctypes.get_last_error()


def _unregister(hotkey_id):
    """UnregisterHotKey for the calling thread; returns 0 or the Windows error code."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    return 0 if user32.UnregisterHotKey(None, hotkey_id) else ctypes.get_last_error()


class _Filter(QtCore.QAbstractNativeEventFilter):
    def __init__(self, on_hotkey):
        super().__init__()
        self.on_hotkey = on_hotkey

    def nativeEventFilter(self, _event_type, message):
        msg = wintypes.MSG.from_address(int(message))
        # hWnd None: our thread message; window messages also pass here and must not count
        if msg.message == WM_HOTKEY and not msg.hWnd:
            self.on_hotkey(msg.wParam)
            return True, 0
        return False, 0


class Hotkeys(QtCore.QObject):
    """Registers the hotkeys and emits `triggered(mode)`. Same interface as hotkeys_x11.Hotkeys."""
    triggered = QtCore.Signal(str)

    def __init__(self, hotkeys, codes={}):
        """`hotkeys`: {mode: 'Ctrl+Alt+R', ...}, `codes`: {text: virtual-key code} (F-82). Combinations that cannot be registered end up
        as user-readable messages in `self.errors`; the others work."""
        super().__init__()
        self.errors = []
        self._modes = {}  # hotkey id -> mode
        for hotkey_id, (mode, text) in enumerate(hotkeys.items(), 1):
            try:
                mask, vk = parse(text, codes)
            except ValueError as e:
                self.errors.append(f"{mode}: '{text}' is not a valid shortcut ({e})")
                continue
            err = _register(hotkey_id, mask, vk)
            if err == ERROR_HOTKEY_ALREADY_REGISTERED:
                self.errors.append(f"{text} ({mode}) is already used by another program")
            elif err:
                self.errors.append(f"{text} ({mode}) could not be registered (Windows error {err})")
            else:
                self._modes[hotkey_id] = mode
                log.info("hotkey %s -> %s", text, mode)
        self._filter = _Filter(self._fire)  # keep a reference: Qt does not own the filter
        QtCore.QCoreApplication.instance().installNativeEventFilter(self._filter)

    def close(self):
        """Release every registration, e.g. before reserving changed shortcuts (F-41)."""
        for hotkey_id in self._modes:
            if err := _unregister(hotkey_id):
                log.error("UnregisterHotKey id %s failed (Windows error %s)", hotkey_id, err)
        self._modes = {}
        QtCore.QCoreApplication.instance().removeNativeEventFilter(self._filter)

    def _fire(self, hotkey_id):
        mode = self._modes.get(hotkey_id)
        log.info("WM_HOTKEY id %s -> %s", hotkey_id, mode)
        if mode:
            # leave the native event handler before opening windows
            QtCore.QTimer.singleShot(0, lambda: self.triggered.emit(mode))
