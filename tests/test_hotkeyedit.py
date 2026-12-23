"""Recording a hotkey by pressing the keys (F-82); the cases of the self-test of Clipboard's
hotkey_recorder.py, for all three platforms on every platform."""
import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from screenshot import hotkeyedit
from screenshot.hotkeyedit import HotkeyEdit, hotkey_from_event

Qt = QtCore.Qt
Key, Mod = Qt.Key, Qt.KeyboardModifier
CTRL, ALT, SHIFT, META, NONE = (Mod.ControlModifier, Mod.AltModifier, Mod.ShiftModifier, Mod.MetaModifier,
                                Mod.NoModifier)


def key_event(key, mods=NONE, vk=0, native_mods=0, repeat=False, kind=QtCore.QEvent.Type.KeyPress):
    return QtGui.QKeyEvent(kind, key, mods, 0, vk, native_mods, "", repeat)


@pytest.mark.parametrize("platform, key, mods, text", [
    ("linux", Key.Key_S, CTRL | ALT, "Ctrl+Alt+S"),
    ("linux", Key.Key_1, META | SHIFT, "Super+Shift+1"),
    ("linux", Key.Key_Plus, CTRL, "Ctrl++"),
    ("linux", Key.Key_ssharp, CTRL | ALT, "Ctrl+Alt+ß"),
    ("linux", Key.Key_F12, NONE, "F12"),
    ("linux", Key.Key_F5, SHIFT, "Shift+F5"),
    ("linux", Key.Key_Print, NONE, "Print"),
    ("linux", Key.Key_SysReq, ALT, "Alt+Print"),
    ("linux", Key.Key_Print, SHIFT, "Shift+Print"),
    ("darwin", Key.Key_S, META | ALT, "Ctrl+Alt+S"),  # Qt swaps Cmd and Control on macOS
    ("darwin", Key.Key_S, CTRL | SHIFT, "Cmd+Shift+S"),
    ("darwin", Key.Key_C, META, "Ctrl+C"),  # Control+C copies nothing on a Mac
    ("darwin", Key.Key_V, CTRL | SHIFT, "Cmd+Shift+V"),
    ("win32", Key.Key_S, META | SHIFT, "Win+Shift+S"),
    ("win32", Key.Key_At, CTRL | ALT, "Ctrl+Alt+Q"),  # AltGr+Q: the key counts, not the @
    ("win32", Key.Key_C, CTRL | SHIFT, "Ctrl+Shift+C"),  # the terminal's only on Linux
])
def test_usable_hotkeys(monkeypatch, platform, key, mods, text):
    monkeypatch.setattr(hotkeyedit, "windows_character", lambda vk: vk)
    vk = ord(text[-1])
    assert hotkey_from_event(key_event(key, mods, vk), platform) == (text, "")


@pytest.mark.parametrize("platform, key, mods, native_mods, reason", [
    ("linux", Key.Key_S, NONE, 0, "S is used for typing. Add Ctrl, Alt or Super."),
    ("win32", Key.Key_S, SHIFT, 0, "Shift+S is used for typing. Add Ctrl, Alt or Win."),
    ("linux", Key.Key_C, CTRL, 0, "Ctrl+C is needed for copy and paste."),
    ("win32", Key.Key_X, CTRL, 0, "Ctrl+X is needed for copy and paste."),
    ("darwin", Key.Key_V, CTRL, 0, "Cmd+V is needed for copy and paste."),
    ("linux", Key.Key_V, CTRL | SHIFT, 0, "Ctrl+Shift+V is needed for copy and paste."),
    ("linux", Key.Key_Home, CTRL, 0, "cannot be used"),
    ("linux", Key.Key_Space, CTRL, 0, "cannot be used"),
    ("linux", Key.Key_Return, CTRL, 0, "cannot be used"),
    ("linux", Key.Key_F13, CTRL, 0, "cannot be used"),
    ("linux", Key.Key_Dead_Circumflex, CTRL, 0, "cannot be used"),
    ("linux", Key.Key_1, CTRL | Mod.KeypadModifier, 0, "cannot be used"),
    ("linux", Key.Key_At, CTRL, hotkeyedit.MOD5, "cannot be used"),  # AltGr
    ("darwin", Key.Key_Print, NONE, 0, "or F1 to F12."),  # no such key on a Mac
])
def test_refused_hotkeys(monkeypatch, platform, key, mods, native_mods, reason):
    monkeypatch.setattr(hotkeyedit, "windows_character", lambda vk: vk)
    assert reason in hotkey_from_event(key_event(key, mods, int(key) & 0xFF, native_mods), platform)[1]


@pytest.fixture
def edit(qapp, monkeypatch):
    """The field in a window, recording as on Linux; `Ctrl+Alt+Q` is refused by the owner."""
    monkeypatch.setattr(hotkeyedit, "hotkey_from_event", lambda e: hotkey_from_event(e, "linux"))
    window = QtWidgets.QDialog()
    box = QtWidgets.QVBoxLayout(window)
    e = HotkeyEdit("Region shortcut", "Ctrl+Alt+R", None, "Ctrl+Alt+R",
                   lambda text, _code: "taken" if text == "Ctrl+Alt+Q" else "")
    for w in (QtWidgets.QLineEdit(), e, e.reset, e.hint):
        box.addWidget(w)
    window.show()
    yield e
    window.close()


def click(edit):
    QtTest.QTest.mouseClick(edit, Qt.MouseButton.LeftButton)


def test_first_complete_combination_counts(edit, qapp):
    qapp.sendEvent(edit, key_event(Key.Key_X, CTRL | ALT))
    assert edit.spec == "Ctrl+Alt+R" and edit.code is None  # not recording yet
    click(edit)
    assert edit.recording and edit.text() == ""
    qapp.sendEvent(edit, key_event(Key.Key_Control, CTRL))
    assert edit.recording
    qapp.sendEvent(edit, key_event(Key.Key_X, CTRL | ALT, vk=0x78))
    assert not edit.recording and edit.text() == edit.spec == "Ctrl+Alt+X" and edit.codes() == {"Ctrl+Alt+X": 0x78}
    qapp.sendEvent(edit, key_event(Key.Key_Y, CTRL | ALT))
    assert edit.spec == "Ctrl+Alt+X"


def test_refused_combination_shows_a_hint_and_recording_goes_on(edit, qapp):
    click(edit)
    qapp.sendEvent(edit, key_event(Key.Key_S))
    assert edit.recording and edit.hint.isVisible() and "used for typing" in edit.hint.text()
    qapp.sendEvent(edit, key_event(Key.Key_Q, CTRL | ALT))
    assert edit.recording and edit.hint.text() == "taken" and edit.spec == "Ctrl+Alt+R"
    qapp.sendEvent(edit, key_event(Key.Key_F6))
    assert edit.spec == "F6" and not edit.hint.isVisible()


def test_escape_cancels_the_recording_not_the_dialog(edit, qapp):
    click(edit)
    qapp.sendEvent(edit, key_event(Key.Key_Escape))
    qapp.sendEvent(edit, key_event(Key.Key_Escape, repeat=True))  # still held
    assert not edit.recording and edit.text() == "Ctrl+Alt+R" and edit.window().isVisible()
    qapp.sendEvent(edit, key_event(Key.Key_Escape))
    assert not edit.window().isVisible()


def test_leaving_the_field_keeps_the_old_hotkey(edit, qapp):
    qapp.sendEvent(edit, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusIn, Qt.FocusReason.OtherFocusReason))
    assert not edit.recording
    qapp.sendEvent(edit, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusIn, Qt.FocusReason.TabFocusReason))
    assert edit.recording
    qapp.sendEvent(edit, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusOut, Qt.FocusReason.TabFocusReason))
    assert not edit.recording and edit.text() == "Ctrl+Alt+R"


def test_shortcuts_of_the_window_wait_while_recording(edit, qapp):
    override = key_event(Key.Key_S, ALT, kind=QtCore.QEvent.Type.ShortcutOverride)
    click(edit)
    override.ignore()
    qapp.sendEvent(edit, override)
    assert override.isAccepted()


def test_reset_brings_the_default_back(edit, qapp):
    click(edit)
    qapp.sendEvent(edit, key_event(Key.Key_F6, vk=99))
    edit.reset.click()
    assert edit.text() == edit.spec == "Ctrl+Alt+R" and edit.code is None


def test_windows_records_print_on_release(edit, qapp, monkeypatch):
    release = QtCore.QEvent.Type.KeyRelease
    click(edit)
    qapp.sendEvent(edit, key_event(Key.Key_S, kind=release))
    assert edit.recording
    monkeypatch.setattr(hotkeyedit.sys, "platform", "win32")
    qapp.sendEvent(edit, key_event(Key.Key_Print, kind=release))
    assert edit.spec == "Print" and not edit.recording


@pytest.mark.parametrize("pause, text", [(0.1, "Ctrl+Shift+Print"), (2, "Print")])
def test_windows_print_keeps_modifiers_released_just_before(edit, qapp, monkeypatch, pause, text):
    release = QtCore.QEvent.Type.KeyRelease
    now = [100.0]
    monkeypatch.setattr(hotkeyedit.sys, "platform", "win32")
    monkeypatch.setattr(hotkeyedit.time, "monotonic", lambda: now[0])
    click(edit)
    qapp.sendEvent(edit, key_event(Key.Key_Control))
    qapp.sendEvent(edit, key_event(Key.Key_Shift, CTRL))
    qapp.sendEvent(edit, key_event(Key.Key_Control, SHIFT, kind=release))
    qapp.sendEvent(edit, key_event(Key.Key_Shift, kind=release))
    now[0] += pause
    qapp.sendEvent(edit, key_event(Key.Key_Print, kind=release))
    assert edit.spec == text


def test_leaving_the_field_hides_the_hint_and_moves_nothing(edit, qapp):
    below = QtWidgets.QPushButton("Save")
    edit.window().layout().addWidget(below)
    click(edit)
    qapp.sendEvent(edit, key_event(Key.Key_S))
    qapp.processEvents()
    place = below.geometry()
    qapp.sendEvent(edit, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusOut, Qt.FocusReason.MouseFocusReason))
    qapp.processEvents()
    assert not edit.hint.isVisible() and below.geometry() == place  # a click on it still hits
