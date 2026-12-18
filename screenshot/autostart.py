"""Autostart at login, per user and without admin rights (F-44).

Linux: a .desktop file in the XDG autostart folder; macOS: a LaunchAgent plist in
~/Library/LaunchAgents; Windows: a value under HKCU\\...\\CurrentVersion\\Run. The entry
holds the absolute path of the running portable program (on Linux the AppImage file), so moving it breaks it:
the settings dialog then reports an entry that points elsewhere, and saving rewrites it.
"""
import os
import plistlib
import re
import sys
from pathlib import Path

NAME = "screenshot"
LABEL = "one.mqc.screenshot"  # LaunchAgent label = bundle identifier (screenshot.spec)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def program():
    """The executable an entry has to start, or None when running from source: an entry for
    `python -m screenshot` would depend on the working folder and the venv, so it is not offered.
    In an AppImage sys.executable lies in a mount under /tmp that changes every start: the
    AppImage runtime sets APPIMAGE to the file itself."""
    if not getattr(sys, "frozen", False):
        return None
    if sys.platform == "linux" and os.environ.get("APPIMAGE"):
        return os.environ["APPIMAGE"]
    return sys.executable


def problem(exe):
    """Why `exe` must not go into an entry, or None."""
    if "/AppTranslocation/" in exe:  # macOS runs an unmoved quarantined app from a random read-only copy
        return ("macOS runs screenshot from a temporary copy. Move screenshot.app with the Finder"
                " (e.g. to Applications), start it from there and try again.")
    if "\n" in exe:
        return "the program path contains a line break"
    return None


def entry_file(platform=sys.platform):
    """File of the entry on Linux and macOS."""
    if platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / f"{NAME}.desktop"


def target(exe, platform=sys.platform):
    """The program as the entry stores it, used to write it and to compare it with the existing one."""
    if platform == "win32":
        return f'"{exe}"'
    if platform == "darwin":
        return exe
    # Desktop Entry spec: quote, escape \ " ` $ for the Exec rule, then double every backslash
    # for the string rule; a literal % is %%
    return '"' + re.sub(r'([\\"`$])', r"\\\1", exe).replace("\\", "\\\\").replace("%", "%%") + '"'


def entry_text(exe, platform=sys.platform):
    """Content of the entry file (Linux, macOS)."""
    if platform == "darwin":
        return plistlib.dumps({"Label": LABEL, "ProgramArguments": [exe], "RunAtLoad": True}).decode("utf-8")
    return ("[Desktop Entry]\nType=Application\nName=screenshot\nComment=Screen capture tool\n"
            f"Exec={target(exe, platform)}\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


def read(platform=sys.platform):
    """The program the existing entry starts (in the form of target()), or None without an entry.
    Raises OSError or ValueError if the entry cannot be read."""
    if platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                return winreg.QueryValueEx(key, NAME)[0]
        except FileNotFoundError:
            return None
    path = entry_file(platform)
    if not path.exists():
        return None
    if platform == "darwin":
        return plistlib.loads(path.read_bytes()).get("ProgramArguments", [None])[0]
    exe = re.search(r"^Exec=(.*)$", path.read_text(encoding="utf-8"), re.MULTILINE)
    return exe.group(1).strip() if exe else ""


def write(exe, platform=sys.platform):
    if platform == "win32":
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, target(exe, platform))
        return
    path = entry_file(platform)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(entry_text(exe, platform), encoding="utf-8")


def remove(platform=sys.platform):
    if platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, NAME)
        except FileNotFoundError:
            pass
        return
    entry_file(platform).unlink(missing_ok=True)
