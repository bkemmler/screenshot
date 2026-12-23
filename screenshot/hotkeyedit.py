"""Field that records a hotkey by pressing the keys (F-82).

Behaviour taken from hotkey_recorder.py of Clipboard 1.5.0 (GPL-3.0, same author), written anew
for PySide6 and the native hotkeys of this program.
"""
import ctypes
import sys
import time

from PySide6 import QtCore, QtGui, QtWidgets

from .core import log

Qt = QtCore.Qt
Key, Mod = Qt.Key, Qt.KeyboardModifier

MODIFIER_KEYS = {Key.Key_Control, Key.Key_Shift, Key.Key_Alt, Key.Key_Meta, Key.Key_AltGr, Key.Key_Super_L,
                 Key.Key_Super_R, Key.Key_CapsLock, Key.Key_NumLock}
PRINT_KEYS = {Key.Key_Print, Key.Key_SysReq}  # X11 reports Alt+Print as SysReq
MOD5 = 0x80  # X11 modifier bit of AltGr
MODIFIER_FLAGS = {Key.Key_Control: Mod.ControlModifier, Key.Key_Shift: Mod.ShiftModifier,
                  Key.Key_Alt: Mod.AltModifier, Key.Key_Meta: Mod.MetaModifier}
# shortcut: Windows does not say when Print goes down, so a modifier let go up to this long before Print
# still counts; ask for Print with a keyboard hook if that guesses wrong in practice
LET_GO_S = 0.5


def windows_character(vk):
    """The character of a Windows key without Shift or AltGr, 0 if it has none."""
    return ctypes.windll.user32.MapVirtualKeyW(vk, 2) & 0xFFFF  # 2: MAPVK_VK_TO_CHAR; high bit: dead key


def hotkey_from_event(event, platform=sys.platform):
    """(text, problem) of a key press that is more than a modifier: ('Ctrl+Alt+S', '') or, if it
    cannot be a hotkey, a reason to show to the user."""
    mac = platform == "darwin"
    win_name = {"darwin": "Cmd", "win32": "Win"}.get(platform, "Super")
    # on macOS Qt calls Cmd "Control" and Control "Meta"
    names = [(Mod.ControlModifier if mac else Mod.MetaModifier, win_name),
             (Mod.MetaModifier if mac else Mod.ControlModifier, "Ctrl"),
             (Mod.AltModifier, "Alt"), (Mod.ShiftModifier, "Shift")]
    mods = [name for flag, name in names if event.modifiers() & flag]
    key, typed = event.key(), False
    if Key.Key_F1 <= key <= Key.Key_F12:
        name = f"F{key - Key.Key_F1 + 1}"
    elif key in PRINT_KEYS and not mac:
        name = "Print"
    else:
        char = windows_character(event.nativeVirtualKey()) if platform == "win32" else key
        alt_gr = platform == "linux" and event.nativeModifiers() & MOD5  # a grab would never match it
        if event.modifiers() & Mod.KeypadModifier or alt_gr or not 0x20 < char <= sys.maxunicode \
                or not chr(char).isprintable():
            return "", ("This key cannot be used, take a letter, digit, sign or F1 to F12"
                        + ("." if mac else ", or Print."))
        name, typed = chr(char), True
        if len(name.upper()) == 1:  # not for the German sharp s
            name = name.upper()
    text = "+".join([*mods, name])
    if typed and not set(mods) - {"Shift"}:
        return text, f"{text} is used for typing. Add Ctrl, Alt or {win_name}."
    reserved = {f"{'Cmd' if mac else 'Ctrl'}+{c}" for c in "CXV"}
    if platform == "linux":
        reserved |= {"Ctrl+Shift+C", "Ctrl+Shift+V"}  # the terminal's
    return text, f"{text} is needed for copy and paste." if text in reserved else ""


class HotkeyEdit(QtWidgets.QLineEdit):
    """Shows the hotkey `spec`; a click, or Tab into the field, starts a recording, and the first
    usable combination ends it. `code` is the native key code of a recorded hotkey, else None.
    `check(text, code)` returns a reason to refuse a combination, or ''. The owner places the
    label `hint` and the button `reset`."""
    accepted = QtCore.Signal()  # `spec` has a new combination

    def __init__(self, name, spec, code, default, check):
        super().__init__(spec)
        self.spec, self.code, self.check = spec, code, check
        self.recording = False
        self.held, self.let_go = Mod.NoModifier, 0.0  # modifiers last held, time one of them was released
        self.setReadOnly(True)
        self.setPlaceholderText("Press the keys, Esc cancels")
        self.setToolTip("Click and press the keys")
        self.setAccessibleName(name)
        self.hint = QtWidgets.QLabel()
        self.hint.setWordWrap(True)
        self.hint.hide()
        self.reset = QtWidgets.QPushButton("Reset to default")
        self.reset.setAutoDefault(False)  # Enter saves the dialog
        self.reset.setToolTip(default)
        self.reset.setAccessibleName(f"Reset {name} to {default}")
        self.reset.clicked.connect(lambda: self.take(default, None))

    def codes(self):
        return {} if self.code is None else {self.spec: self.code}

    def keep_hint_space(self, keep):
        policy = self.hint.sizePolicy()
        policy.setRetainSizeWhenHidden(keep)
        self.hint.setSizePolicy(policy)

    def show_hint(self, text):
        self.keep_hint_space(False)
        self.hint.setText(text)
        self.hint.setVisible(bool(text))

    def start(self):
        self.recording = True
        self.held, self.let_go = Mod.NoModifier, 0.0
        self.show_hint("")
        self.clear()

    def stop(self):
        self.recording = False
        self.setText(self.spec)

    def take(self, text, code, problem=""):
        problem = problem or self.check(text, code)
        self.show_hint(problem)
        if problem:
            log.info("hotkey refused: %s", problem)
            return  # a running recording goes on
        self.spec, self.code = text, code
        self.stop()
        self.accepted.emit()

    def record(self, event):
        text, problem = hotkey_from_event(event)
        self.take(text, event.nativeVirtualKey(), problem)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.start()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason):
            self.start()

    def focusOutEvent(self, event):
        if self.recording:
            self.stop()
            if not self.hint.isHidden():
                self.keep_hint_space(True)  # else the button being clicked moves away under the pointer
                self.hint.hide()
        super().focusOutEvent(event)

    def event(self, event):
        if event.type() == QtCore.QEvent.Type.ShortcutOverride and self.recording:
            event.accept()  # the keys come here instead of triggering a shortcut of the window
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        escape = event.key() == Key.Key_Escape
        if not self.recording and not (escape and event.isAutoRepeat()):  # a held Esc must not close the dialog too
            super().keyPressEvent(event)
            return
        event.accept()
        if event.key() in MODIFIER_FLAGS:
            self.held, self.let_go = event.modifiers() | MODIFIER_FLAGS[event.key()], 0.0
        if event.isAutoRepeat() or event.key() in MODIFIER_KEYS:
            return
        if escape:
            self.show_hint("")
            self.stop()
        else:
            self.record(event)

    def keyReleaseEvent(self, event):
        # Windows sends no press for the Print key, only the release
        if self.recording and sys.platform == "win32" and event.key() in PRINT_KEYS:
            mods = event.modifiers()
            if time.monotonic() - self.let_go < LET_GO_S:
                mods |= self.held
            self.record(QtGui.QKeyEvent(event.type(), event.key(), mods, event.nativeScanCode(),
                                        event.nativeVirtualKey(), event.nativeModifiers()))
        else:
            if event.key() in MODIFIER_FLAGS:
                self.let_go = time.monotonic()
            super().keyReleaseEvent(event)
