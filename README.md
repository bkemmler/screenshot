# screenshot

Snagit-like capture tool for Linux (X11), macOS and Windows. **Status: feasibility prototype, Linux/X11 only.**

`prototype.py` is throwaway code. It exists to prove the three risky parts before the
specification is written: region capture, global hotkeys, and step recording (one image
per mouse click inside a region).

## Requirements

- Linux with an X11 session (Wayland is rejected with a message)
- Python 3.11+
- Debian/Ubuntu: `sudo apt install python3-pyqt6 python3-pynput`
  (PySide6 is used instead of PyQt6 when it is installed)

## Usage

```bash
python3 prototype.py
```

| Option | Meaning |
|---|---|
| `--out DIR` | Output directory. Default: `Pictures/screenshot` in your home directory |
| `--selftest` | Check the pure logic without a display, prints `selftest ok` |

A tray icon appears. Its menu offers the same actions as the hotkeys, plus Quit.

| Hotkey | Action |
|---|---|
| `Ctrl+Alt+R` | Region capture: drag a rectangle. `Esc` or right click cancels |
| `Ctrl+Alt+S` | Step recording: drag a rectangle, then click inside it. Press again to stop |

## Output

- Region: `<out>/YYYY-MM-DD_HH-MM-SS_region.png`, also copied to the clipboard, shown in a preview window.
- Steps: folder `<out>/YYYY-MM-DD_HH-MM-SS_steps/` with `001.png`, `002.png`, ...
  One image per left or right click inside the region, with a ring and the step number at
  the click position. The last image is the final state without a marker.
- Log: `~/.config/screenshot/prototype.log` (also printed to the terminal). Each step line
  says how many milliseconds after the click the image was grabbed.

## What to check

1. Both hotkeys fire while another application has the focus.
2. The region image matches the selected rectangle exactly (also on a scaled/HiDPI screen).
3. During step recording the red frame is visible, the application inside stays clickable,
   and the frame is not in the images.
4. Each step image shows the state before the application reacted to the click.
5. Clicks outside the region produce no image.

## Known limits of the prototype

- Hotkeys are only listened to, not grabbed: the key combination also reaches the focused
  application, and a conflict with another program is not detected.
- One scale factor is assumed for the whole desktop (no mixed-DPI multi-monitor setups).
- Not tested on a real display by the author; only the logic and the control flow were
  run headless.
