"""Autostart entries (F-44) for all three platforms, written into a temporary folder or a fake registry."""
import plistlib
import sys
import types

import pytest

from screenshot import autostart


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Never the real profile: home and XDG config folder point into tmp_path."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    return tmp_path


def test_linux_entry(home):
    exe = "/opt/my tools/screenshot/screenshot"
    assert autostart.read("linux") is None
    autostart.write(exe, "linux")
    path = home / "cfg" / "autostart" / "screenshot.desktop"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("[Desktop Entry]\nType=Application\n")
    assert 'Exec="/opt/my tools/screenshot/screenshot"\n' in text
    assert autostart.read("linux") == autostart.target(exe, "linux")
    autostart.remove("linux")
    assert not path.exists() and autostart.read("linux") is None
    autostart.remove("linux")  # nothing to remove: no error


def test_linux_exec_escaping():
    # Exec rule escapes \ " ` $ inside the quotes, the string rule then doubles each backslash
    assert autostart.target('/a"b$c`d\\e%f', "linux") == '"/a\\\\"b\\\\$c\\\\`d\\\\\\\\e%%f"'


def test_linux_entry_without_xdg_config_home(home, monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert autostart.entry_file("linux") == home / ".config" / "autostart" / "screenshot.desktop"


def test_mac_launch_agent(home):
    exe = "/Applications/screenshot.app/Contents/MacOS/screenshot"
    autostart.write(exe, "darwin")
    path = home / "Library" / "LaunchAgents" / "one.mqc.screenshot.plist"
    assert plistlib.loads(path.read_bytes()) == {"Label": "one.mqc.screenshot", "ProgramArguments": [exe],
                                                 "RunAtLoad": True}
    assert autostart.read("darwin") == autostart.target(exe, "darwin") == exe
    autostart.remove("darwin")
    assert autostart.read("darwin") is None


def test_program(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setenv("APPIMAGE", "/home/u/apps/screenshot.AppImage")
    assert autostart.program() is None  # from source: never, AppImage or not
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    assert autostart.program() == "/home/u/apps/screenshot.AppImage"  # not the /tmp mount
    monkeypatch.delenv("APPIMAGE")
    assert autostart.program() == sys.executable
    monkeypatch.setenv("APPIMAGE", "/home/u/apps/screenshot.AppImage")
    monkeypatch.setattr(sys, "platform", "win32")
    assert autostart.program() == sys.executable


def test_problem():
    assert autostart.problem("/Applications/screenshot.app/Contents/MacOS/screenshot") is None
    assert "temporary copy" in autostart.problem("/private/var/folders/AppTranslocation/x/screenshot")


class FakeKey:
    def __init__(self, store):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def fake_winreg(store):
    def open_key(_root, path, *_):
        if path not in store:
            raise FileNotFoundError(path)
        return FakeKey(store[path])

    def query(key, name):
        if name not in key.store:
            raise FileNotFoundError(name)
        return key.store[name], 1

    def delete(key, name):
        if name not in key.store:
            raise FileNotFoundError(name)
        del key.store[name]

    return types.SimpleNamespace(
        HKEY_CURRENT_USER=0, KEY_SET_VALUE=2, REG_SZ=1, OpenKey=open_key,
        CreateKey=lambda _root, path: FakeKey(store.setdefault(path, {})), QueryValueEx=query,
        SetValueEx=lambda key, name, _r, _t, value: key.store.__setitem__(name, value), DeleteValue=delete)


def test_windows_run_value(monkeypatch):
    store = {}
    monkeypatch.setitem(sys.modules, "winreg", fake_winreg(store))
    exe = r"C:\Users\me\Tools\screenshot\screenshot.exe"
    assert autostart.read("win32") is None
    autostart.write(exe, "win32")
    assert store == {autostart.RUN_KEY: {"screenshot": f'"{exe}"'}}
    assert autostart.read("win32") == autostart.target(exe, "win32")
    autostart.remove("win32")
    assert store[autostart.RUN_KEY] == {} and autostart.read("win32") is None
    autostart.remove("win32")


def test_not_offered_from_source():
    assert autostart.program() is None  # tests run from source
