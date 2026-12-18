"""screenshot - Snagit-like capture tool."""
from pathlib import Path

# source: <project>/VERSION; frozen: screenshot.spec bundles it next to the package (sys._MEIPASS)
VERSION = (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip()
