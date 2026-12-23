"""Global hotkeys on X11 with XGrabKey (F-40, F-42).

A grab reserves the combination: it no longer reaches the focused application, and if
another program holds it already the X server answers BadAccess, which we report.
"""
import logging

from PySide6 import QtCore
from Xlib import X, XK, display, error

from .core import split_hotkey

log = logging.getLogger("screenshot")

MODIFIERS = {"ctrl": X.ControlMask, "control": X.ControlMask, "alt": X.Mod1Mask,
             "shift": X.ShiftMask, "super": X.Mod4Mask, "meta": X.Mod4Mask, "win": X.Mod4Mask}
LOCKS = X.LockMask | X.Mod2Mask  # CapsLock, NumLock
# a grab matches the exact modifier state, so grab once per CapsLock/NumLock combination
LOCK_VARIANTS = (0, X.LockMask, X.Mod2Mask, LOCKS)


def parse(text, codes={}):
    """'Ctrl+Alt+R' -> (X modifier mask, keysym). `codes` has the keysyms of recorded hotkeys (F-82),
    needed for signs like '+' that have no keysym of that name. Raises ValueError with a readable reason."""
    mods, key = split_hotkey(text)
    mask = 0
    for m in mods:
        if m.lower() not in MODIFIERS:
            raise ValueError(f"unknown modifier '{m}'")
        mask |= MODIFIERS[m.lower()]
    if len(key) == 1:
        if not mask:
            raise ValueError("a single key needs at least one modifier")
        keysym = XK.string_to_keysym(key.lower())
    else:
        keysym = XK.string_to_keysym(key) or XK.string_to_keysym(key.capitalize())  # f5 -> F5
    keysym = keysym or codes.get(text, X.NoSymbol)
    if keysym == X.NoSymbol:
        raise ValueError(f"unknown key '{key}'")
    return mask, keysym


class Hotkeys(QtCore.QObject):
    """Grabs the hotkeys on its own X connection and emits `triggered(mode)`."""
    triggered = QtCore.Signal(str)

    def __init__(self, hotkeys, codes={}):
        """`hotkeys`: {mode: 'Ctrl+Alt+R', ...}, `codes`: see parse(). Combinations that cannot be grabbed end up
        as user-readable messages in `self.errors`; the others work."""
        super().__init__()
        self.errors = []
        self._modes = {}    # (keycode, mask) -> mode
        self._armed = None  # (keycode, mode) between key press and release
        self._d = display.Display()  # own connection: Qt's xcb connection is not reachable from Python
        root = self._d.screen().root
        # active keyboard layout (bits 13 and 14 of the state): the keymap has the first one at index 0/1, the second at 2/3
        # shortcut: layouts 3 and 4 count as the first, and a later switch of the layout moves no hotkey;
        # store the key code of the recording if that bothers in practice
        group = root.query_pointer().mask >> 13 & 3
        first = 2 if group == 1 else 0
        for mode, text in hotkeys.items():
            try:
                mask, keysym = parse(text, codes)
            except ValueError as e:
                self.errors.append(f"{mode}: '{text}' is not a valid shortcut ({e})")
                continue
            # '(' is Shift+8, but also an unshifted key of its own that keyboards lack: prefer the key that
            # gives the sign in the active layout and with the Shift state of the hotkey (even index: without
            # Shift, odd: with it); min() keeps the order of Xlib, lowest index first, between equal ones
            shift = bool(mask & X.ShiftMask)
            keycode, _ = min(self._d.keysym_to_keycodes(keysym), default=(0, 0),
                             key=lambda k: (k[1] - k[1] % 2 != first, k[1] % 2 != shift))
            if not keycode:
                self.errors.append(f"{mode}: the key in '{text}' is not on this keyboard")
                continue
            if (keycode, mask) in self._modes:  # Ctrl+Shift+1 and Ctrl+Shift+!; X accepts a second own grab
                self.errors.append(f"{text} ({mode}) is the same key as for {self._modes[(keycode, mask)]}")
                continue
            catch = error.CatchError(error.BadAccess)
            for lock in LOCK_VARIANTS:
                root.grab_key(keycode, mask | lock, False, X.GrabModeAsync, X.GrabModeAsync, onerror=catch)
            self._d.sync()  # X errors arrive asynchronously; sync makes a BadAccess visible now
            if catch.get_error():
                for lock in LOCK_VARIANTS:
                    root.ungrab_key(keycode, mask | lock)
                self._d.sync()
                self.errors.append(f"{text} ({mode}) is already used by another program")
            else:
                self._modes[(keycode, mask)] = mode
                log.info("hotkey %s -> %s", text, mode)
        self._notifier = QtCore.QSocketNotifier(self._d.fileno(), QtCore.QSocketNotifier.Type.Read, self)
        self._notifier.activated.connect(self._read)
        self._read()  # sync() may already have pulled events off the socket

    def close(self):
        """Release every grab and the X connection, e.g. before reserving changed shortcuts (F-41)."""
        self._notifier.setEnabled(False)
        root = self._d.screen().root
        for keycode, mask in self._modes:
            for lock in LOCK_VARIANTS:
                root.ungrab_key(keycode, mask | lock)
        self._modes = {}
        self._d.close()  # flushes the ungrabs

    def _read(self):
        while self._d.pending_events():
            e = self._d.next_event()
            if e.type == X.KeyPress:
                mode = self._modes.get((e.detail, e.state & 0xFF & ~LOCKS))  # 0xFF: drop mouse buttons
                if mode:
                    self._armed = (e.detail, mode)
            # Fire on release: until then our grab holds the keyboard, and the region
            # overlay could not grab it for Esc.
            # shortcut: X autorepeat sends press/release pairs, so holding the keys fires
            # repeatedly; add XkbSetDetectableAutoRepeat if that bothers in practice.
            elif e.type == X.KeyRelease and self._armed and e.detail == self._armed[0]:
                mode = self._armed[1]
                self._armed = None
                self.triggered.emit(mode)
