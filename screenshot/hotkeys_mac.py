"""Global hotkeys on macOS with Carbon RegisterEventHotKey (F-40, F-42, O-3).

Carbon hotkeys need no Accessibility permission, still work on current macOS and Apple
Silicon, and their events arrive through the Cocoa event loop that Qt runs. We register
exclusively, so a combination another program holds exclusively is reported
(eventHotKeyExistsErr).
# shortcut: a program that registered non-exclusively, or a system shortcut, is not
# detected; both then fire. No public API lists those, accept unless it bothers.
"""
import ctypes
import logging
from ctypes import POINTER, Structure, byref, c_int32, c_uint32, c_ulong, c_void_p

from PySide6 import QtCore

from .core import parse_hotkey

log = logging.getLogger("screenshot")

CARBON = "/System/Library/Frameworks/Carbon.framework/Carbon"
MODIFIERS = {"cmd": 0x100, "command": 0x100, "super": 0x100, "meta": 0x100, "win": 0x100,
             "shift": 0x200, "alt": 0x800, "option": 0x800, "ctrl": 0x1000, "control": 0x1000}
# shortcut: virtual key codes of the ANSI (US) layout, i.e. key positions; on a German
# keyboard a 'Y' written by hand means the key labelled Z. A recorded hotkey brings its own
# code (F-82). Translate via UCKeyTranslate if users trip over it.
KEYS = {
    "A": 0x00, "S": 0x01, "D": 0x02, "F": 0x03, "H": 0x04, "G": 0x05, "Z": 0x06, "X": 0x07,
    "C": 0x08, "V": 0x09, "B": 0x0B, "Q": 0x0C, "W": 0x0D, "E": 0x0E, "R": 0x0F, "Y": 0x10,
    "T": 0x11, "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "6": 0x16, "5": 0x17, "9": 0x19,
    "7": 0x1A, "8": 0x1C, "0": 0x1D, "O": 0x1F, "U": 0x20, "I": 0x22, "P": 0x23, "L": 0x25,
    "J": 0x26, "K": 0x28, "N": 0x2D, "M": 0x2E, "SPACE": 0x31,
    "F1": 0x7A, "F2": 0x78, "F3": 0x63, "F4": 0x76, "F5": 0x60, "F6": 0x61, "F7": 0x62,
    "F8": 0x64, "F9": 0x65, "F10": 0x6D, "F11": 0x67, "F12": 0x6F,
}
SIGNATURE = int.from_bytes(b"scrn", "big")  # four-char code identifying our hotkeys
K_EVENT_CLASS_KEYBOARD = int.from_bytes(b"keyb", "big")
K_EVENT_HOTKEY_PRESSED = 5
K_EVENT_PARAM_DIRECT_OBJECT = int.from_bytes(b"----", "big")
TYPE_EVENT_HOTKEY_ID = int.from_bytes(b"hkid", "big")
K_EVENT_HOTKEY_EXCLUSIVE = 1
EVENT_HOTKEY_EXISTS_ERR = -9878
EVENT_INTERNAL_ERR = -9868  # macOS 15+: Option or Option+Shift as the only modifiers
EVENT_NOT_HANDLED_ERR = -9874


class EventHotKeyID(Structure):
    _fields_ = [("signature", c_uint32), ("id", c_uint32)]


class EventTypeSpec(Structure):
    _fields_ = [("eventClass", c_uint32), ("eventKind", c_uint32)]


HANDLER = ctypes.CFUNCTYPE(c_int32, c_void_p, c_void_p, c_void_p)  # OSStatus (callRef, event, userData)
_handler = None  # installed once and kept: Carbon calls it until exit
_active = None   # the Hotkeys object the events go to


def parse(text, codes={}):
    return parse_hotkey(text, MODIFIERS, KEYS, codes)


def _install_handler(carbon, target):
    """One event handler for the whole run; changing hotkeys only changes the registrations (F-82)."""
    global _handler
    if _handler is not None:
        return
    handler = HANDLER(lambda call, event, data:
                      _active._on_event(call, event, data) if _active is not None else EVENT_NOT_HANDLED_ERR)
    spec = EventTypeSpec(K_EVENT_CLASS_KEYBOARD, K_EVENT_HOTKEY_PRESSED)
    if status := carbon.InstallEventHandler(target, handler, 1, byref(spec), None, None):
        raise OSError(f"InstallEventHandler failed with OSStatus {status}")
    _handler = handler


def _load_carbon():
    """Carbon with exact prototypes; on Apple Silicon ctypes must not guess argument types."""
    c = ctypes.CDLL(CARBON)
    c.GetApplicationEventTarget.restype = c_void_p
    c.GetApplicationEventTarget.argtypes = []
    c.InstallEventHandler.restype = c_int32
    c.InstallEventHandler.argtypes = [c_void_p, HANDLER, c_ulong, POINTER(EventTypeSpec), c_void_p, c_void_p]
    c.RegisterEventHotKey.restype = c_int32
    c.RegisterEventHotKey.argtypes = [c_uint32, c_uint32, EventHotKeyID, c_void_p, c_uint32, POINTER(c_void_p)]
    c.GetEventParameter.restype = c_int32
    c.GetEventParameter.argtypes = [c_void_p, c_uint32, c_uint32, c_void_p, c_ulong, c_void_p, c_void_p]
    c.UnregisterEventHotKey.restype = c_int32
    c.UnregisterEventHotKey.argtypes = [c_void_p]
    return c


class Hotkeys(QtCore.QObject):
    """Registers the hotkeys and emits `triggered(mode)`. Same interface as hotkeys_x11.Hotkeys."""
    triggered = QtCore.Signal(str)

    def __init__(self, hotkeys, codes={}):
        """`hotkeys`: {mode: 'Ctrl+Alt+R', ...}, `codes`: {text: virtual key code} (F-82). Combinations
        that cannot be registered end up as user-readable messages in `self.errors`; the others work."""
        global _active
        super().__init__()
        self.errors = []
        self._modes = {}  # hotkey id -> mode
        self._refs = []   # EventHotKeyRefs, kept for the lifetime of the app
        self._carbon = c = _load_carbon()
        target = c.GetApplicationEventTarget()
        _install_handler(c, target)
        _active = self
        for hotkey_id, (mode, text) in enumerate(hotkeys.items(), 1):
            try:
                mask, keycode = parse(text, codes)
            except ValueError as e:
                self.errors.append(f"{mode}: '{text}' is not a valid shortcut ({e})")
                continue
            ref = c_void_p()
            status = c.RegisterEventHotKey(keycode, mask, EventHotKeyID(SIGNATURE, hotkey_id), target,
                                           K_EVENT_HOTKEY_EXCLUSIVE, byref(ref))
            if status == EVENT_HOTKEY_EXISTS_ERR:
                self.errors.append(f"{text} ({mode}) is already used by another program")
            elif status == EVENT_INTERNAL_ERR:
                self.errors.append(f"{text} ({mode}) is refused by macOS: since macOS 15 a shortcut"
                                   " needs Ctrl or Cmd, Option and Shift alone are not allowed")
            elif status:
                self.errors.append(f"{text} ({mode}) could not be registered (macOS error {status})")
            else:
                self._refs.append(ref)
                self._modes[hotkey_id] = mode
                log.info("hotkey %s -> %s", text, mode)

    def close(self):
        """Release every registration, e.g. before reserving changed shortcuts (F-41); the handler stays."""
        global _active
        for ref in self._refs:
            if status := self._carbon.UnregisterEventHotKey(ref):
                log.error("UnregisterEventHotKey failed with OSStatus %s", status)
        self._refs, self._modes = [], {}
        if _active is self:
            _active = None

    def _on_event(self, _call, event, _data):
        # exceptions in a ctypes callback bypass sys.excepthook, so log them here
        try:
            hk = EventHotKeyID()
            status = self._carbon.GetEventParameter(event, K_EVENT_PARAM_DIRECT_OBJECT, TYPE_EVENT_HOTKEY_ID,
                                                    None, ctypes.sizeof(hk), None, byref(hk))
            mode = self._modes.get(hk.id) if status == 0 and hk.signature == SIGNATURE else None
            log.info("Carbon hotkey event status %s id %s -> %s", status, hk.id, mode)
            if not mode:
                return EVENT_NOT_HANDLED_ERR
            # leave the Carbon callback before opening windows
            QtCore.QTimer.singleShot(0, lambda: self.triggered.emit(mode))
            return 0
        except Exception:
            log.exception("hotkey event handler failed")
            return EVENT_NOT_HANDLED_ERR
