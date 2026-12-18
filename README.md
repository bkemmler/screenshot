# screenshot

Snagit-like capture tool for Linux (X11), macOS and Windows.
**Status: milestone M2 (version 0.2.0):** tray icon, reserved global hotkeys, region and
fullscreen capture, automatic saving, settings file and log, built for all three platforms
by GitHub Actions. Window capture, step recording, the editor and the settings dialog follow
in later milestones.

## Download and start

Each release has one zip per platform: `screenshot_vX.Y.Z_linux.zip`, `..._macos.zip`,
`..._windows.zip`. Unpack it anywhere (no installation, no admin rights) and start the
program. It runs as a tray icon (Windows: notification area, macOS: menu bar, no Dock icon).
The builds are **not signed**, so each system asks once for confirmation.

**Windows**

1. Unpack the zip, open the folder `screenshot`, double-click `screenshot.exe`.
2. SmartScreen shows "Windows protected your PC": click **More info**, then **Run anyway**.
   If the zip itself is blocked: right-click the zip > Properties > tick **Unblock** > OK,
   then unpack again.
3. A company-managed PC may block unsigned programs completely (AppLocker, Defender
   policies). Then nothing starts, or an error names the policy; report the message.

**macOS** (Apple Silicon, macOS 14 Sonoma or newer; Qt 6.12 needs macOS 14)

1. Unpack the zip (double-click) and move `screenshot.app` to `Applications` or anywhere else.
2. First start: right-click `screenshot.app` > **Open** > **Open**. On macOS 15 and later
   this may only show a warning; then open System Settings > Privacy & Security, scroll
   down and click **Open Anyway** next to the message about `screenshot`.
3. If macOS says the app "is damaged", remove the download quarantine in Terminal:
   `xattr -dr com.apple.quarantine /path/to/screenshot.app`
4. **Screen Recording permission:** without it, captures show only the desktop
   background. On the first start macOS asks; otherwise screenshot shows a warning. Allow
   it in System Settings > Privacy & Security > Screen Recording (macOS 15+: "Screen &
   System Audio Recording"), then quit and restart screenshot. Because the build is not
   signed, macOS may ask again after each new version.

**Linux** (X11 only; under Wayland the program shows a message and exits)

```bash
unzip screenshot_vX.Y.Z_linux.zip
./screenshot/screenshot
```

The Linux build is made on Ubuntu 22.04 and needs glibc 2.35 or newer.

## Run from source

Requires [uv](https://docs.astral.sh/uv/) (installs Python 3.13 and the dependencies into
`.venv/`). From the project folder:

```bash
uv run python -m screenshot
```

A tray icon appears; its menu offers Region, Fullscreen, the version number and Quit. The
program keeps running in the background until you choose Quit (or press `Ctrl+C` in the
terminal).

## Hotkeys

| Default | Action |
|---|---|
| `Ctrl+Alt+R` | Region: drag a rectangle on the frozen screen image. `Esc` or right click cancels. |
| `Ctrl+Alt+F` | Fullscreen: with one screen, captured at once. With several, all screens freeze and dim; the one under the pointer shows a red border, click it to capture it. `Esc` or right click cancels. |

On macOS `Ctrl` is the Control key and `Alt` the Option key, so the defaults are
`Control+Option+R` and `Control+Option+F`.

The hotkeys are reserved with the system: X11 `XGrabKey`, Windows `RegisterHotKey`,
macOS `RegisterEventHotKey` (needs no Accessibility permission). If another program already
holds a combination, a warning dialog names it, the log records it, and the program keeps
running with the remaining hotkeys and the tray menu. Change the combination in the
settings file and restart.

On Linux the capture starts when the hotkey's main key is released; on Windows and macOS
when it is pressed.

Limits of the conflict check: on macOS only programs that reserve a combination
exclusively are detected; a combination used by another program in shared mode, or by a
macOS system shortcut, is not reported and then triggers both. Since macOS 15 a shortcut
must contain `Ctrl` or `Cmd`; `Alt`/`Option` (with or without `Shift`) alone is refused.

## Output

Every capture is saved immediately and unchanged as PNG in the capture folder
(default: `screenshot` inside your Pictures folder, e.g. `C:\Users\you\Pictures\screenshot`
or `~/Pictures/screenshot`):

```
YYYY-MM-DD_HH-MM-SS_region.png
YYYY-MM-DD_HH-MM-SS_fullscreen.png
```

A second capture within the same second gets `_2`, `_3`, ...; no file is ever overwritten
or deleted. The image is also put on the clipboard and shown in a preview window. The mouse
pointer is not part of the image.

## Settings and log

Both live in one folder in the user profile, outside the program folder, so they survive
an update:

| Platform | Folder |
|---|---|
| Linux | `~/.config/screenshot/` |
| Windows | `%LOCALAPPDATA%\screenshot\` (e.g. `C:\Users\you\AppData\Local\screenshot\`) |
| macOS | `~/Library/Preferences/screenshot/` |

`settings.json` (UTF-8) is created with the defaults on the first run:

```json
{
  "capture_dir": "/home/you/Pictures/screenshot",
  "hotkeys": {
    "region": "Ctrl+Alt+R",
    "fullscreen": "Ctrl+Alt+F"
  }
}
```

- `capture_dir`: absolute path, `~` is allowed.
- Hotkeys: modifiers joined with `+`, then one key. Modifiers: `Ctrl`, `Alt`, `Shift`,
  `Super` (also `Win`, `Meta`; on macOS also `Cmd`, `Option`). Keys: a letter or digit
  (needs a modifier), `F1` to `F12`, `Space`; Windows also `F13` to `F24` and `Print`;
  Linux any X keysym name. On macOS letters mean key positions of the US layout (on a
  German keyboard `Y` is the key labelled Z).

A missing or unreadable file, or an invalid value, falls back to the defaults and is
logged; a broken file is left untouched so you can fix it. Changes take effect after a
restart. A settings dialog follows in M5.

`screenshot.log` (UTF-8; from source also printed to the terminal): start with version,
Qt and platform details, every screen with geometry and scale factor, every grab with the
pixmap size, scale factor and a hint whether the image is blank, every capture with file
name, all errors with the full traceback, including unhandled errors and Qt warnings.
When reporting a problem, send this file.

## Build and release

GitHub Actions (`.github/workflows/release.yml`) builds on Ubuntu, macOS and Windows: tests,
PyInstaller build (`screenshot.spec`, one folder; macOS a `.app`), a start test of the
built program, then the zip.

- **Release:** set `VERSION`, commit, then tag and push. The tag must equal `v` + `VERSION`,
  otherwise the build fails.

  ```bash
  git tag v0.2.0
  git push origin v0.2.0
  ```

  The zips appear under Releases.
- **Test build without a release:** GitHub > Actions > release > Run workflow. The zips are
  attached to the workflow run as artifacts (kept 90 days at most).

Local build (for the current platform only):

```bash
uv run pyinstaller --noconfirm screenshot.spec
uv run pytest -q tests/frozen_check.py   # starts the built program offscreen
```

## Known limits

- Unsigned builds (see above). The macOS build is for Apple Silicon with macOS 14 or newer.
- Linux: holding a hotkey down triggers it repeatedly (X key autorepeat).
- macOS: the live menu bar may stay above the region overlay, so a drag cannot start there.
- A region lies within one screen. Mixed scale factors on several monitors are untested.
- The preview window is a placeholder for the editor (M4).
- The tray icon is a generic system icon.

## Tests

```bash
uv run pytest
```

The tests need no display (Qt `offscreen` platform, set inside the tests). They cover file
names and collisions, HiDPI cropping, settings load/save/broken file, hotkey parsing for all
three platforms, the X11 grab logic against a fake X display, the Windows and macOS
registration and event handling with faked system calls, and the capture flow with
simulated mouse and keyboard input. Real captures, the tray icon and real hotkeys are
checked by hand.

## Prototype

`prototype.py` is the throwaway feasibility prototype (see `Machbarkeit.md`). It is kept for
reference only and is not part of the app.
