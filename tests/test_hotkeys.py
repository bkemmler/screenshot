"""Hotkey parsing and the grab/event logic against a fake X display (no X server needed)."""
import os
from types import SimpleNamespace

import pytest

pytest.importorskip("Xlib")  # python-xlib is installed on Linux only
from Xlib import X, XK, error  # noqa: E402

from screenshot import hotkeys_x11  # noqa: E402
from screenshot.hotkeys_x11 import LOCK_VARIANTS, parse  # noqa: E402
from screenshot.hotkeys_x11 import Hotkeys as X11Hotkeys  # noqa: E402

CTRL_ALT = X.ControlMask | X.Mod1Mask


@pytest.mark.parametrize("text, expected", [
    ("Ctrl+Alt+R", (CTRL_ALT, XK.string_to_keysym("r"))),
    ("ctrl + alt + r", (CTRL_ALT, XK.string_to_keysym("r"))),
    ("Shift+Super+4", (X.ShiftMask | X.Mod4Mask, XK.string_to_keysym("4"))),
    ("Print", (0, XK.string_to_keysym("Print"))),
    ("Alt+f5", (X.Mod1Mask, XK.string_to_keysym("F5"))),
    ("Ctrl+Alt+W", (CTRL_ALT, XK.string_to_keysym("w"))),  # window, M3
    ("Ctrl+Alt+S", (CTRL_ALT, XK.string_to_keysym("s"))),  # steps, M3
])
def test_parse(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize("text, reason", [
    ("Ctrl+Hyper+R", "unknown modifier"),
    ("Ctrl+Alt+Nope", "unknown key"),
    ("Ctrl+Alt+", "unknown key"),
    ("", "unknown key"),
    ("R", "needs at least one modifier"),
])
def test_parse_invalid(text, reason):
    with pytest.raises(ValueError, match=reason):
        parse(text)


def test_parse_recorded_signs():
    """F-82: a recorded sign brings its keysym; for letters the name stays decisive."""
    assert parse("Ctrl++", {"Ctrl++": 0x2B}) == (X.ControlMask, 0x2B)
    assert parse("Ctrl+Alt+R", {"Ctrl+Alt+R": 0x52}) == (CTRL_ALT, XK.string_to_keysym("r"))
    with pytest.raises(ValueError, match="unknown key"):
        parse("Ctrl++")


class FakeDisplay:
    """Stands in for Xlib.display.Display; `taken` holds grabs of 'another program'."""
    taken = set()
    keymap = {XK.string_to_keysym("r"): [(27, 0)], XK.string_to_keysym("f"): [(41, 0)],
              XK.string_to_keysym("1"): [(10, 0)], 0x21: [(10, 1)], 0x28: [(187, 0), (17, 1)]}
    state = 0  # modifiers and active layout

    def query_pointer(self):
        return SimpleNamespace(mask=self.state)

    def __init__(self):
        self.r, self.w = os.pipe()
        self.grabs, self.events = set(), []

    def screen(self):
        return SimpleNamespace(root=self)

    def keysym_to_keycodes(self, keysym):
        """(keycode, index) by index, as Xlib does; index 1 is the sign with Shift. German keyboard:
        '(' is Shift+8 (17), but also a key of its own (187) that the keyboard does not have."""
        return iter(self.keymap.get(keysym, []))

    def grab_key(self, keycode, mods, _owner, _pm, _km, onerror=None):
        if (keycode, mods) in self.taken:
            onerror(error.BadAccess.__new__(error.BadAccess), None)
        else:
            self.grabs.add((keycode, mods))

    def ungrab_key(self, keycode, mods):
        self.grabs.discard((keycode, mods))

    def sync(self):
        pass

    def close(self):
        self.closed = True

    def fileno(self):
        return self.r

    def pending_events(self):
        return len(self.events)

    def next_event(self):
        return self.events.pop(0)


def key(kind, keycode, state):
    return SimpleNamespace(type=kind, detail=keycode, state=state)


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(hotkeys_x11.display, "Display", FakeDisplay)
    FakeDisplay.taken = set()


def test_grab_all_lock_variants(qapp, fake):
    hk = X11Hotkeys({"region": "Ctrl+Alt+R", "fullscreen": "Ctrl+Alt+F"})
    assert hk.errors == []
    assert hk._d.grabs == {(k, CTRL_ALT | lock) for k in (27, 41) for lock in LOCK_VARIANTS}


def test_close_releases_every_grab(qapp, fake):
    hk = X11Hotkeys({"region": "Ctrl+Alt+R", "fullscreen": "Ctrl+Alt+F"})
    d = hk._d
    hk.close()
    assert d.grabs == set() and d.closed and hk._modes == {} and not hk._notifier.isEnabled()


def test_taken_combination_is_reported_and_released(qapp, fake):
    FakeDisplay.taken = {(41, CTRL_ALT | X.Mod2Mask)}  # other program holds it with NumLock
    hk = X11Hotkeys({"region": "Ctrl+Alt+R", "fullscreen": "Ctrl+Alt+F"})
    assert hk.errors == ["Ctrl+Alt+F (fullscreen) is already used by another program"]
    assert all(code == 27 for code, _ in hk._d.grabs)  # partial fullscreen grabs undone


def test_two_names_of_one_key_are_reported(qapp, fake):
    hk = X11Hotkeys({"region": "Ctrl+Shift+1", "steps": "Ctrl+Shift+!"}, {"Ctrl+Shift+!": 0x21})
    assert hk.errors == ["Ctrl+Shift+! (steps) is the same key as for region"]


def test_a_sign_with_shift_grabs_the_pressed_key(qapp, fake):
    hk = X11Hotkeys({"region": "Ctrl+Shift+(", "steps": "Ctrl+Shift+R"}, {"Ctrl+Shift+(": 0x28})
    assert hk.errors == [] and {code for code, _ in hk._d.grabs} == {17, 27}


@pytest.mark.parametrize("state, expected", [(0, {18, 52}), (1 << 13 | X.Mod2Mask, {17, 29})])
def test_the_active_of_two_layouts_decides(qapp, fake, monkeypatch, state, expected):
    """Layouts us,de: '(' is Shift+9 (18) or Shift+8 (17), Z is key 52 or 29."""
    monkeypatch.setattr(FakeDisplay, "keymap", {0x28: [(187, 0), (18, 1), (187, 2), (17, 3)],
                                                XK.string_to_keysym("z"): [(52, 0), (29, 2)]})
    monkeypatch.setattr(FakeDisplay, "state", state)
    hk = X11Hotkeys({"region": "Ctrl+Shift+(", "steps": "Ctrl+Alt+Z"}, {"Ctrl+Shift+(": 0x28})
    assert hk.errors == [] and {code for code, _ in hk._d.grabs} == expected


def test_invalid_and_unmapped_keys_are_reported(qapp, fake):
    hk = X11Hotkeys({"region": "Ctrl+Bogus+R", "fullscreen": "Ctrl+Alt+Q"})
    assert len(hk.errors) == 2
    assert "not a valid shortcut" in hk.errors[0] and "not on this keyboard" in hk.errors[1]


def test_fires_on_release_with_numlock_and_capslock(qapp, fake):
    hk = X11Hotkeys({"region": "Ctrl+Alt+R"})
    fired = []
    hk.triggered.connect(fired.append)
    hk._d.events = [key(X.KeyPress, 27, CTRL_ALT | X.Mod2Mask | X.LockMask | X.Button1Mask)]
    hk._read()
    assert fired == []  # the grab still holds the keyboard
    hk._d.events = [key(X.KeyRelease, 27, X.Mod2Mask)]  # modifiers already let go
    hk._read()
    assert fired == ["region"]
    hk._d.events = [key(X.KeyRelease, 27, CTRL_ALT)]  # release without press
    hk._read()
    assert fired == ["region"]


def test_other_modifiers_do_not_fire(qapp, fake):
    hk = X11Hotkeys({"region": "Ctrl+Alt+R"})
    fired = []
    hk.triggered.connect(fired.append)
    hk._d.events = [key(X.KeyPress, 27, CTRL_ALT | X.ShiftMask), key(X.KeyRelease, 27, 0)]
    hk._read()
    assert fired == []
