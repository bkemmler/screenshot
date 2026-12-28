"""install-mac.sh (F-87) on a Mac with the finished disk image and the real hdiutil, ditto, codesign,
plutil, xattr, tccutil and mv under macOS' own bash 3.2. Only curl (no release exists yet) and open
are stand-ins. It installs into /Applications, so it is meant for the build machine.

Not collected by a plain `pytest` (file name); SCREENSHOT_DMG names the disk image:
    uv run pytest -q -s tests/install_mac_check.py
"""
import os
import plistlib
import subprocess
from pathlib import Path

from screenshot import VERSION

APP = Path("/Applications/screenshot.app")
SCRIPT = Path(__file__).resolve().parent.parent / "install-mac.sh"
CURL = """#!/bin/bash
case "$*" in
  *url_effective*) printf 'https://github.com/bkemmler/screenshot/releases/tag/v%s' "$VERSION";;
  *) while [ "$1" != -o ]; do shift; done
     cp "$SCREENSHOT_DMG" "$2" && xattr -w com.apple.quarantine '0081;00000000;Test;' "$2";;
esac
"""


def installed():
    return plistlib.loads((APP / "Contents" / "Info.plist").read_bytes())["CFBundleShortVersionString"]


def test_install_then_current_then_update(tmp_path):
    assert not APP.exists(), "screenshot is installed here; this check would replace it"
    for name, text in (("curl", CURL), ("open", "#!/bin/bash\n")):
        (tmp_path / name).write_text(text, encoding="utf-8")
        (tmp_path / name).chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", VERSION=VERSION)

    def run():
        done = subprocess.run(["/bin/bash"], input=SCRIPT.read_text(encoding="utf-8"), env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
        print(done.stdout)
        assert done.returncode == 0, done.stdout
        return done.stdout
    assert "installed: none" in run() and installed() == VERSION
    assert "already installed" in run()

    plist = APP / "Contents" / "Info.plist"
    data = plistlib.loads(plist.read_bytes())
    plist.write_bytes(plistlib.dumps({**data, "CFBundleShortVersionString": "0.0.1"}))  # an older version
    assert "installed: 0.0.1" in run() and installed() == VERSION
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(APP)], check=True)
    assert "com.apple.quarantine" not in subprocess.run(["xattr", "-r", str(APP)], capture_output=True, text=True).stdout
    assert not list(APP.parent.glob(".screenshot.app.*"))
    assert "screenshot-install" not in subprocess.run(["mount"], capture_output=True, text=True).stdout  # detached
