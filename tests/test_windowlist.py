"""Window geometry for the window mode: frame extents and the X11 walk against a fake display."""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QRect

from screenshot.windowlist import frame_rect, x11_windows

X = pytest.importorskip("Xlib.X")  # python-xlib is installed on Linux only
from Xlib import error  # noqa: E402


def test_frame_rect_adds_title_bar_and_border():
    # Muffin: client at 105,130, frame 5 px left/right/bottom, 25 px title bar
    assert frame_rect(105, 130, 400, 300, [5, 5, 25, 5], [0] * 4) == QRect(100, 105, 410, 330)


def test_frame_rect_removes_client_side_shadow():
    # GTK client-side decorations: no WM frame, 20 px invisible shadow all round
    assert frame_rect(0, 0, 440, 340, [0] * 4, [20, 20, 20, 20]) == QRect(20, 20, 400, 300)


class FakeWindow:
    def __init__(self, d, wid, props, geo=(0, 0, 0, 0), viewable=True, gone=False):
        self.d, self.wid, self.props, self.geo, self.viewable, self.gone = d, wid, props, geo, viewable, gone

    def get_full_property(self, atom, _type):
        value = self.props.get(atom)
        return SimpleNamespace(value=value) if value is not None else None

    def get_attributes(self):
        if self.gone:
            raise error.BadWindow.__new__(error.BadWindow)
        return SimpleNamespace(map_state=X.IsViewable if self.viewable else X.IsUnmapped)

    def get_geometry(self):
        return SimpleNamespace(width=self.geo[2], height=self.geo[3])

    def translate_coords(self, src, _x, _y):  # called on the root with the client as source
        return SimpleNamespace(x=src.geo[0], y=src.geo[1])


class FakeDisplay:
    def __init__(self, clients, stacking):
        self.windows = {wid: FakeWindow(self, wid, **kw) for wid, kw in clients.items()}
        self.root = FakeWindow(self, 1, {"_NET_CLIENT_LIST_STACKING": stacking})

    def screen(self):
        return SimpleNamespace(root=self.root)

    def intern_atom(self, name):
        return name  # the fake stores properties by name

    def create_resource_object(self, _kind, wid):
        return self.windows[wid]


def test_x11_topmost_first_with_frames_skipping_hidden_own_and_closed():
    d = FakeDisplay({
        10: dict(props={"_NET_FRAME_EXTENTS": [1, 1, 20, 1]}, geo=(10, 30, 100, 50)),
        11: dict(props={}, geo=(0, 0, 800, 600), viewable=False),  # minimised / other workspace
        12: dict(props={"_NET_WM_PID": [4242]}, geo=(5, 5, 50, 50)),  # our own preview window
        13: dict(props={}, gone=True),  # closed meanwhile
        14: dict(props={"_GTK_FRAME_EXTENTS": [10, 10, 10, 10]}, geo=(200, 200, 120, 120)),
    }, stacking=[10, 11, 12, 13, 14])  # bottom to top
    assert x11_windows(d, 4242) == [QRect(210, 210, 100, 100), QRect(9, 10, 102, 71)]


def test_x11_without_client_list():
    assert x11_windows(FakeDisplay({}, stacking=None), 1) == []
