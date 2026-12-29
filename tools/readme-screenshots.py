"""Render the README pictures from the real windows with made-up content (no real data).

Usage: uv run python tools/readme-screenshots.py [folder]   (default: docs/images)

Draws a fictional web app as captures, opens them in the editor with annotations, and saves
the editor (a capture, a Steps recording) and the settings dialog as PNG files. Qt runs
offscreen, so this works without a display and shows no window.
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402 - after the platform is chosen

from screenshot.app import SettingsDialog  # noqa: E402
from screenshot.core import PALETTE, default_settings  # noqa: E402
from screenshot.editor import Editor, Number, Shape, Text  # noqa: E402

P = QtCore.QPointF
ROWS = [("Project Alpha", "Design", "72 %"), ("Project Beta", "Review", "45 %"), ("Project Gamma", "Build", "88 %"),
        ("Project Delta", "Planning", "12 %"), ("Project Epsilon", "Test", "64 %"), ("Project Zeta", "Done", "100 %")]


def fake_app(selected=0, highlight=None):
    """A fictional dashboard, 1600x1000; `highlight` draws a Steps-like click ring at that point."""
    img = QtGui.QImage(1600, 1000, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor("#f4f6f9"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    font = p.font()
    font.setPixelSize(22)
    p.setFont(font)
    p.fillRect(0, 0, 1600, 70, QtGui.QColor("#1f3b57"))
    p.setPen(QtGui.QColor("white"))
    p.drawText(30, 45, "Acme Projects")
    p.fillRect(0, 70, 280, 930, QtGui.QColor("#e3e8ef"))
    for i, item in enumerate(["Overview", "Projects", "Reports", "Team", "Settings"]):
        if i == selected:
            p.fillRect(0, 100 + i * 60, 280, 50, QtGui.QColor("#c7d4e3"))
        p.setPen(QtGui.QColor("#1f3b57"))
        p.drawText(40, 133 + i * 60, item)
    p.fillRect(320, 110, 1240, 320, QtGui.QColor("white"))
    p.drawText(350, 150, "Progress this quarter")
    for i, h in enumerate([120, 180, 90, 220, 160, 240, 200, 140]):
        p.fillRect(380 + i * 140, 400 - h, 80, h, QtGui.QColor("#3f86c6"))
    p.fillRect(320, 460, 1240, 500, QtGui.QColor("white"))
    for i, row in enumerate([("Name", "Phase", "Done"), *ROWS]):
        y = 510 + i * 62
        p.setPen(QtGui.QColor("#1f3b57" if i else "#6b7a8c"))
        for x, cell in zip((350, 850, 1300), row):
            p.drawText(x, y, cell)
        p.setPen(QtGui.QColor("#e3e8ef"))
        p.drawLine(340, y + 22, 1540, y + 22)
    if highlight:
        p.setPen(QtGui.QPen(QtGui.QColor("#e81123"), 5))
        p.drawEllipse(P(*highlight), 34, 34)
    p.end()
    return img


def save(widget, path):
    QtWidgets.QApplication.processEvents()
    assert widget.grab().save(str(path)), path
    print(path)


def main():
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/images")
    target.mkdir(parents=True, exist_ok=True)
    QtWidgets.QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "captures"
        out.mkdir()
        for i in range(4):
            fake_app(i).save(str(out / f"2026-12-21_10-0{i}-00_region.png"))
        steps = out / "2026-12-21_10-05-00_steps"
        steps.mkdir()
        for i, click in enumerate([(150, 185), (420, 688), (150, 245)]):  # Projects, Project Gamma, Reports
            fake_app(1 if i else 0, click).save(str(steps / f"{i + 1:03}.png"))

        ed = Editor(default_settings(), Path(tmp) / "settings.json", out)
        ed.resize(1280, 860)
        ed.open_capture(out / "2026-12-21_10-03-00_region.png", None)
        ed.add_items("Frame", [Shape(ed, "frame", P(330, 470), P(1550, 640), PALETTE[0], 8)])
        ed.add_items("Arrow", [Shape(ed, "arrow", P(150, 670), P(320, 580), PALETTE[0], 8)])
        ed.add_items("Blur", [Shape(ed, "blur", P(840, 650), P(1100, 890))])
        ed.add_items("Number", [Number(1, P(300, 450), PALETTE[0], 36)])
        ed.add_items("Text", [Text(ed, P(15, 680), PALETTE[0], 36, "Check these")])
        save(ed, target / "editor.png")

        ed.open_steps(steps)
        ed.go(1)
        ed.statusBar().clearMessage()  # "Saved ..._edited.png" of the capture above
        save(ed, target / "steps.png")
        ed.stack.clear()  # nothing to ask about on close
        ed.hide()

    settings = default_settings()
    settings["capture_dir"] = "~/Pictures/screenshot"
    dialog = SettingsDialog(SimpleNamespace(settings=settings))
    # the real text names this machine's paths; a neutral one keeps them out of the README
    dialog.autostart.setEnabled(True)
    dialog.autostart_state.setText("Off: there is no autostart entry.\nEntry: ~/.config/autostart/screenshot.desktop")
    dialog.microphone.box.clear()  # nor this computer's microphones
    dialog.microphone.box.addItem("System default (now Headset)", None)
    dialog.microphone.say("")
    dialog.show()
    save(dialog, target / "settings.png")


if __name__ == "__main__":
    main()
