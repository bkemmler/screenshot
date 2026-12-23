"""Windows and macOS hotkeys with the system calls faked, so they run on every platform."""
import ctypes
from ctypes import wintypes

import pytest

from screenshot import hotkeys_mac, hotkeys_win
from screenshot.core import default_settings

HOTKEYS = {"region": "Ctrl+Alt+R", "fullscreen": "Ctrl+Alt+F"}


@pytest.mark.parametrize("module, text, expected", [
    (hotkeys_win, "Ctrl+Alt+R", (0x2 | 0x1, ord("R"))),
    (hotkeys_win, "shift + win + 4", (0x4 | 0x8, ord("4"))),
    (hotkeys_win, "Print", (0, 0x2C)),
    (hotkeys_win, "Alt+f5", (0x1, 0x74)),
    (hotkeys_mac, "Ctrl+Alt+R", (0x1000 | 0x800, 0x0F)),
    (hotkeys_mac, "Cmd+Shift+4", (0x100 | 0x200, 0x15)),
    (hotkeys_mac, "Option+F12", (0x800, 0x6F)),
])
def test_parse(module, text, expected):
    assert module.parse(text) == expected


@pytest.mark.parametrize("module", [hotkeys_win, hotkeys_mac])
@pytest.mark.parametrize("text, reason", [
    ("Ctrl+Hyper+R", "unknown modifier"),
    ("Ctrl+Alt+Nope", "unknown key"),
    ("", "unknown key"),
    ("R", "needs at least one modifier"),
])
def test_parse_invalid(module, text, reason):
    with pytest.raises(ValueError, match=reason):
        module.parse(text)


@pytest.mark.parametrize("module, window, steps", [
    (hotkeys_win, (0x3, ord("W")), (0x3, ord("S"))),
    (hotkeys_mac, (0x1800, 0x0D), (0x1800, 0x01)),
])
def test_default_hotkeys_of_m3(qapp, module, window, steps):
    keys = default_settings()["hotkeys"]
    assert module.parse(keys["window"]) == window and module.parse(keys["steps"]) == steps


@pytest.mark.parametrize("module, ctrl", [(hotkeys_win, 0x2), (hotkeys_mac, 0x1000)])
def test_recorded_key_codes_win_over_the_table(module, ctrl):
    """F-82: signs, and Y/Z on a German Mac keyboard; code 0 is the A key of a Mac."""
    assert module.parse("Ctrl+Y", {"Ctrl+Y": 0x06}) == (ctrl, 0x06)
    assert module.parse("Ctrl++", {"Ctrl++": 0}) == (ctrl, 0)
    assert module.parse("Ctrl+Y", {"Alt+Y": 0x06}) == module.parse("Ctrl+Y")


def test_mac_has_no_print_key():
    with pytest.raises(ValueError, match="unknown key"):
        hotkeys_mac.parse("Print")


# --- Windows ---

def win_hotkeys(qapp, monkeypatch, taken=()):
    calls = []

    def register(hotkey_id, mask, vk):
        calls.append((hotkey_id, mask, vk))
        return hotkeys_win.ERROR_HOTKEY_ALREADY_REGISTERED if vk in taken else 0
    monkeypatch.setattr(hotkeys_win, "_register", register)
    hk = hotkeys_win.Hotkeys(HOTKEYS)
    qapp.removeNativeEventFilter(hk._filter)  # not a Windows event loop here
    return hk, calls


def send(hk, message, wparam, hwnd=None):
    msg = wintypes.MSG(hWnd=hwnd, message=message, wParam=wparam)
    return hk._filter.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(msg))


def test_win_registers_and_fires(qapp, monkeypatch):
    hk, calls = win_hotkeys(qapp, monkeypatch)
    assert hk.errors == [] and calls == [(1, 0x3, ord("R")), (2, 0x3, ord("F"))]
    fired = []
    hk.triggered.connect(fired.append)
    assert send(hk, hotkeys_win.WM_HOTKEY, 2) == (True, 0)
    assert send(hk, hotkeys_win.WM_HOTKEY, 1, hwnd=1234) == (False, 0)  # window message, not ours
    assert send(hk, 0x0100, 1) == (False, 0)  # WM_KEYDOWN
    qapp.processEvents()
    assert fired == ["fullscreen"]


def test_win_close_unregisters(qapp, monkeypatch):
    hk, _ = win_hotkeys(qapp, monkeypatch, taken={ord("F")})
    released = []
    monkeypatch.setattr(hotkeys_win, "_unregister", lambda hotkey_id: released.append(hotkey_id) or 0)
    hk.close()
    assert released == [1] and hk._modes == {}


def test_win_taken_combination_is_reported(qapp, monkeypatch):
    hk, _ = win_hotkeys(qapp, monkeypatch, taken={ord("F")})
    assert hk.errors == ["Ctrl+Alt+F (fullscreen) is already used by another program"]
    assert list(hk._modes.values()) == ["region"]


# --- macOS ---

class FakeCarbon:
    """Stands in for Carbon; `status` maps key codes to the OSStatus RegisterEventHotKey returns."""
    def __init__(self, status):
        self.status, self.registered, self.handler = status, [], None
        self.event_id = None
        self.unregistered, self.installs = [], 0

    def GetApplicationEventTarget(self):
        return 42

    def InstallEventHandler(self, target, handler, _n, _spec, _data, _out):
        self.handler = handler
        self.installs += 1
        return 0

    def RegisterEventHotKey(self, keycode, mask, hotkey_id, _target, options, _ref):
        self.registered.append((keycode, mask, hotkey_id.id, options))
        return self.status.get(keycode, 0)

    def GetEventParameter(self, _event, _name, _type, _actual, _size, _out_size, data):
        data._obj.signature, data._obj.id = self.event_id
        return 0

    def UnregisterEventHotKey(self, ref):
        self.unregistered.append(ref)
        return 0


def mac_hotkeys(monkeypatch, status=None):
    carbon = FakeCarbon(status or {})
    monkeypatch.setattr(hotkeys_mac, "_load_carbon", lambda: carbon)
    monkeypatch.setattr(hotkeys_mac, "_handler", None)
    monkeypatch.setattr(hotkeys_mac, "_active", None)
    return hotkeys_mac.Hotkeys(HOTKEYS), carbon


def test_mac_registers_exclusively_and_fires(qapp, monkeypatch):
    hk, carbon = mac_hotkeys(monkeypatch)
    assert hk.errors == []
    assert carbon.registered == [(0x0F, 0x1800, 1, 1), (0x03, 0x1800, 2, 1)]
    fired = []
    hk.triggered.connect(fired.append)
    carbon.event_id = (hotkeys_mac.SIGNATURE, 1)
    assert hk._on_event(None, None, None) == 0
    carbon.event_id = (0, 2)  # someone else's hotkey
    assert hk._on_event(None, None, None) == hotkeys_mac.EVENT_NOT_HANDLED_ERR
    qapp.processEvents()
    assert fired == ["region"]


def test_mac_close_unregisters_and_keeps_the_one_handler(qapp, monkeypatch):
    hk, carbon = mac_hotkeys(monkeypatch, {0x03: hotkeys_mac.EVENT_HOTKEY_EXISTS_ERR})
    refs = list(hk._refs)
    hk.close()
    assert carbon.unregistered == refs and len(refs) == 1
    assert hk._modes == {} and hk._refs == []
    carbon.event_id = (hotkeys_mac.SIGNATURE, 1)
    assert carbon.handler(None, None, None) == hotkeys_mac.EVENT_NOT_HANDLED_ERR  # paused (F-82)
    new = hotkeys_mac.Hotkeys({"steps": "Ctrl+Alt+S"})
    fired = []
    new.triggered.connect(fired.append)
    assert carbon.installs == 1 and carbon.handler(None, None, None) == 0  # it serves the new ones
    qapp.processEvents()
    assert fired == ["steps"]


def test_mac_conflicts_are_reported(qapp, monkeypatch):
    hk, _ = mac_hotkeys(monkeypatch, {0x0F: hotkeys_mac.EVENT_HOTKEY_EXISTS_ERR,
                                      0x03: hotkeys_mac.EVENT_INTERNAL_ERR})
    assert hk.errors[0] == "Ctrl+Alt+R (region) is already used by another program"
    assert "refused by macOS" in hk.errors[1]
    assert hk._modes == {}


def test_mac_handler_error_is_logged_not_raised(qapp, monkeypatch, caplog):
    hk, carbon = mac_hotkeys(monkeypatch)
    carbon.event_id = None  # unpacking fails inside the callback
    assert hk._on_event(None, None, None) == hotkeys_mac.EVENT_NOT_HANDLED_ERR
    assert "hotkey event handler failed" in caplog.text
