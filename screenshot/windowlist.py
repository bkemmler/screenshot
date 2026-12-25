"""Geometry of the visible top-level windows for the window mode (F-02).

`list_windows()` returns QRects in native coordinates (X11 root pixels, Windows physical
pixels, macOS points), topmost first, title bar included, without the windows of this
process. core.logical_rect maps them to Qt coordinates.
"""
import os
import sys

from PySide6 import QtCore


def list_windows():
    if sys.platform == "win32":
        return _win32()
    if sys.platform == "darwin":
        return _darwin()
    from Xlib import display
    d = display.Display()
    try:
        return x11_windows(d, os.getpid())
    finally:
        d.close()


def frame_rect(x, y, w, h, net, gtk):
    """Client area at x,y,w,h grown by the WM frame (_NET_FRAME_EXTENTS, title bar) and shrunk
    by client-side shadows (_GTK_FRAME_EXTENTS); both as (left, right, top, bottom)."""
    left, right, top, bottom = (n - g for n, g in zip(net, gtk))
    return QtCore.QRect(x - left, y - top, w + left + right, h + top + bottom)


def x11_windows(d, own_pid):
    """EWMH client list in stacking order; needs a window manager that sets it (Muffin does)."""
    from Xlib import X, error

    root = d.screen().root

    def prop(win, name):
        p = win.get_full_property(d.intern_atom(name), X.AnyPropertyType)
        return list(p.value) if p else []

    rects = []
    for wid in reversed(prop(root, "_NET_CLIENT_LIST_STACKING")):  # bottom to top -> topmost first
        win = d.create_resource_object("window", wid)
        try:
            # IsViewable: mapped with all ancestors, so neither minimised nor on another workspace
            if win.get_attributes().map_state != X.IsViewable or prop(win, "_NET_WM_PID") == [own_pid]:
                continue
            g = win.get_geometry()
            pos = root.translate_coords(win, 0, 0)
            rects.append(frame_rect(pos.x, pos.y, g.width, g.height,
                                    prop(win, "_NET_FRAME_EXTENTS") or [0] * 4,
                                    prop(win, "_GTK_FRAME_EXTENTS") or [0] * 4))
        except error.XError:
            continue  # the window closed while we asked
    return rects


def x11_monitors():
    """Sorted [[x, y, width, height]] in native pixels of the monitors the X server has now (F-85),
    to compare with Qt's list. Raises if the server cannot be asked (e.g. RandR older than 1.5)."""
    from Xlib import display
    from Xlib.ext import randr  # noqa: F401 - Display() loads it by name, which PyInstaller cannot see
    d = display.Display()
    try:
        return sorted([m.x, m.y, m.width_in_pixels, m.height_in_pixels]
                      for m in d.screen().root.xrandr_get_monitors().monitors)
    finally:
        d.close()


def _win32():
    import ctypes
    from ctypes import byref, sizeof, wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    dwm = ctypes.WinDLL("dwmapi")
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [enum_proc, wintypes.LPARAM]
    for name in ("IsWindowVisible", "IsIconic"):
        getattr(user32, name).argtypes = [wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dwm.DwmGetWindowAttribute.restype = ctypes.c_long  # HRESULT
    own, rects, errors = os.getpid(), [], []
    GWL_EXSTYLE, WS_EX_TRANSPARENT = -20, 0x20
    DWMWA_EXTENDED_FRAME_BOUNDS, DWMWA_CLOAKED = 9, 14

    def visit(hwnd, _):
        try:  # exceptions in a ctypes callback would only reach stderr
            pid, cloaked, r = wintypes.DWORD(), wintypes.DWORD(), wintypes.RECT()
            user32.GetWindowThreadProcessId(hwnd, byref(pid))
            if (user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) and pid.value != own
                    and not user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TRANSPARENT  # click-through overlays
                    and dwm.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, byref(cloaked), sizeof(cloaked)) == 0
                    and not cloaked.value  # e.g. windows on another virtual desktop, suspended UWP apps
                    # extended frame bounds: title bar included, invisible resize borders excluded
                    and dwm.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, byref(r), sizeof(r)) == 0
                    and r.right > r.left and r.bottom > r.top):
                rects.append(QtCore.QRect(r.left, r.top, r.right - r.left, r.bottom - r.top))
        except Exception as e:  # noqa: BLE001 - re-raised below with the traceback
            errors.append(e)
            return False
        return True

    ok = user32.EnumWindows(enum_proc(visit), 0)  # Z order, topmost first
    if errors:
        raise errors[0]
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    return rects


def _darwin():
    import Quartz  # pyobjc, installed with pynput

    info = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID) or []  # front to back
    own, rects = os.getpid(), []
    for w in info:
        b = w.get(Quartz.kCGWindowBounds)
        # layer 0: normal windows; menu bar, Dock and status items lie on higher layers
        if (b and w.get(Quartz.kCGWindowLayer) == 0 and w.get(Quartz.kCGWindowOwnerPID) != own
                and w.get(Quartz.kCGWindowAlpha, 1) > 0):
            rects.append(QtCore.QRect(round(b["X"]), round(b["Y"]), round(b["Width"]), round(b["Height"])))
    return rects
