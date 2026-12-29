"""install-mac.sh (F-87) with stand-ins for the macOS commands; tests/install_mac_check.py is the
counterpart with the real ones on a Mac. Whatever fails, the installed version must stay."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="a bash script for macOS")

SCRIPT = Path(__file__).resolve().parent.parent / "install-mac.sh"
REPO = "https://github.com/bkemmler/screenshot"

# Each stand-in logs its call. $FAIL lists what fails: a command name, or for mv the target's name.
HEAD = """#!/bin/bash
echo "{name} $*" >> "$STATE/calls"
last="${{!#}}"
case " $FAIL " in *" {name} "*) echo "{name} refused" >&2; exit 1;; esac
"""
STUBS = {
    "uname": 'echo "${UNAME:-Darwin}"',
    "sysctl": 'echo "${ARM:-1}"',
    "sw_vers": 'echo "${MACOS:-26.1}"',
    "curl": """case "$*" in
  *url_effective*) printf '%s' "$LATEST";;
  *) case " $FAIL " in *" download "*) exit 22;; esac
     while [ "$1" != -o ]; do shift; done; echo dmg > "$2";;
esac""",
    # the mounted image holds the new app
    "hdiutil": """[ "$1" = attach ] || exit 0
while [ "$1" != -mountpoint ]; do shift; done
/bin/mkdir -p "$2/screenshot.app/Contents"
printf '%s\\n' "CFBundleIdentifier $NEW_ID" "CFBundleShortVersionString $NEW_VERSION" > "$2/screenshot.app/Contents/Info.plist"
""",
    "ditto": '/bin/cp -R "$1" "$2"',
    "codesign": "",
    "plutil": """[ -f "$last" ] || exit 1
while read -r key value; do [ "$key" = "$2" ] && echo "$value"; done < "$last"
exit 0""",
    "xattr": '[ "$1" != -p ] || case " $FAIL " in *" quarantine "*) exit 0;; *) exit 1;; esac',
    "pgrep": '[ -f "$STATE/running" ]',
    "osascript": 'case " $FAIL " in *" quit "*) ;; *) /bin/rm -f "$STATE/running";; esac',
    "pkill": "exit 1",
    "sleep": "",
    "tccutil": "",
    "open": "",
    "mv": """case " $FAIL " in *" mv:${last##*/} "*) echo "Operation not permitted" >&2; exit 1;; esac
[ "$HANG" != "${last##*/}" ] || [ -f "$STATE/hanging" ] || { : > "$STATE/hanging"; /bin/sleep 30; }
/bin/mv "$@" """,
}


class Mac:
    def __init__(self, tmp):
        self.state, self.apps, self.home, bin_ = (tmp / d for d in ("state", "Applications", "home", "bin"))
        for d in (self.state, self.apps, self.home, bin_, tmp / "tmp"):
            d.mkdir()
        self.tmp = tmp / "tmp"
        for name, body in STUBS.items():
            (bin_ / name).write_text(HEAD.format(name=name) + body + "\n", encoding="utf-8")
            (bin_ / name).chmod(0o755)
        text = SCRIPT.read_text(encoding="utf-8")
        assert text.count('APPS="/Applications"') == 1
        self.script = text.replace('APPS="/Applications"', f'APPS="{self.apps}"')
        self.app, self.old = self.apps / "screenshot.app", self.apps / ".screenshot.app.old"
        self.env = {"PATH": f"{bin_}:{os.environ['PATH']}", "HOME": str(self.home), "TMPDIR": str(self.tmp),
                    "STATE": str(self.state), "FAIL": "", "HANG": "", "LATEST": f"{REPO}/releases/tag/v1.16.0",
                    "NEW_ID": "one.mqc.screenshot", "NEW_VERSION": "1.16.0"}

    def install_old(self, folder=None, version="1.15.0"):
        contents = (folder or self.app) / "Contents"
        contents.mkdir(parents=True)
        (contents / "Info.plist").write_text(
            f"CFBundleIdentifier one.mqc.screenshot\nCFBundleShortVersionString {version}\n", encoding="utf-8")

    def run(self, **env):
        """As in the README: bash reads the script from its standard input."""
        done = subprocess.run(["/bin/bash"], input=self.script, env={**self.env, **env}, capture_output=True,
                              text=True, encoding="utf-8", timeout=60)
        assert done.stderr == ""  # everything goes through the log
        return done.returncode, done.stdout

    def version(self):
        plist = self.app / "Contents" / "Info.plist"
        return plist.read_text(encoding="utf-8").split()[-1] if plist.exists() else None

    def calls(self, name):
        text = (self.state / "calls").read_text(encoding="utf-8")
        return [line for line in text.splitlines() if line.split()[0] == name]

    def clean(self):
        """No leftovers beside the app and in the temporary folder."""
        return [p.name for p in self.apps.iterdir()] in (["screenshot.app"], []) and not list(self.tmp.iterdir())


@pytest.fixture
def mac(tmp_path):
    return Mac(tmp_path)


def test_first_installation(mac):
    code, out = mac.run()
    assert code == 0, out
    assert mac.version() == "1.16.0" and mac.clean()
    assert mac.calls("tccutil") == [] and mac.calls("osascript") == []  # no old permissions, nothing running
    assert mac.calls("open") == [f"open {mac.app}"] and "Input Monitoring" in out
    assert f"{REPO}/releases/download/v1.16.0/screenshot_v1.16.0_macos.dmg" in mac.calls("curl")[1]
    log = (mac.home / "Library" / "Logs" / "screenshot-install.log").read_text(encoding="utf-8")
    assert log == out


def test_update_of_a_running_app(mac):
    mac.install_old()
    (mac.state / "running").touch()
    code, out = mac.run()
    assert code == 0, out
    assert mac.version() == "1.16.0" and mac.clean()
    assert mac.calls("osascript") == ['osascript -e quit app id "one.mqc.screenshot"'] and mac.calls("pkill") == []
    assert [c.split()[2:] for c in mac.calls("tccutil")] == [
        [s, "one.mqc.screenshot"] for s in ("ScreenCapture", "Accessibility", "ListenEvent")]
    order = [line.split()[0] for line in (mac.state / "calls").read_text(encoding="utf-8").splitlines()]
    assert order.index("codesign") < order.index("xattr") < order.index("osascript") < order.index("mv") \
        < order.index("tccutil") < order.index("open")


def test_without_write_access_it_uses_the_folder_of_the_user(mac):
    """The client's Mac: no administrator. Later updates stay there, also with write access."""
    own = mac.home / "Applications"
    mac.apps.chmod(0o555)
    code, out = mac.run()
    mac.apps.chmod(0o755)
    assert code == 0 and f"no write access to {mac.apps}, using {own}" in out, out
    mac.app = own / "screenshot.app"
    assert mac.version() == "1.16.0" and mac.calls("tccutil") == [] and mac.calls("open") == [f"open {mac.app}"]
    code, out = mac.run(LATEST=f"{REPO}/releases/tag/v1.17.0", NEW_VERSION="1.17.0")
    assert code == 0 and mac.version() == "1.17.0" and len(mac.calls("tccutil")) == 3, out
    assert [p.name for p in own.iterdir()] == ["screenshot.app"] and not list(mac.apps.iterdir())


def test_no_second_copy_beside_one_it_may_not_change(mac):
    mac.install_old()
    mac.apps.chmod(0o555)
    code, out = mac.run()
    mac.apps.chmod(0o755)
    assert code == 1 and "Ask an administrator" in out and mac.version() == "1.15.0"
    assert not (mac.home / "Applications").exists() and not (mac.state / "calls").read_text().count("curl")


def test_already_current(mac):
    mac.install_old(version="1.16.0")
    (mac.state / "running").touch()
    code, out = mac.run()
    assert code == 0 and "already installed" in out and mac.clean()
    assert len(mac.calls("curl")) == 1 and (mac.state / "running").exists() and mac.calls("open") == []


@pytest.mark.parametrize("env, message", [
    ({"FAIL": "curl"}, "could not reach"),
    ({"LATEST": f"{REPO}/releases"}, "no valid version"),
    ({"LATEST": f"{REPO}/releases/tag/v1.16.0-rc1"}, "no valid version"),
    ({"LATEST": f"{REPO}/releases/tag/v1.16.0/../x"}, "no valid version"),
    ({"FAIL": "download"}, "could not download screenshot_v1.16.0_macos.dmg"),
    ({"FAIL": "hdiutil"}, "could not open"),
    ({"FAIL": "ditto"}, "could not copy"),
    ({"FAIL": "codesign"}, "signature"),
    ({"NEW_ID": "com.example.other"}, "bundle identifier 'com.example.other'"),
    ({"NEW_VERSION": "1.15.9"}, "version '1.15.9'"),
    ({"FAIL": "quarantine"}, "quarantine"),
    ({"FAIL": "quit"}, "still running"),
    ({"FAIL": "mv:.screenshot.app.old"}, "App Management"),
    ({"FAIL": "mv:screenshot.app"}, "App Management"),
    ({"UNAME": "Linux"}, "macOS only"),
    ({"ARM": "0"}, "Apple Silicon"),
    ({"MACOS": "14.7"}, "macOS 15"),
])
def test_a_failure_keeps_the_installed_version(mac, env, message):
    mac.install_old()
    (mac.state / "running").touch()
    code, out = mac.run(**env)
    assert code == 1 and "ERROR" in out and message in out, out
    assert mac.calls("tccutil") == [] and mac.calls("open") == []  # the old permissions stay valid
    if env.get("FAIL") == "mv:screenshot.app":  # this stand-in refuses the way back too: nothing may be deleted
        assert (mac.old / "Contents" / "Info.plist").exists() and f"It is in {mac.old}" in out
    else:
        assert mac.version() == "1.15.0" and mac.clean()


def test_the_old_app_comes_back_if_only_the_new_one_is_refused(mac):
    mac.install_old()
    refuse = 'case "$1" in *.new) echo "Operation not permitted" >&2; exit 1;; esac\n'
    stub = Path(mac.env["PATH"].split(":")[0]) / "mv"
    stub.write_text(stub.read_text(encoding="utf-8").replace("last=", refuse + "last=", 1), encoding="utf-8")
    code, out = mac.run()
    assert code == 1 and "was put back" in out and mac.version() == "1.15.0" and mac.clean()


def test_the_old_app_comes_back_after_an_interruption(mac):
    """Ctrl+C between the two renames: the terminal sends SIGINT to the whole process group."""
    mac.install_old()
    proc = subprocess.Popen(["/bin/bash", "-c", mac.script], env={**mac.env, "HANG": "screenshot.app"},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                            # Python-started children may ignore SIGINT; a terminal's do not
                            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    for _ in range(200):
        if (mac.state / "hanging").exists():
            break
        time.sleep(0.05)
    assert mac.version() is None  # moved away, the new one not yet there
    os.killpg(proc.pid, signal.SIGINT)
    out = proc.communicate(timeout=20)[0].decode()
    assert proc.returncode != 0 and mac.version() == "1.15.0" and mac.clean(), out
    assert "was put back" in (mac.home / "Library/Logs/screenshot-install.log").read_text(encoding="utf-8")


def test_a_killed_update_is_repaired_by_the_next_run(mac):
    mac.install_old(folder=mac.old)  # killed between the two renames, no cleanup
    code, out = mac.run()
    assert code == 0 and mac.version() == "1.16.0" and mac.clean() and len(mac.calls("tccutil")) == 3


def test_a_truncated_download_runs_nothing(mac):
    full = mac.script
    for end in range(0, len(full.rstrip()) - 1, 97):
        # bytes: the syntax errors of macOS' bash 3.2 are not always valid UTF-8
        subprocess.run(["/bin/bash"], input=full[:end].encode(), env=mac.env, capture_output=True, timeout=20)
    assert not (mac.state / "calls").exists() and not list(mac.apps.iterdir())


def test_never_switches_gatekeeper_off(mac):
    code = "\n".join(line for line in mac.script.splitlines() if not line.lstrip().startswith("#"))
    assert "spctl" not in code and "pkill" not in code and "sudo " not in code.replace("without sudo", "")
