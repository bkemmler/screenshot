# screenshot

Snagit-like capture tool for Linux (X11), macOS and Windows.
**Status: milestone M1 (version 0.1.0), Linux/X11 only:** tray icon, reserved global
hotkeys, region and fullscreen capture, automatic saving, settings file and log.
Window capture, step recording, the editor and the settings dialog follow in later milestones.

## Requirements

- Linux with an X11 session. Under Wayland the program shows a message and exits.
- [uv](https://docs.astral.sh/uv/) (installs Python dependencies into `.venv/`)
- Python 3.11+, PySide6 (Essentials) and python-xlib, all pulled in by `uv`

## Run

From the project folder:

```bash
uv run python -m screenshot
```

The first run creates `.venv/`. A tray icon appears; its menu offers Region, Fullscreen,
the version number and Quit. The program keeps running in the background until you choose
Quit (or press `Ctrl+C` in the terminal).

## Hotkeys

| Default | Action |
|---|---|
| `Ctrl+Alt+R` | Region: drag a rectangle on the frozen screen image. `Esc` or right click cancels. |
| `Ctrl+Alt+F` | Fullscreen: with one screen, captured at once. With several, all screens freeze and dim; the one under the pointer shows a red border, click it to capture it. `Esc` or right click cancels. |

The hotkeys are reserved with the X server (`XGrabKey`): while screenshot runs, the key
combination does not reach other applications. If another program already holds a
combination, a warning dialog names it, the log records it, and the program keeps running
with the remaining hotkeys and the tray menu. Change the combination in the settings file
and restart.

The capture starts when the hotkey's main key is released.

## Output

Every capture is saved immediately and unchanged as PNG in the capture folder
(default: `screenshot` inside your Pictures folder):

```
YYYY-MM-DD_HH-MM-SS_region.png
YYYY-MM-DD_HH-MM-SS_fullscreen.png
```

A second capture within the same second gets `_2`, `_3`, ...; no file is ever overwritten
or deleted. The image is also put on the clipboard and shown in a preview window. The mouse
pointer is not part of the image.

## Settings file

`~/.config/screenshot/settings.json` (UTF-8). Created with the defaults on the first run:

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
- Hotkeys: modifiers `Ctrl`, `Alt`, `Shift`, `Super` joined with `+`, then one key
  (`R`, `4`, `F5`, `Print`, ...; X keysym names). A single letter or digit needs a modifier.

A missing or unreadable file, or an invalid value, falls back to the defaults and is
logged; a broken file is left untouched so you can fix it. Changes take effect after a
restart. A settings dialog follows in M5.

## Log

`~/.config/screenshot/screenshot.log` (UTF-8, also printed to the terminal): start with
version, every capture with file name and size, all errors with the full traceback,
including unhandled errors and Qt warnings.

## Known limits

- Linux/X11 only; macOS and Windows follow in M2.
- Holding a hotkey down triggers it repeatedly (X key autorepeat).
- A region lies within one screen. Mixed scale factors on several monitors are untested.
- The preview window is a placeholder for the editor (M4).
- The tray icon is a generic system icon.

## Tests

```bash
uv run pytest
```

The tests need no display (Qt `offscreen` platform, set inside the tests). They cover file
names and collisions, HiDPI cropping, settings load/save/broken file, hotkey parsing, the
X11 grab and conflict logic against a fake X display, and the capture flow with simulated
mouse and keyboard input. Real captures, the tray icon and real hotkey grabs are checked by
hand.

## Prototype

`prototype.py` is the throwaway feasibility prototype (see `Machbarkeit.md`). It is kept for
reference only and is not part of the app.
