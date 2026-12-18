# screenshot

Snagit-like capture tool for Linux (X11), macOS and Windows.
**Status: milestone M4 (version 0.4.0):** tray icon, reserved global hotkeys, region, window
and fullscreen capture, step recording (Steps), automatic saving, the editor, settings file
and log, built for all three platforms by GitHub Actions. The settings dialog follows in a
later milestone.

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
5. **Accessibility and Input Monitoring permission** (only for Steps): Steps listens to
   mouse clicks, which macOS allows only with these permissions. Without them the recording
   runs but makes no step images; about 1.5 seconds after the start screenshot shows a
   warning and the log has the line `steps: click listener alive ..., macOS trusted False`.
   Allow screenshot in System Settings > Privacy & Security > **Accessibility** and
   > **Input Monitoring**, then quit and restart screenshot. As with Screen Recording, a new
   unsigned version may need the permission again.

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

A tray icon appears; its menu offers Region, Window, Fullscreen, Steps (Stop steps while
recording), the version number and Quit. The program keeps running in the background until
you choose Quit (or press `Ctrl+C` in the terminal).

## Hotkeys

| Default | Action |
|---|---|
| `Ctrl+Alt+R` | Region: drag a rectangle on the frozen screen image. `Esc` or right click cancels. |
| `Ctrl+Alt+W` | Window: all screens freeze and dim; the window under the pointer is undimmed with a red border, click it to capture it including its title bar. `Esc` or right click cancels. |
| `Ctrl+Alt+F` | Fullscreen: with one screen, captured at once. With several, all screens freeze and dim; the one under the pointer shows a red border, click it to capture it. `Esc` or right click cancels. |
| `Ctrl+Alt+S` | Steps: drag the region to record (as for Region); recording starts at once. Press `Ctrl+Alt+S` again (or tray > Stop steps) to stop. See [Steps](#steps). |

On macOS `Ctrl` is the Control key and `Alt` the Option key, so the defaults are
`Control+Option+R`, `Control+Option+W`, `Control+Option+F` and `Control+Option+S`.

While a selection is open or a Steps recording runs, other capture hotkeys and menu entries
are ignored (logged as `... ignored: ...`; during a recording a tray message says so). The
Steps hotkey still stops the recording.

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
YYYY-MM-DD_HH-MM-SS_window.png
YYYY-MM-DD_HH-MM-SS_fullscreen.png
YYYY-MM-DD_HH-MM-SS_steps/001.png, 002.png, ...
```

A second capture within the same second gets `_2`, `_3`, ...; no file is ever overwritten
or deleted (the only exception is the editor's own `_edited.png`, see [Editor](#editor)).
The unchanged image is also put on the clipboard and opened in the editor. The mouse
pointer is not part of the image.

Window capture details: the window is cut from the frozen screen image, so overlapping
windows in front of it appear in the capture, as on screen. A window reaching over two
screens is cut to the screen you click on. Windows of screenshot itself are not offered.
Every visible top-level window counts, including the desktop background window and panels.

## Steps

Steps records a click-by-click sequence of one region:

1. Press `Ctrl+Alt+S` (or tray > Steps) and drag the region. A red frame appears just
   outside it; the frame is never part of the images, and the applications inside the
   region work normally.
2. Every left or right click inside the region saves an image of the region as it was at
   the moment of the press, before the application reacts. The click position is marked
   with a hollow red ring (the clicked element stays readable) and the step number in a
   badge beside it. Clicks outside the region, keys and scrolling make no image.
3. Press `Ctrl+Alt+S` again or choose tray > Stop steps. A final image without a mark is
   saved, a tray message names the folder, and the editor opens on the first image; page
   through all steps with `< Prev` / `Next >` (see [Editor](#editor)).

Each recording gets its own folder `YYYY-MM-DD_HH-MM-SS_steps/` in the capture folder with
`001.png`, `002.png`, ... in click order; the last file is the final image. The images are
not put on the clipboard.

The frame lies outside the region: if the region touches a screen edge, that side of the
frame is not visible. Click detection uses `pynput` (X11: the RECORD extension; Windows: a
low-level mouse hook; macOS: an event tap, which needs the permissions listed under
[Download and start](#download-and-start)).

## Editor

The editor opens after every capture and after a Steps stop. There is only ever one editor
window: a new capture replaces its content and brings it to the front. It keeps its size
and position until the program ends.

**Tools** (toolbar, or the key in brackets):

| Tool | Use |
|---|---|
| Select (`V`, `Esc`) | Click or rubber-band to select annotations; drag to move; drag the small square handles of a frame, arrow or blur to resize; double-click a text to edit it. |
| Frame (`R`) | Drag a rectangle outline. |
| Arrow (`A`) | Drag from the tail to the tip. |
| Text (`T`) | Click and type; click elsewhere to finish. An empty text is dropped. |
| Number (`N`) | Click to place a numbered circle; the number is one higher than the highest present. |
| Blur (`B`) | Drag over an area to pixelate it in 16 px blocks. The saved image contains only the blocks, the original pixels cannot be restored from it. |
| Crop (`C`) | Drag the part to keep; the rest is greyed out on screen and left out when saving. |

Colour (six fixed colours) and size (three line widths for Frame and Arrow, three font sizes
for Text and Number) are chosen in the toolbar per tool and remembered. With annotations
selected, the choice changes them instead. Blur and Crop have no style.

**Other keys:**

| Key | Action |
|---|---|
| `Ctrl+Z` / `Ctrl+Y` or `Ctrl+Shift+Z` | Undo / redo (everything: add, move, resize, style, delete, text, crop) |
| `Delete`, `Backspace` | Delete the selected annotations |
| `Ctrl+C` | Copy the edited image to the clipboard |
| `Ctrl+S` | Save (enabled after a change) |
| `Ctrl+Shift+S` | Save as PNG or JPG (quality 90) anywhere |
| `PageUp` / `PageDown` | Previous / next step of a Steps recording |

On macOS the platform keys apply (`Cmd` instead of `Ctrl`, `Cmd+Shift+Z` for redo).

**Saving:** the capture file itself is never changed. As soon as an image has annotations,
the editor writes `<capture>_edited.png` next to it (for Steps `001_edited.png` in the steps
folder): when you click Save, and silently when you switch to another image (new capture,
strip, paging) or close the editor or quit. Opening a capture again shows its `_edited.png`
with the annotations merged into the image (they can no longer be moved); further changes
overwrite the same `_edited.png`. An image without annotations gets no `_edited.png`. The
file is written via a temporary file, so a failed save leaves the previous file intact. If a
silent save fails, the editor stays on the image and shows the error; trying again leaves
the image without saving. There is no project format.

**Clipboard:** after a capture the clipboard holds the unchanged image until you press Copy.
Steps images are never put on the clipboard.

**Strip:** below the image the latest 20 captures of the capture folder (newest first;
a Steps recording counts as one entry). Click one to open it.

**Always on top:** toolbar toggle, off by default, remembered in the settings file.

While a capture runs (selection overlay or the capture itself) and during a whole Steps
recording, the editor is hidden so it is not part of the image; it comes back afterwards,
also when you cancel the capture.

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
    "window": "Ctrl+Alt+W",
    "fullscreen": "Ctrl+Alt+F",
    "steps": "Ctrl+Alt+S"
  },
  "steps": {
    "ring": true,
    "number": true
  },
  "editor": {
    "always_on_top": false,
    "frame": {"colour": "#e61e1e", "size": 4},
    "arrow": {"colour": "#e61e1e", "size": 4},
    "text": {"colour": "#e61e1e", "size": 24},
    "number": {"colour": "#e61e1e", "size": 24}
  }
}
```

- `capture_dir`: absolute path, `~` is allowed.
- `steps.ring` / `steps.number`: `true` or `false`; switch the click ring and the step
  number in Steps images on or off independently.
- `editor`: written by the editor itself whenever you change a tool style or Always on
  top (only this key is replaced, the rest of the file stays as it is). `colour` is one of
  `#e61e1e`, `#ffd400`, `#2fb344`, `#1e6fe6`, `#000000`, `#ffffff`; `size` is a line width in
  image pixels (`2`, `4`, `8`) for frame and arrow, a font size in image pixels (`16`, `24`,
  `36`) for text and number.
- Entries missing from an older file (e.g. `window`, `steps` from version 0.2, `editor`
  from 0.3) use their defaults; the file itself is not rewritten at start.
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
name, the number of windows found for window capture, Steps start (region, folder) and
stop (image count), every step with click position and how many milliseconds after the
press the image was taken, every editor save with file name, all errors with the full traceback, including unhandled errors
and Qt warnings.
When reporting a problem, send this file.

## Build and release

GitHub Actions (`.github/workflows/release.yml`) builds on Ubuntu, macOS and Windows: tests,
PyInstaller build (`screenshot.spec`, one folder; macOS a `.app`), a start test of the
built program, then the zip.

- **Release:** set `VERSION`, commit, then tag and push. The tag must equal `v` + `VERSION`,
  otherwise the build fails.

  ```bash
  git tag v0.4.0
  git push origin v0.4.0
  ```

  The zips appear under Releases.
- **Test build without a release:** GitHub > Actions > release > Run workflow. The zips are
  attached to the workflow run as artifacts (kept 90 days at most).

Local build (for the current platform only):

```bash
uv run pyinstaller --noconfirm screenshot.spec
uv run pytest -q tests/frozen_check.py   # starts the built program offscreen, checks pynput is bundled
```

The Linux build pulls in `evdev` (a dependency of `pynput`, unused by screenshot), which
`uv sync` compiles from source; it needs a C compiler and the kernel headers.

## Known limits

- Unsigned builds (see above). The macOS build is for Apple Silicon with macOS 14 or newer.
- Linux: holding a hotkey down triggers it repeatedly (X key autorepeat).
- macOS: the live menu bar may stay above the region overlay, so a drag cannot start there.
- A region lies within one screen. Mixed scale factors on several monitors are untested.
- Window capture on Linux needs a window manager that publishes `_NET_CLIENT_LIST_STACKING`
  (Cinnamon/Muffin, GNOME, KDE, Xfce do).
- Steps: the image is taken when the click reaches screenshot, a few milliseconds after the
  press (logged per step). An application that changes its display already on the press
  may show that change. If the tray menu is drawn by the panel rather than by screenshot
  and lies inside the region, choosing Stop steps there adds one image.
- Quitting during a Steps recording keeps the images so far but writes no final image.
- Editor: line widths and font sizes are in image pixels, so on a HiDPI capture they look
  thinner on screen than on a 100 % capture. Small images are shown at 100 %, never enlarged.
  Text and Number are resized with the size list, not with handles; frames and blur areas
  have handles on two opposite corners only.
- Editor: blur uses fixed 16 px blocks; very large text (above about 40 px) may stay
  guessable. Blur pixelates the captured image only; an annotation under a blur area is
  hidden by it, not pixelated.
- The tray icon is a generic system icon.

## Tests

```bash
uv run pytest
```

The tests need no display (Qt `offscreen` platform, set inside the tests). They cover file
names and collisions, HiDPI cropping, settings load/save/broken file, hotkey parsing for all
three platforms, the X11 grab logic against a fake X display, the Windows and macOS
registration and event handling with faked system calls, the capture flow with
simulated mouse and keyboard input, window hit-testing and the X11 window list against a
fake display, native-to-logical coordinate mapping, the Steps folder, numbering, click
mark and recording flow with a faked click listener, and the editor (all tools driven with
simulated mouse and keys, undo/redo, blur, crop, saving rules, Steps paging, strip, settings
memory). Real captures, the tray icon, real
hotkeys, the real window lists and real click listening are checked by hand.

## Prototype

`prototype.py` is the throwaway feasibility prototype (see `Machbarkeit.md`). It is kept for
reference only and is not part of the app.
