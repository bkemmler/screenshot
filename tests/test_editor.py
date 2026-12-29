"""Editor on the offscreen platform (F-17, F-20 to F-28, F-32 to F-36, F-60 to F-72, F-80, F-83, F-84)."""
import gc
import html
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from screenshot import editor as editor_module
from screenshot import ocr
from screenshot.core import PALETTE, SIZES, default_settings
from screenshot.editor import (Editor, Number, Shape, Text, annotations_path, edited_path, latest_captures, pixelate,
                               source_path, step_images, write_image)

Qt = QtCore.Qt
P = QtCore.QPointF


def make_image(path, colour="white", size=(200, 120)):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = QtGui.QImage(*size, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor(colour))
    assert img.save(str(path))
    return path


def stripes(w, h):
    """Black-and-white pattern like text: every pixel differs from some neighbour."""
    img = QtGui.QImage(w, h, QtGui.QImage.Format.Format_RGB32)
    for y in range(h):
        for x in range(w):
            img.setPixelColor(x, y, QtGui.QColor("black") if (x * 7 + y * 3) % 5 < 2 else QtGui.QColor("white"))
    return img


@pytest.fixture
def ed(qapp, tmp_path):
    e = Editor(default_settings(), tmp_path / "settings.json", tmp_path / "out")
    problems = []
    e.problem.connect(problems.append)
    e.problems = problems
    yield e
    e.stop_ocr()
    e.hide()


def add_shape(e, kind, x1, y1, x2, y2, colour=PALETTE[0], size=4):
    item = Shape(e, kind, P(x1, y1), P(x2, y2), colour, size)
    e.add_items(kind, [item])
    return item


def annotations(e):
    return [i for i in e.scene.items() if i is not e.background]


# --- file names and the strip ------------------------------------------------------------------

def test_edited_path_and_what_opens(tmp_path):
    original = make_image(tmp_path / "2026-12-18_10-00-00_region.png")
    assert edited_path(original).name == "2026-12-18_10-00-00_region_edited.png"
    assert edited_path(tmp_path / "s" / "003.png").name == "003_edited.png"
    assert source_path(original) == original
    make_image(edited_path(original))
    assert source_path(original) == edited_path(original)  # re-editing starts from the edited version


def test_latest_captures_newest_first_without_edited_versions(tmp_path):
    names = ["2026-12-18_10-00-00_region.png", "2026-12-18_10-00-00_region_2.png",
             "2026-12-18_10-00-05_window.png", "2026-12-18_10-00-05_window_edited.png", "notes.png"]
    for n in names:
        make_image(tmp_path / n)
    (tmp_path / "2026-12-18_10-00-03_steps").mkdir()
    (tmp_path / "2026-12-18_10-00-04_steps.png").mkdir()  # a folder with a file name: skipped
    assert [p.name for p in latest_captures(tmp_path)] == [
        "2026-12-18_10-00-05_window.png", "2026-12-18_10-00-03_steps",
        "2026-12-18_10-00-00_region_2.png", "2026-12-18_10-00-00_region.png"]
    assert len(latest_captures(tmp_path, 2)) == 2
    assert latest_captures(tmp_path / "missing") == []


def test_step_images_skip_edited_versions(tmp_path):
    for n in ("002.png", "001.png", "001_edited.png"):
        make_image(tmp_path / n)
    assert [p.name for p in step_images(tmp_path)] == ["001.png", "002.png"]


def test_strip_shows_captures_and_a_click_opens_one(ed, tmp_path):
    out = tmp_path / "out"
    first = make_image(out / "2026-12-18_10-00-00_region.png", "blue")
    second = make_image(out / "2026-12-18_10-00-01_region.png", "green")
    ed.open_capture(second, None)
    assert ed.strip.count() == 2 and ed.strip.currentItem().toolTip() == second.name
    assert ed.strip.item(0).text() == "10:00:01 region"
    item = ed.strip.item(1)
    ed.strip.itemClicked.emit(item)
    assert ed.entry == first and ed.image.pixelColor(5, 5) == QtGui.QColor("blue")


def strip_with_three(ed, tmp_path, monkeypatch):
    out = tmp_path / "out"
    older = make_image(out / "2026-12-18_10-00-00_region.png", "blue")
    folder = out / "2026-12-18_10-00-01_steps"
    make_image(folder / "001.png", "red")
    make_image(folder / "002.png", "green")
    newest = make_image(out / "2026-12-18_10-00-02_region.png", "yellow")
    ed.open_capture(newest, None)
    assert QtTest.QTest.qWaitForWindowActive(ed)  # shortcuts need the real focus
    opened = []
    real = ed.open_entry
    monkeypatch.setattr(ed, "open_entry", lambda p: (opened.append(p), real(p)))
    return older, folder, newest, opened


def test_enter_in_the_strip_opens_the_marked_entry_and_keeps_the_focus(ed, tmp_path, monkeypatch):
    older, folder, newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)  # only moves the mark
    assert ed.strip.currentRow() == 1 and ed.entry == newest and opened == []
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Return)
    assert opened == [folder] and ed.entry == folder and ed.page == 0  # a recording at its first image
    assert ed.image.pixelColor(5, 5) == QtGui.QColor("red") and ed.strip.hasFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Enter)  # keypad Enter
    assert opened == [folder, older] and ed.entry == older and ed.strip.hasFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Home)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Space)  # the space bar as Enter (F-69)
    assert opened == [folder, older, newest] and ed.entry == newest and ed.strip.hasFocus()
    assert ed.strip.currentRow() == 0
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_R)  # tool shortcuts still work in the strip
    assert ed.tool == "frame"


def test_return_in_the_image_opens_nothing(ed, tmp_path, monkeypatch):
    _older, _folder, newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Return)
    assert ed.strip.currentRow() == 0 and ed.entry == newest and opened == []


def test_a_click_in_the_strip_opens_once_and_takes_the_focus(ed, tmp_path, monkeypatch):
    older, _folder, _newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    vp = ed.strip.viewport()
    QtTest.QTest.mouseClick(vp, Qt.MouseButton.LeftButton, pos=ed.strip.visualItemRect(ed.strip.item(2)).center())
    assert opened == [older] and ed.entry == older and ed.strip.hasFocus()


@pytest.fixture
def trash(monkeypatch, tmp_path):
    """F-72: a stand-in for the system trash; set `trash.works = False` for a drive without one."""
    bin_ = SimpleNamespace(works=True, path=tmp_path / "trash")
    bin_.path.mkdir()

    def move(path):
        if not bin_.works:
            return "No trash on this drive"
        path.rename(bin_.path / path.name)
    monkeypatch.setattr(editor_module, "move_to_trash", move)
    return bin_


def test_delete_in_the_strip_moves_the_marked_capture_to_the_trash(ed, tmp_path, monkeypatch, trash):
    older, folder, newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    make_image(edited_path(older))
    annotations_path(older).write_text("{}")  # F-80
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Delete)  # the Steps recording, not shown: as its folder
    assert not folder.exists() and (trash.path / folder.name / "002.png").exists()
    assert ed.entry == newest and opened == [] and ed.strip.hasFocus()
    assert ed.strip.count() == 2 and ed.strip.currentItem().toolTip() == older.name  # the next older one
    assert ed.statusBar().currentMessage() == f"Moved to the trash: {folder.name}"
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Backspace)  # the oldest, with its edited version
    assert sorted(p.name for p in trash.path.iterdir()) == sorted(
        [folder.name, older.name, edited_path(older).name, annotations_path(older).name])
    assert ed.strip.count() == 1 and ed.strip.currentItem().toolTip() == newest.name  # at the end: the newer one
    assert ed.problems == []


def test_deleting_the_capture_shown_opens_the_next_and_drops_its_annotations(ed, tmp_path, monkeypatch, trash):
    older, folder, newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    shape = add_shape(ed, "frame", 10, 10, 50, 50)
    shape.setSelected(True)
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Delete)
    assert not newest.exists() and not edited_path(newest).exists() and not edited_path(trash.path / newest.name).exists()
    assert ed.entry == folder and opened == [folder] and ed.strip.hasFocus() and ed.strip.currentRow() == 0
    assert ed.stack.isClean() and annotations(ed) == []
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Delete)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Delete)
    assert ed.entry is None and ed.background is None and ed.strip.count() == 0  # the last one: no image
    assert ed.problems == [] and len(list(trash.path.iterdir())) == 3


def test_move_to_trash_reports_the_error(tmp_path):
    assert editor_module.move_to_trash(tmp_path / "missing.png")  # Qt's error text, nothing raised


def test_delete_in_the_image_takes_the_selected_annotations_first_then_the_capture(ed, tmp_path, monkeypatch, trash):
    _older, folder, newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    add_shape(ed, "frame", 10, 10, 50, 50).setSelected(True)
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Delete)
    assert annotations(ed) == [] and newest.exists() and ed.strip.count() == 3
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Backspace)  # F-81: never the image
    assert newest.exists()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Delete)
    assert not newest.exists() and (trash.path / newest.name).exists() and not edited_path(newest).exists()
    assert ed.entry == folder and ed.strip.count() == 2 and ed.view.hasFocus() and ed.problems == []


def delete_action(ed):
    return next(a for a in ed.findChildren(QtGui.QAction) if a.text() == "Delete")


def test_the_trash_button_takes_one_image_of_a_recording_and_the_folder_with_the_last(ed, tmp_path, monkeypatch, trash):
    older, folder, _newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    make_image(folder / "003.png", "blue")
    ed.open_steps(folder)
    ed.go(1)
    add_shape(ed, "frame", 10, 10, 50, 50)
    ed.save()
    add_shape(ed, "frame", 20, 20, 60, 60)  # not saved: dropped, not written next to the deleted file
    delete_action(ed).trigger()
    assert sorted(p.name for p in folder.iterdir()) == ["001.png", "003.png"]
    assert sorted(p.name for p in trash.path.iterdir()) == ["002.png", "002_edited.json", "002_edited.png"]
    assert ed.entry == folder and ed.path == folder / "003.png" and ed.page == 1 and len(ed.pages) == 2
    assert ed.statusBar().currentMessage() == f"Moved to the trash: {folder.name}/002.png"
    assert ed.strip.currentItem().toolTip() == folder.name and ed.strip.count() == 3
    delete_action(ed).trigger()  # the last page: the one before is shown
    assert ed.path == folder / "001.png" and ed.page == 0
    delete_action(ed).trigger()
    assert not folder.exists() and (trash.path / folder.name / "001.png").exists()
    assert ed.entry == older and ed.problems == []


def test_the_trash_button_never_takes_the_image_with_a_caption_or_a_shape_in_progress(ed, tmp_path, monkeypatch, trash):
    _older, _folder, newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    item = Text(ed, P(20, 20), PALETTE[0], 20)
    ed.scene.addItem(item)
    item.edit()
    delete_action(ed).trigger()  # an empty caption: dropped
    assert newest.exists() and annotations(ed) == []
    ed.view.temp = object()
    delete_action(ed).trigger()
    ed.view.temp = None
    assert newest.exists() and not delete_action(ed).autoRepeat()


def test_the_trash_button_without_a_file_or_a_trash(ed, tmp_path, monkeypatch, trash):
    _older, folder, _newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.open_steps(folder)
    trash.works = False
    delete_action(ed).trigger()
    assert ed.path == folder / "001.png" and len(ed.pages) == 2 and len(ed.problems) == 1
    ed.open_capture(None, QtGui.QPixmap(50, 50))
    delete_action(ed).trigger()
    assert "not saved" in ed.statusBar().currentMessage() and ed.background is not None
    ed.show_empty()
    delete_action(ed).trigger()
    assert ed.statusBar().currentMessage() == "No image is open" and len(ed.problems) == 1


def test_without_a_trash_nothing_is_deleted(ed, tmp_path, monkeypatch, trash, caplog):
    older, _folder, newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    trash.works = False
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_End)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Delete)
    assert older.exists() and ed.strip.count() == 3 and ed.entry == newest
    assert len(ed.problems) == 1 and older.name in ed.problems[0] and "could not move" in caplog.text


# --- pixelation (F-21) -------------------------------------------------------------------------

def test_pixelate_makes_uniform_blocks(qapp):
    img = stripes(100, 60)
    part, rect = pixelate(img, QtCore.QRect(10, 10, 50, 40))
    assert rect == QtCore.QRect(10, 10, 50, 40) and part.size() == QtCore.QSize(50, 40)
    block = editor_module.BLOCK
    for bx in range(0, 50, block):
        for by in range(0, 40, block):
            colours = {part.pixel(x, y) for x in range(bx, min(bx + block, 50)) for y in range(by, min(by + block, 40))}
            assert len(colours) == 1  # nothing of the pattern is left inside a block
    part, rect = pixelate(img, QtCore.QRect(90, 50, 40, 40))
    assert rect == QtCore.QRect(90, 50, 10, 10)  # cut to the image
    assert pixelate(img, QtCore.QRect(200, 200, 5, 5))[0].isNull()


def test_blur_replaces_the_pixels_in_the_saved_image(ed, tmp_path):
    path = tmp_path / "out" / "2026-12-18_10-00-00_region.png"
    path.parent.mkdir(parents=True)
    stripes(120, 80).save(str(path))
    ed.open_capture(path, None)
    add_shape(ed, "blur", 8, 8, 72, 56)
    img = ed.render()
    distinct = {img.pixel(x, y) for x in range(8, 72) for y in range(8, 56)}
    assert len(distinct) <= math.ceil(64 / 16) * math.ceil(48 / 16)  # one colour per block
    assert img.pixelColor(100, 70) == stripes(120, 80).pixelColor(100, 70)  # outside unchanged


def test_redact_is_drawn_with_its_key_and_leaves_plain_black_also_under_a_later_blur(ed, tmp_path):
    """F-76"""
    path = tmp_path / "out" / "2026-12-18_10-00-00_region.png"
    path.parent.mkdir(parents=True)
    stripes(120, 80).save(str(path))
    ed.open_capture(path, None)
    ed.tool_actions["redact"].trigger()
    assert ed.tool_actions["redact"].shortcut().toString() == "X" and ed.tool == "redact" and not ed.colour_box.isEnabled() and not ed.size_box.isEnabled()
    view = ed.view.viewport()
    start, end = (ed.view.mapFromScene(P(x, y)) for x, y in ((10, 10), (70, 50)))
    QtTest.QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=start)
    QtTest.QTest.mouseMove(view, end)
    QtTest.QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=end)
    (area,) = annotations(ed)
    assert area.kind == "redact" and ed.stack.undoText() == "Redact"
    area.set_state((P(0, 0), P(10.4, 10.6), P(69.5, 49.5), None, None))  # fractions: no half-covered edge pixels
    add_shape(ed, "blur", 0, 0, 119, 79)  # would show blocks of the capture if drawn above
    img = ed.render()
    assert {img.pixel(x, y) for x in range(10, 70) for y in range(10, 50)} == {QtGui.QColor("black").rgb()}
    ed.set_tool("select")
    area.setSelected(True)
    ed.delete()
    assert [i.kind for i in annotations(ed)] == ["blur"]
    ed.stack.undo()
    ed.save()
    assert QtGui.QImage(str(edited_path(path))).pixelColor(30, 30) == QtGui.QColor("black")
    assert QtGui.QImage(str(path)) == stripes(120, 80)  # F-30: the original stays


# --- drawing and cropping ----------------------------------------------------------------------

def test_render_draws_annotations_without_selection_handles(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    frame = add_shape(ed, "frame", 20, 20, 80, 60)
    add_shape(ed, "arrow", 100, 100, 180, 100, PALETTE[3], 8)
    ed.add_items("Number", [Number(1, P(150, 40), PALETTE[2], 24)])
    frame.setSelected(True)
    img = ed.render()
    assert img.size() == QtCore.QSize(200, 120)
    assert img.pixelColor(20, 40) == QtGui.QColor(PALETTE[0])   # frame line
    assert img.pixelColor(50, 40) == QtGui.QColor("white")      # frame inside stays clear
    assert img.pixelColor(80, 20) == QtGui.QColor(PALETTE[0])   # no white handle at the corner
    assert img.pixelColor(130, 100) == QtGui.QColor(PALETTE[3])  # arrow shaft
    assert img.pixelColor(136, 40) == QtGui.QColor(PALETTE[2])  # number marker, beside the digit
    assert frame.isSelected()  # selection is back after rendering


def test_crop_cuts_the_image_and_is_undoable(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    add_shape(ed, "frame", 20, 20, 80, 60)
    ed.crop_to(QtCore.QRectF(10.4, 10.6, 100, 70))
    img = ed.render()
    assert img.size() == QtCore.QSize(101, 71)  # whole pixels covering the drag
    assert img.pixelColor(10, 30) == QtGui.QColor(PALETTE[0])  # frame at x 20 is now at x 10
    ed.crop_to(QtCore.QRectF(0, 0, 500, 500))  # beyond the image: nothing changes
    assert ed.stack.count() == 2
    ed.stack.undo()
    assert ed.render().size() == QtCore.QSize(200, 120)


def test_number_counts_up_and_continues_after_the_highest(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    ed.show()
    ed.set_tool("number")
    vp = ed.view.viewport()
    for x in (30, 60, 90):
        QtTest.QTest.mouseClick(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(x, 30)))
    assert sorted(i.n for i in annotations(ed)) == [1, 2, 3]
    ed.stack.undo()
    QtTest.QTest.mouseClick(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(30, 90)))
    assert sorted(i.n for i in annotations(ed)) == [1, 2, 3]


def test_drag_with_frame_tool_creates_a_frame(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    ed.show()
    ed.set_tool("frame")
    vp = ed.view.viewport()
    QtTest.QTest.mousePress(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(20, 20)))
    QtTest.QTest.mouseMove(vp, ed.view.mapFromScene(P(60, 50)))
    QtTest.QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(80, 60)))
    [frame] = annotations(ed)
    assert frame.kind == "frame" and frame.rect() == QtCore.QRectF(20, 20, 60, 40)
    assert frame.isSelected() and ed.stack.count() == 1
    QtTest.QTest.mouseClick(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(120, 90)))
    assert len(annotations(ed)) == 1 and ed.stack.count() == 1  # a click is not a frame


def test_mouse_moves_and_resizes_with_one_undo_step_each(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    ed.show()
    frame = add_shape(ed, "frame", 20, 20, 80, 60)
    vp, at = ed.view.viewport(), ed.view.mapFromScene
    QtTest.QTest.mousePress(vp, Qt.MouseButton.LeftButton, pos=at(P(50, 20)))  # on the top edge
    QtTest.QTest.mouseMove(vp, at(P(60, 30)))
    QtTest.QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=at(P(60, 30)))
    assert frame.isSelected() and frame.pos() == P(10, 10) and ed.stack.count() == 2
    QtTest.QTest.mousePress(vp, Qt.MouseButton.LeftButton, pos=at(P(90, 70)))  # handle at p2
    QtTest.QTest.mouseMove(vp, at(P(120, 100)))
    QtTest.QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=at(P(120, 100)))
    assert frame.p2 == P(110, 90) and frame.pos() == P(10, 10) and ed.stack.count() == 3
    ed.stack.undo()
    assert frame.p2 == P(80, 60)
    ed.stack.undo()
    assert frame.pos() == P(0, 0)


def test_text_tool_takes_letters_that_are_also_shortcuts(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    ed.show()
    ed.activateWindow()
    ed.set_tool("text")
    QtTest.QTest.mouseClick(ed.view.viewport(), Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(20, 20)))
    QtTest.QTest.keyClicks(ed.view, "Barx")  # B and R are the Blur and Frame shortcuts
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Backspace)  # also the Delete shortcut
    assert ed.tool == "text"
    ed.commit()
    [text] = annotations(ed)
    assert text.toPlainText() == "Bar" and ed.stack.count() == 1
    ed.set_tool("text")
    QtTest.QTest.mouseClick(ed.view.viewport(), Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(20, 90)))
    ed.commit()  # an empty caption disappears without an undo step
    assert len(annotations(ed)) == 1 and ed.stack.count() == 1


def test_editing_a_caption_again_is_one_undo_step(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    text = Text(ed, P(10, 10), PALETTE[0], 24, "old")
    ed.scene.addItem(text)
    text.edit()
    text.finish()
    assert ed.stack.count() == 1
    text.edit()
    text.setPlainText("new")
    text.finish()
    assert ed.stack.count() == 2
    ed.stack.undo()
    assert text.toPlainText() == "old"
    text.edit()
    text.setPlainText("")
    text.finish()  # emptied: deleted, undoable
    assert text.scene() is None
    ed.stack.undo()
    assert text.scene() is ed.scene and text.toPlainText() == "old"


# --- undo and redo (F-22, F-23) ---------------------------------------------------------------

def test_undo_redo_move_resize_style_delete(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    frame = add_shape(ed, "frame", 20, 20, 80, 60)
    before = {frame: frame.state()}
    frame.setPos(10, 5)
    ed.push_change("Move", before)
    before = {frame: frame.state()}
    frame.set_point(1, P(100, 90))
    ed.push_change("Resize", before)
    frame.setSelected(True)
    ed.style_changed(colour=PALETTE[3], size=2)
    assert (frame.colour, frame.size) == (PALETTE[3], 8)
    ed.delete()
    assert frame.scene() is None and ed.stack.count() == 5
    ed.stack.undo()
    assert frame.scene() is ed.scene
    ed.stack.undo()
    assert (frame.colour, frame.size) == (PALETTE[0], 4)
    ed.stack.undo()
    assert frame.p2 == P(80, 60) and frame.pos() == P(10, 5)
    ed.stack.undo()
    assert frame.pos() == P(0, 0)
    ed.stack.undo()
    assert frame.scene() is None and ed.stack.isClean()
    for _ in range(5):
        ed.stack.redo()
    assert frame.scene() is None and frame.pos() == P(10, 5) and frame.size == 8


def test_style_choice_is_remembered_per_tool(ed, tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"capture_dir": "/x", "editor": {"always_on_top": False}}), encoding="utf-8")
    ed.set_tool("arrow")
    ed.style_changed(colour=PALETTE[2])
    ed.style_changed(size=0)
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert data["capture_dir"] == "/x" and data["editor"]["arrow"] == {"colour": PALETTE[2], "size": SIZES["arrow"][0]}
    ed.set_tool("frame")
    assert ed.colour_box.currentIndex() == 0 and ed.size_box.currentText() == "4 px line"
    ed.set_tool("arrow")
    assert ed.colour_box.currentIndex() == 2 and ed.size_box.currentText() == "2 px line"


def test_always_on_top_is_remembered(ed, tmp_path):
    ed.show()
    ed.top_action.trigger()
    assert ed.windowFlags() & Qt.WindowType.WindowStaysOnTopHint and ed.isVisible()
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["editor"]["always_on_top"] is True
    settings = default_settings()
    settings["editor"]["always_on_top"] = True
    assert Editor(settings, tmp_path / "s.json", tmp_path).top_action.isChecked()


# --- saving (F-32, F-33, F-36) ----------------------------------------------------------------

def test_no_annotations_no_edited_file(ed, tmp_path):
    first = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    second = make_image(tmp_path / "out" / "2026-12-18_10-00-01_region.png")
    ed.open_capture(first, None)
    assert not ed.save_action.isEnabled()
    add_shape(ed, "frame", 20, 20, 80, 60)
    ed.stack.undo()  # all undone: nothing to save
    ed.open_capture(second, None)
    ed.close()
    assert not edited_path(first).exists() and not edited_path(second).exists()


def test_changing_image_and_closing_save_silently_and_re_editing_overwrites(ed, tmp_path):
    first = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    second = make_image(tmp_path / "out" / "2026-12-18_10-00-01_region.png")
    original = first.read_bytes()
    ed.open_capture(first, None)
    add_shape(ed, "frame", 20, 20, 80, 60)
    assert ed.save_action.isEnabled()
    ed.open_capture(second, None)  # new image: the first one's annotations are saved
    edited = QtGui.QImage(str(edited_path(first)))
    assert edited.pixelColor(20, 40) == QtGui.QColor(PALETTE[0]) and first.read_bytes() == original
    ed.open_entry(first)  # the original with the frame on top, still an item (F-80)
    assert ed.image.pixelColor(20, 40) == QtGui.QColor("white") and [i.kind for i in annotations(ed)] == ["frame"]
    add_shape(ed, "frame", 100, 70, 150, 100, PALETTE[3])
    ed.show()
    ed.close()
    assert not ed.isVisible()
    edited = QtGui.QImage(str(edited_path(first)))
    assert edited.pixelColor(20, 40) == QtGui.QColor(PALETTE[0])  # still there
    assert edited.pixelColor(100, 85) == QtGui.QColor(PALETTE[3])  # overwritten with the new one
    assert first.read_bytes() == original and sorted(p.name for p in first.parent.iterdir()) == [
        first.name, annotations_path(first).name, edited_path(first).name, second.name]


def saved_capture(ed, tmp_path):
    """F-80: a capture with every kind of annotation and a crop, saved; the window shows no image."""
    path = tmp_path / "out" / "2026-12-18_10-00-00_region.png"
    path.parent.mkdir()
    assert stripes(200, 120).save(str(path))
    ed.open_capture(path, None)
    moved = add_shape(ed, "frame", 20, 20, 80, 60, PALETTE[3], 8)
    moved.setPos(P(5, 7))
    add_shape(ed, "arrow", 90, 20, 150, 90)
    add_shape(ed, "blur", 30, 60, 70, 100, None, None)
    add_shape(ed, "redact", 100, 60, 140, 100, None, None)
    ed.add_items("Number", [Number(3, P(60, 40), PALETTE[1], 24)])
    text = Text(ed, P(40, 70), PALETTE[2], 16, "Grüße\n<b>2</b>")
    text.new = False
    ed.add_items("Text", [text])
    ed.crop_to(QtCore.QRectF(10, 10, 150, 100))
    ed.save_action.trigger()
    ed.show_empty()
    return path


def test_saved_annotations_stay_editable(ed, tmp_path):
    path = saved_capture(ed, tmp_path)
    saved = edited_path(path).read_bytes()
    ed.open_capture(path, None)
    gc.collect()  # the items must not depend on Python references
    kinds = [i.kind for i in reversed(annotations(ed))]
    assert kinds == ["blur", "redact", "frame", "arrow", "number", "text"]  # lowest first
    assert ed.stack.isClean() and not ed.save_action.isEnabled() and ed.next_number() == 4
    assert ed.crop == QtCore.QRectF(10, 10, 150, 100) and ed.image.width() == 200
    assert ed.render() == QtGui.QImage(str(edited_path(path))).convertToFormat(QtGui.QImage.Format.Format_RGB32)
    ed.close()
    assert edited_path(path).read_bytes() == saved  # only looked at: nothing written
    ed.open_capture(path, None)
    ed.remove_items(annotations(ed))
    ed.reset_crop_action.trigger()
    ed.close()
    assert QtGui.QImage(str(edited_path(path))).convertToFormat(QtGui.QImage.Format.Format_RGB32) == stripes(200, 120)
    ed.open_capture(path, None)
    assert annotations(ed) == [] and not ed.flat and ed.problems == []


def test_reset_crop(ed, tmp_path):
    assert not ed.reset_crop_action.isEnabled()
    path = saved_capture(ed, tmp_path)
    assert not ed.reset_crop_action.isEnabled()  # no image
    ed.open_capture(path, None)
    ed.reset_crop_action.trigger()
    assert ed.crop == QtCore.QRectF(0, 0, 200, 120) and not ed.reset_crop_action.isEnabled()
    ed.stack.undo()
    assert ed.crop == QtCore.QRectF(10, 10, 150, 100) and ed.reset_crop_action.isEnabled()


def change(**changes):
    def apply(path):
        file = annotations_path(path)
        file.write_text(json.dumps(json.loads(file.read_text("utf-8")) | changes), "utf-8")
    return apply


@pytest.mark.parametrize("damage", [
    lambda path: annotations_path(path).write_text('{"version": 1, "ima', "utf-8"),
    lambda path: annotations_path(path).write_text("[]", "utf-8"),
    lambda path: annotations_path(path).write_bytes(b"\xff\xfe\x00"),
    lambda path: make_image(edited_path(path), "red", (150, 100)),  # changed by another program
    lambda path: path.write_bytes(b"no image"),
    change(version=2),
    change(crop=[0, 0, 201, 120]),
    change(crop=[0, 0, 0, 0]),
    change(crop=[1, 2]),
    change(items=[{"kind": "star"}]),
    change(items=[{"kind": "star", "colour": "#e61e1e", "size": 4}]),
    change(items=[{"kind": "redact", "from": [1, math.nan], "to": [5, 5]}]),
    change(items=[{"kind": "redact", "from": [1, 10 ** 400], "to": [5, 5]}]),
    change(items=[{"kind": "frame", "from": [1, 1], "to": [5, 5], "colour": "nope", "size": 4}]),
    change(items=[{"kind": "frame", "from": [1, 1], "to": [5, 5], "colour": "#e61e1e", "size": -4}]),
    change(items=[{"kind": "text", "at": [1, 1], "text": 5, "colour": "#e61e1e", "size": 16}]),
])
def test_unusable_annotations_open_the_edited_image(ed, tmp_path, caplog, damage):
    path = saved_capture(ed, tmp_path)
    damage(path)
    edited = QtGui.QImage(str(edited_path(path)))
    ed.open_capture(path, None)
    assert ed.image.size() == edited.size() and ed.image.pixelColor(5, 5) == edited.pixelColor(5, 5)
    assert annotations(ed) == [] and "not usable" in caplog.text and ed.problems == []
    assert "part of the image" in ed.statusBar().currentMessage()


def test_capture_edited_by_an_older_version_stays_flat(ed, tmp_path, caplog):
    path = saved_capture(ed, tmp_path)
    annotations_path(path).unlink()
    for _ in range(2):
        ed.open_capture(path, None)
        assert ed.image.size() == QtCore.QSize(150, 100) and annotations(ed) == []
        add_shape(ed, "frame", 20, 20, 80, 60)
        ed.close()
        # the new frame alone would be drawn on the original, without the older annotations
        assert not annotations_path(path).exists()
    assert "not usable" not in caplog.text and ed.problems == []


def test_annotations_that_can_not_be_written_do_not_block(ed, tmp_path, caplog):
    path = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    annotations_path(path).mkdir()  # writing the file fails
    ed.open_capture(path, None)
    add_shape(ed, "frame", 20, 20, 80, 60)
    ed.show()
    ed.close()
    assert not ed.isVisible() and edited_path(path).exists() and ed.stack.isClean()
    assert len(ed.problems) == 1 and "is saved, but" in ed.problems[0] and "could not save the annotations" in caplog.text


def test_save_button_writes_and_disables_itself(ed, tmp_path, caplog):
    caplog.set_level("INFO", "screenshot")
    path = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    ed.open_capture(path, None)
    add_shape(ed, "frame", 20, 20, 80, 60)
    ed.save_action.trigger()
    assert edited_path(path).exists() and not ed.save_action.isEnabled()
    assert f"editor: saved {edited_path(path)}" in caplog.text


def test_failed_silent_save_keeps_the_image_once(ed, tmp_path, monkeypatch, caplog):
    path = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    other = make_image(tmp_path / "out" / "2026-12-18_10-00-01_region.png")
    ed.open_capture(path, None)
    add_shape(ed, "frame", 20, 20, 80, 60)

    def broken(_image, target):
        raise OSError(f"could not write {target}: disk full")
    monkeypatch.setattr(editor_module, "write_image", broken)
    ed.show()
    ed.close()
    assert ed.isVisible() and "disk full" in ed.problems[0] and "disk full" in caplog.text
    ed.hide()  # as for a capture (F-06)
    ed.warned = False
    ed.open_capture(other, None)
    assert ed.isVisible() and ed.path == path  # back in front with the unsaved image
    ed.open_capture(other, None)  # second attempt goes ahead, as the message said
    assert ed.entry == other


def test_unsaved_capture_can_only_be_saved_as(ed, tmp_path, monkeypatch):
    pixmap = QtGui.QPixmap(50, 40)
    pixmap.fill(QtGui.QColor("blue"))
    ed.open_capture(None, pixmap)
    assert ed.windowTitle() == "screenshot - not saved"
    add_shape(ed, "frame", 5, 5, 30, 30)
    target = tmp_path / "variant"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a: (str(target), "JPG image (*.jpg *.jpeg)")))
    ed.save_action.trigger()  # no original to save next to: Save as
    assert QtGui.QImage(str(tmp_path / "variant.jpg")).size() == QtCore.QSize(50, 40)


def test_write_image_png_and_jpg(qapp, tmp_path):
    img = stripes(40, 30)
    write_image(img, tmp_path / "a.png")
    write_image(img, tmp_path / "a.JPG")
    assert QtGui.QImage(str(tmp_path / "a.png")) == img.convertToFormat(QtGui.QImage(str(tmp_path / "a.png")).format())
    assert (tmp_path / "a.JPG").read_bytes()[:2] == b"\xff\xd8"  # JPEG signature
    with pytest.raises(OSError):
        write_image(img, tmp_path / "missing" / "a.png")


def test_copy_puts_the_edited_image_into_the_clipboard(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    add_shape(ed, "frame", 20, 20, 80, 60)
    QtGui.QGuiApplication.clipboard().clear()
    ed.copy()
    assert QtGui.QGuiApplication.clipboard().image().pixelColor(20, 40) == QtGui.QColor(PALETTE[0])


# --- paste (F-78) ------------------------------------------------------------------------------

def paste(e):
    next(a for a in e.findChild(QtWidgets.QToolBar).actions() if a.text() == "Paste").trigger()


def copy_files(*paths):
    data = QtCore.QMimeData()
    data.setUrls([QtCore.QUrl.fromLocalFile(str(p)) for p in paths])
    QtGui.QGuiApplication.clipboard().setMimeData(data)


def test_paste_opens_the_clipboard_image_as_a_new_capture_and_saves_annotations_first(ed, tmp_path):
    first = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    ed.open_capture(first, None)
    add_shape(ed, "frame", 20, 20, 80, 60)
    img = QtGui.QImage(60, 40, QtGui.QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    img.setPixelColor(5, 5, QtGui.QColor("blue"))
    QtGui.QGuiApplication.clipboard().setImage(img)
    paste(ed)
    assert edited_path(first).exists() and first in ed.captures
    assert ed.entry.name.endswith("_paste.png") and ed.captures[0] == ed.entry  # listed, newest first
    saved = QtGui.QImage(str(ed.entry))
    assert saved.size() == QtCore.QSize(60, 40) and saved.pixelColor(5, 5) == QtGui.QColor("blue")
    assert saved.pixelColor(30, 30) == QtGui.QColor("white")  # transparent turned white
    assert QtGui.QGuiApplication.clipboard().image().pixelColor(30, 30).alpha() == 0  # unchanged


def test_paste_opens_a_copied_image_file_and_leaves_the_file(ed, tmp_path):
    photo = make_image(tmp_path / "photo.png", "green", (30, 20))
    copy_files(photo)
    paste(ed)
    assert ed.entry.parent == tmp_path / "out" and ed.image.pixelColor(3, 3) == QtGui.QColor("green")
    assert photo.exists() and not edited_path(photo).exists()


def test_paste_without_an_image_only_shows_a_message(ed, tmp_path):
    entry = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    ed.open_capture(entry, None)
    QtGui.QGuiApplication.clipboard().setText("text")
    paste(ed)
    assert ed.statusBar().currentMessage() == "There is no image in the clipboard" and ed.entry == entry
    notes = tmp_path / "notes.txt"
    notes.write_text("no image")
    copy_files(notes)
    paste(ed)
    assert ed.statusBar().currentMessage() == "notes.txt is not an image that can be opened"
    assert ed.entry == entry and len(ed.captures) == 1 and not ed.problems


def test_a_pasted_image_that_cannot_be_saved_opens_all_the_same(ed, tmp_path):
    (tmp_path / "out").write_text("a file where the folder should be")
    copy_files(make_image(tmp_path / "photo.png", "green"))
    paste(ed)
    assert ed.path is None and ed.image.pixelColor(3, 3) == QtGui.QColor("green")
    assert len(ed.problems) == 1 and "Could not save the pasted image" in ed.problems[0]


def test_ctrl_v_belongs_to_a_text_being_edited(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png"), None)
    assert QtTest.QTest.qWaitForWindowActive(ed)
    key = QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Paste)[0]

    def taken():  # the view accepts the override: the key goes to the text, not to the shortcut
        e = QtGui.QKeyEvent(QtCore.QEvent.Type.ShortcutOverride, key.key(), key.keyboardModifiers())
        e.ignore()
        QtWidgets.QApplication.sendEvent(ed.view, e)
        return e.isAccepted()
    assert not taken()
    item = Text(ed, P(10, 10), PALETTE[0], 24)
    ed.scene.addItem(item)
    item.edit()
    assert taken()
    QtGui.QGuiApplication.clipboard().setText("pasted")
    QtTest.QTest.keyClick(ed.view, key.key(), key.keyboardModifiers())
    assert item.toPlainText() == "pasted" and len(ed.captures) == 1


# --- Steps entry and window (F-17, F-28) ------------------------------------------------------

def test_steps_entry_pages_and_saves_each_image(ed, tmp_path):
    folder = tmp_path / "out" / "2026-12-18_10-00-00_steps"
    for n, colour in ((1, "red"), (2, "green"), (3, "blue")):
        make_image(folder / f"{n:03d}.png", colour)
    ed.open_steps(folder)
    assert ed.windowTitle().endswith("1 / 3") and not ed.prev_action.isEnabled()
    add_shape(ed, "frame", 20, 20, 80, 60, PALETTE[3])
    ed.next_action.trigger()
    assert edited_path(folder / "001.png").exists() and ed.page == 1
    assert ed.image.pixelColor(5, 5) == QtGui.QColor("green")
    ed.go(1)
    assert not ed.next_action.isEnabled()
    ed.go(1)  # beyond the last: stays
    assert ed.page == 2
    ed.go(-2)
    # back on the first image, its frame still editable (F-80)
    assert annotations_path(folder / "001.png").exists() and [i.kind for i in annotations(ed)] == ["frame"]
    assert ed.render().pixelColor(20, 40) == QtGui.QColor(PALETTE[3])
    assert sorted(p.name for p in folder.iterdir()) == ["001.png", "001_edited.json", "001_edited.png",
                                                          "002.png", "003.png"]
    assert ed.strip.count() == 1  # the recording is one entry


def test_window_keeps_its_size_for_a_new_image(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png", size=(400, 300)), None)
    ed.resize(500, 400)
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-01_region.png", size=(60, 40)), None)
    assert ed.size() == QtCore.QSize(500, 400) and ed.isVisible()


def test_unreadable_capture_keeps_the_current_one(ed, tmp_path, caplog):
    good = make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    bad = tmp_path / "out" / "2026-12-18_10-00-01_region.png"
    bad.write_bytes(b"not a png")
    ed.open_capture(good, None)
    ed.open_entry(bad)
    assert ed.entry == good and "Could not open" in ed.problems[0] and "could not read" in caplog.text


# --- open editor (F-60) ------------------------------------------------------------------------

def active(ed):
    assert QtTest.QTest.qWaitForWindowActive(ed)  # shortcuts and focus need the real focus


def test_open_editor_shows_the_newest_capture_with_the_focus_in_the_image(ed, tmp_path):
    out = tmp_path / "out"
    make_image(out / "2026-12-18_10-00-00_region.png", "blue")
    newest = make_image(out / "2026-12-18_10-00-01_region.png", "green")
    ed.open_latest()
    active(ed)
    assert ed.isVisible() and ed.entry == newest and ed.strip.count() == 2 and ed.view.hasFocus()


def test_open_editor_shows_a_newest_recording_at_its_first_image(ed, tmp_path):
    out = tmp_path / "out"
    make_image(out / "2026-12-18_10-00-00_region.png", "blue")
    folder = out / "2026-12-18_10-00-01_steps"
    make_image(folder / "001.png", "red")
    make_image(folder / "002.png", "green")
    ed.open_latest()
    assert ed.entry == folder and ed.page == 0 and ed.image.pixelColor(5, 5) == QtGui.QColor("red")


def test_open_editor_on_an_open_window_keeps_image_and_annotations(ed, tmp_path):
    out = tmp_path / "out"
    first = make_image(out / "2026-12-18_10-00-00_region.png")
    ed.open_latest()
    frame = add_shape(ed, "frame", 20, 20, 80, 60)
    make_image(out / "2026-12-18_10-00-01_region.png")  # newer, but the window is open
    ed.open_latest()
    assert ed.entry == first and frame.scene() is ed.scene and ed.stack.count() == 1
    assert not edited_path(first).exists()  # nothing was saved or reloaded


def test_open_editor_on_an_empty_folder_and_nothing_crashes(ed, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", staticmethod(lambda *a: pytest.fail("dialog")))
    ed.open_latest()
    active(ed)
    assert ed.isVisible() and ed.background is None and ed.windowTitle() == "screenshot" and ed.strip.count() == 0
    assert "the capture folder is empty" in caplog.text
    QtGui.QGuiApplication.clipboard().clear()
    ed.copy()
    ed.save_as()
    ed.save_clicked()
    assert QtGui.QGuiApplication.clipboard().image().isNull() and "nothing to copy or save" in caplog.text
    for tool in ("number", "text", "frame", "crop", "select"):
        ed.set_tool(tool)
        QtTest.QTest.mouseClick(ed.view.viewport(), Qt.MouseButton.LeftButton, pos=QtCore.QPoint(50, 50))
    assert ed.scene.items() == [] and ed.stack.count() == 0
    for key, mods in ((Qt.Key.Key_Plus, Qt.KeyboardModifier.ControlModifier),
                      (Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier), (Qt.Key.Key_Home, Qt.KeyboardModifier.NoModifier),
                      (Qt.Key.Key_End, Qt.KeyboardModifier.NoModifier), (Qt.Key.Key_PageDown, Qt.KeyboardModifier.NoModifier),
                      (Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier), (Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier),
                      (Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier)):
        QtTest.QTest.keyClick(ed.view, key, mods)
    assert ed.zoom is None and ed.windowTitle() == "screenshot" and ed.problems == []


def test_open_editor_after_closing_shows_the_newest_again(ed, tmp_path):
    out = tmp_path / "out"
    first = make_image(out / "2026-12-18_10-00-00_region.png")
    ed.open_latest()
    ed.close()
    newest = make_image(out / "2026-12-18_10-00-01_region.png")
    ed.open_latest()
    assert ed.entry == newest
    for p in out.iterdir():
        p.unlink()
    ed.close()
    ed.open_latest()  # the folder is empty now: no image any more
    assert ed.background is None and ed.entry is None and first not in ed.pages


# --- zoom (F-61) -------------------------------------------------------------------------------

def zoomed_editor(ed, tmp_path, size=(400, 300)):
    ed.resize(800, 600)
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png", size=size), None)
    active(ed)
    ed.view.setFocus()


def wheel(widget, pos, dy, mods=Qt.KeyboardModifier.NoModifier, dx=0):
    e = QtGui.QWheelEvent(QtCore.QPointF(pos), QtCore.QPointF(widget.mapToGlobal(pos)), QtCore.QPoint(),
                          QtCore.QPoint(dx, dy), Qt.MouseButton.NoButton, mods, Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(widget, e)


def test_zoom_range_title_and_fitted_state(ed, tmp_path):
    zoomed_editor(ed, tmp_path)
    assert ed.zoom is None and ed.view.transform().m11() == 1  # small image: fitted is 100 %, as before
    ed.set_zoom(2)
    assert ed.zoom == 2 and ed.windowTitle().endswith("2026-12-18_10-00-00_region.png – 200 %")
    ed.set_zoom(50)
    assert ed.zoom == 8 and ed.windowTitle().endswith("– 800 %")
    ed.set_zoom(0.5)  # below fitted: fitted
    assert ed.zoom is None and ed.view.transform().m11() == 1 and "%" not in ed.windowTitle()


def test_zoom_keys(ed, tmp_path):
    zoomed_editor(ed, tmp_path, size=(3000, 2000))
    fitted = ed.view.transform().m11()
    assert fitted < 1
    ctrl = Qt.KeyboardModifier.ControlModifier
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Plus, ctrl)
    assert ed.zoom == pytest.approx(fitted * 1.25)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Plus, ctrl | Qt.KeyboardModifier.KeypadModifier)
    assert ed.zoom == pytest.approx(fitted * 1.25 ** 2)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Equal, ctrl)  # + without Shift on a US keyboard
    assert ed.zoom == pytest.approx(fitted * 1.25 ** 3)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Minus, ctrl)
    assert ed.zoom == pytest.approx(fitted * 1.25 ** 2)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_1, ctrl)
    assert ed.zoom == 1 and ed.windowTitle().endswith("– 100 %")
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_0, ctrl)
    assert ed.zoom is None and ed.view.transform().m11() == pytest.approx(fitted)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Minus, ctrl)  # not below fitted
    assert ed.zoom is None


def test_ctrl_wheel_zooms_at_the_pointer_and_the_wheel_scrolls(ed, tmp_path):
    zoomed_editor(ed, tmp_path, size=(3000, 2000))
    fitted = ed.view.transform().m11()
    vp, at = ed.view.viewport(), ed.view.mapFromScene(P(1000, 700))
    under = ed.view.mapToScene(at)
    wheel(vp, at, 120 * 3, Qt.KeyboardModifier.ControlModifier)
    assert ed.zoom == pytest.approx(fitted * 1.25 ** 3)
    assert QtCore.QLineF(ed.view.mapToScene(at), under).length() < 3  # same image point under the pointer
    v, h = ed.view.verticalScrollBar(), ed.view.horizontalScrollBar()
    before = (h.value(), v.value())
    wheel(vp, at, -120)
    assert v.value() > before[1] and h.value() == before[0]
    wheel(vp, at, -120, Qt.KeyboardModifier.ShiftModifier)
    assert h.value() > before[0] and ed.zoom == pytest.approx(fitted * 1.25 ** 3)


def test_middle_button_pans_and_the_left_button_still_draws(ed, tmp_path):
    zoomed_editor(ed, tmp_path)
    ed.set_zoom(4)
    ed.set_tool("frame")
    vp = ed.view.viewport()
    h, v = ed.view.horizontalScrollBar(), ed.view.verticalScrollBar()
    h.setValue(h.maximum() // 2)
    v.setValue(v.maximum() // 2)
    before = (h.value(), v.value())
    QtTest.QTest.mousePress(vp, Qt.MouseButton.MiddleButton, pos=QtCore.QPoint(200, 200))
    QtTest.QTest.mouseMove(vp, QtCore.QPoint(150, 170))
    QtTest.QTest.mouseRelease(vp, Qt.MouseButton.MiddleButton, pos=QtCore.QPoint(150, 170))
    assert (h.value(), v.value()) == (before[0] + 50, before[1] + 30) and annotations(ed) == []
    assert ed.tool == "frame" and vp.cursor().shape() == Qt.CursorShape.CrossCursor
    origin = ed.view.mapToScene(QtCore.QPoint(0, 0)).toPoint()
    p1, p2 = P(origin.x() + 10, origin.y() + 10), P(origin.x() + 40, origin.y() + 30)
    QtTest.QTest.mousePress(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(p1))
    QtTest.QTest.mouseMove(vp, ed.view.mapFromScene(p2))
    QtTest.QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(p2))
    [frame] = annotations(ed)
    assert frame.rect() == QtCore.QRectF(p1, p2)  # image pixels at any zoom
    ed.set_tool("select")
    QtTest.QTest.mouseClick(vp, Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(p1.x() + 15, p1.y())))
    assert frame.isSelected()  # hit on its line at 400 %


def test_resize_keeps_the_zoom_and_refits_only_when_fitted(ed, tmp_path):
    zoomed_editor(ed, tmp_path, size=(3000, 2000))
    fitted = ed.view.transform().m11()
    ed.resize(600, 500)
    QtWidgets.QApplication.processEvents()
    assert ed.zoom is None and ed.view.transform().m11() < fitted  # refitted
    ed.set_zoom(2)
    ed.resize(700, 550)
    QtWidgets.QApplication.processEvents()
    assert ed.zoom == 2 and ed.view.transform().m11() == 2


def test_paging_keeps_the_zoom_and_another_image_fits(ed, tmp_path):
    ed.resize(800, 600)
    folder = tmp_path / "out" / "2026-12-18_10-00-00_steps"
    for n in (1, 2, 3):
        make_image(folder / f"{n:03d}.png", size=(600, 400))
    other = make_image(tmp_path / "out" / "2026-12-18_10-00-01_region.png", size=(600, 400))
    ed.open_steps(folder)
    active(ed)
    ed.set_zoom(3)
    h, v = ed.view.horizontalScrollBar(), ed.view.verticalScrollBar()
    h.setValue(321)
    v.setValue(123)
    ed.next_action.trigger()
    assert ed.page == 1 and ed.zoom == 3 and (h.value(), v.value()) == (321, 123)
    assert ed.windowTitle().endswith("2 / 3 – 300 %")
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_End)
    assert ed.page == 2 and ed.zoom == 3 and (h.value(), v.value()) == (321, 123)
    ed.open_entry(other)
    assert ed.zoom is None and "%" not in ed.windowTitle()


# --- strip sizes (F-62) ------------------------------------------------------------------------

def stored(tmp_path):
    return json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["editor"]["strip"]


def test_strip_sizes_are_remembered_and_rendered(ed, tmp_path, caplog):
    caplog.set_level("INFO", "screenshot")
    ed.resize(1000, 800)
    ed.open_capture(make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png", size=(400, 240)), None)
    assert ed.strip.iconSize() == QtCore.QSize(120, 72) and ed.strip.height() == 72 + editor_module.LABEL_H
    for size in ((180, 108), (240, 144), (300, 180)):
        ed.strip_step(1)
        assert ed.strip.iconSize() == QtCore.QSize(*size) and ed.strip.height() == size[1] + editor_module.LABEL_H
        assert ed.strip.item(0).icon().availableSizes() == [QtCore.QSize(*size)]  # rendered anew
    ed.strip_step(1)  # there is no larger one
    assert stored(tmp_path) == 300 and ed.size() == QtCore.QSize(1000, 800)  # the window keeps its size
    assert "editor: strip size 300x180" in caplog.text
    settings = default_settings()
    settings["editor"]["strip"] = 240
    other = Editor(settings, tmp_path / "s.json", tmp_path)
    other.resize(1000, 800)
    other.fit_strip()
    assert other.strip.iconSize() == QtCore.QSize(240, 144)  # the remembered size at the next start


def test_strip_size_falls_back_when_the_window_shrinks(ed, tmp_path):
    ed.resize(1000, 800)
    ed.show()  # a hidden window gets its resize events only when shown
    ed.strip_step(1)
    ed.strip_step(1)
    ed.strip_step(1)
    ed.resize(1000, 400)  # half: 200, room for 240x144 (192) only
    QtWidgets.QApplication.processEvents()
    assert ed.strip.iconSize() == QtCore.QSize(240, 144) and stored(tmp_path) == 300
    ed.resize(1000, 200)  # the layout stops the window earlier; the strip still keeps to half of it
    QtWidgets.QApplication.processEvents()
    assert ed.strip.iconSize().width() < 240 and ed.strip.height() <= ed.height() / 2
    ed.resize(1000, 800)  # the wish comes back
    QtWidgets.QApplication.processEvents()
    assert ed.strip.iconSize() == QtCore.QSize(300, 180)
    ed.resize(1000, 400)
    QtWidgets.QApplication.processEvents()
    ed.strip_step(1)  # 300x180 would take more than half the window
    assert ed.strip.iconSize() == QtCore.QSize(240, 144) and stored(tmp_path) == 300


def test_ctrl_wheel_and_keys_on_the_strip(ed, tmp_path):
    ed.resize(1000, 800)
    make_image(tmp_path / "out" / "2026-12-18_10-00-00_region.png")
    ed.open_latest()
    active(ed)
    vp = ed.strip.viewport()
    wheel(vp, QtCore.QPoint(10, 10), 60, Qt.KeyboardModifier.ControlModifier)  # half a notch: nothing yet
    assert ed.strip.iconSize().width() == 120
    wheel(vp, QtCore.QPoint(10, 10), 60, Qt.KeyboardModifier.ControlModifier)
    assert ed.strip.iconSize().width() == 180 and ed.zoom is None
    ctrl = Qt.KeyboardModifier.ControlModifier
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Plus, ctrl)
    assert ed.strip.iconSize().width() == 240 and ed.zoom is None
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Minus, ctrl)
    assert ed.strip.iconSize().width() == 180
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Plus, ctrl)  # in the image: the image zoom
    assert ed.strip.iconSize().width() == 180 and ed.zoom == pytest.approx(1.25)


# --- keyboard (F-63) ---------------------------------------------------------------------------

def test_f6_moves_the_focus(ed, tmp_path, monkeypatch):
    strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_F6)
    assert ed.strip.hasFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_F6)
    assert ed.view.hasFocus()


def test_escape_in_stages_and_finally_closes_like_the_close_button(ed, tmp_path, monkeypatch):
    _older, _folder, newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    closes = []
    real = ed.closeEvent
    monkeypatch.setattr(ed, "closeEvent", lambda e: (closes.append(1), real(e)))
    ed.view.setFocus()
    ed.set_tool("text")
    QtTest.QTest.mouseClick(ed.view.viewport(), Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(20, 20)))
    QtTest.QTest.keyClicks(ed.view, "ab")
    ed.show_help()
    ed.activateWindow()  # the help may not have got the focus; Esc then reaches the editor
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Escape)  # 1. the key help
    assert not ed.help.isVisible() and ed.tool == "text" and ed.scene.focusItem() is not None
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Escape)  # 2. the caption
    [text] = annotations(ed)
    assert text.toPlainText() == "ab" and text.before is None and ed.stack.count() == 1 and ed.tool == "text"
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Escape)  # 3. the tool
    assert ed.tool == "select" and ed.isVisible() and closes == []
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Escape)  # 4. the window, saving as the close button does
    assert not ed.isVisible() and closes == [1] and edited_path(newest).exists()
    ed.present()
    active(ed)
    ed.set_tool("frame")
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Escape)  # the same stages in the strip
    assert ed.tool == "select" and ed.strip.hasFocus() and ed.isVisible()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Escape)
    assert not ed.isVisible() and closes == [1, 1]


def test_home_and_end_page_in_the_image_and_move_the_mark_in_the_strip(ed, tmp_path, monkeypatch):
    _older, folder, _newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.open_entry(folder)
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_End)
    assert ed.page == 1 and ed.image.pixelColor(5, 5) == QtGui.QColor("green")
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Home)
    assert ed.page == 0 and ed.image.pixelColor(5, 5) == QtGui.QColor("red")
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_End)
    assert ed.strip.currentRow() == 2 and ed.page == 0 and ed.entry == folder  # list meaning, nothing opens
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Home)
    assert ed.strip.currentRow() == 0 and ed.page == 0


def test_home_while_editing_a_caption_moves_the_text_cursor(ed, tmp_path):
    folder = tmp_path / "out" / "2026-12-18_10-00-00_steps"
    for n in (1, 2):
        make_image(folder / f"{n:03d}.png")
    ed.open_steps(folder)
    active(ed)
    ed.go(1)
    ed.set_tool("text")
    QtTest.QTest.mouseClick(ed.view.viewport(), Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(20, 20)))
    QtTest.QTest.keyClicks(ed.view, "ab")
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Home)
    QtTest.QTest.keyClicks(ed.view, "X")
    assert ed.page == 1 and ed.scene.focusItem().toPlainText() == "Xab"


# --- focus and paging with the arrow keys (F-64) ---------------------------------------------

def test_left_and_right_in_the_image_open_the_neighbours_in_strip_order(ed, tmp_path, monkeypatch):
    older, folder, newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)  # newest is the first entry: nothing
    assert opened == [] and ed.entry == newest
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right)
    assert ed.entry == folder and ed.page == 0 and ed.image.pixelColor(5, 5) == QtGui.QColor("red")
    assert ed.strip.currentRow() == 1 and ed.view.hasFocus()  # the mark follows, the focus stays
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right)  # older is the last entry: nothing more
    assert opened == [folder, older] and ed.entry == older and ed.strip.currentRow() == 2
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)
    assert ed.entry == folder and ed.page == 0 and ed.strip.currentRow() == 1


def test_left_and_right_save_silently_and_keep_a_failed_image_once(ed, tmp_path, monkeypatch):
    _older, folder, newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    add_shape(ed, "frame", 20, 20, 80, 60)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right)
    assert edited_path(newest).exists() and ed.entry == folder  # F-36
    add_shape(ed, "frame", 20, 20, 80, 60)

    def broken(_image, target):
        raise OSError(f"could not write {target}: disk full")
    monkeypatch.setattr(editor_module, "write_image", broken)
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)
    assert ed.entry == folder and "disk full" in ed.problems[0] and ed.strip.currentRow() == 1
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)  # second attempt goes ahead without the annotations
    assert ed.entry == newest and not edited_path(folder / "001.png").exists()


def test_right_from_an_image_outside_the_strip_opens_the_newest(ed, tmp_path, monkeypatch):
    _older, _folder, newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    pixmap = QtGui.QPixmap(50, 40)
    pixmap.fill(QtGui.QColor("blue"))
    ed.open_capture(None, pixmap)  # a capture that could not be saved is not in the strip
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)
    assert ed.entry is None
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right)
    assert ed.entry == newest


def test_down_and_up_move_the_focus_and_a_click_into_the_image_takes_it(ed, tmp_path, monkeypatch):
    _older, _folder, newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Down)
    assert ed.strip.hasFocus() and ed.strip.currentRow() == 0
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)  # the strip keeps its own arrows
    assert ed.strip.currentRow() == 1 and opened == [] and ed.strip.hasFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Up)
    assert ed.view.hasFocus() and ed.entry == newest and opened == []
    for tool in ("select", "frame", "arrow", "text", "number", "blur", "redact", "crop"):
        ed.set_tool(tool)
        ed.strip.setFocus()
        QtTest.QTest.mouseClick(ed.view.viewport(), Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(30, 30)))
        assert ed.view.hasFocus(), tool
        ed.commit()


def test_ctrl_left_and_right_page_in_the_image_and_in_the_strip(ed, tmp_path, monkeypatch):
    _older, folder, _newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.open_entry(folder)
    ctrl = Qt.KeyboardModifier.ControlModifier
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right, ctrl)
    assert ed.entry == folder and ed.page == 1 and ed.view.hasFocus()
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Left, ctrl)
    assert ed.page == 0 and ed.strip.currentRow() == 1 and ed.strip.hasFocus()  # the list's own Ctrl+Left is off
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right, ctrl)
    assert ed.page == 1 and ed.strip.currentRow() == 1


def test_arrow_keys_do_not_scroll_a_zoomed_image(ed, tmp_path):
    zoomed_editor(ed, tmp_path)
    ed.set_zoom(4)
    h, v = ed.view.horizontalScrollBar(), ed.view.verticalScrollBar()
    h.setValue(h.maximum() // 2)
    v.setValue(v.maximum() // 2)
    before = (h.value(), v.value())
    frame = add_shape(ed, "frame", 20, 20, 80, 60)
    frame.setSelected(True)  # a selected annotation does not change that
    for key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up):
        for mods in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.AltModifier):
            QtTest.QTest.keyClick(ed.view, key, mods)
    assert (h.value(), v.value()) == before and ed.view.hasFocus() and frame.pos() == P(0, 0)


def test_arrows_while_editing_a_caption_only_move_the_text_cursor(ed, tmp_path, monkeypatch):
    _older, folder, _newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.open_entry(folder)
    ed.go(1)
    ed.view.setFocus()
    ed.set_tool("text")
    QtTest.QTest.mouseClick(ed.view.viewport(), Qt.MouseButton.LeftButton, pos=ed.view.mapFromScene(P(20, 20)))
    QtTest.QTest.keyClicks(ed.view, "ab")
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)
    QtTest.QTest.keyClicks(ed.view, "X")
    assert ed.scene.focusItem().toPlainText() == "aXb"
    # where Ctrl+arrows and Up/Down put the text cursor differs on macOS; only check that they trigger nothing
    ctrl = Qt.KeyboardModifier.ControlModifier
    for key, mods in ((Qt.Key.Key_Left, ctrl), (Qt.Key.Key_Right, ctrl), (Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier),
                      (Qt.Key.Key_Up, Qt.KeyboardModifier.NoModifier), (Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier)):
        QtTest.QTest.keyClick(ed.view, key, mods)
    assert ed.entry == folder and ed.page == 1 and ed.view.hasFocus()
    assert ed.scene.focusItem().toPlainText() == "aXb"


def test_the_focus_frame_keeps_the_layout(ed, tmp_path, monkeypatch):
    strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    QtWidgets.QApplication.processEvents()
    geometry = (ed.view.geometry(), ed.view.viewport().geometry(), ed.strip.geometry())
    assert ed.view.frameWidth() == ed.strip.frameWidth() == 2
    ed.strip.setFocus()
    QtWidgets.QApplication.processEvents()
    assert (ed.view.geometry(), ed.view.viewport().geometry(), ed.strip.geometry()) == geometry
    assert "#0078d4" in ed.centralWidget().styleSheet()


# --- strip pages (F-69) ------------------------------------------------------------------------

def many_captures(tmp_path, n):
    """`n` captures, newest first as the strip lists them."""
    paths = [make_image(tmp_path / "out" / f"2026-12-18_10-{i // 60:02d}-{i % 60:02d}_region.png", size=(20, 12))
             for i in range(n)]
    return paths[::-1]


def kinds(ed):
    """The strip as '<' (newer), '>' (older) and 'c' (capture)."""
    data = [ed.strip.item(r).data(Qt.ItemDataRole.UserRole) for r in range(ed.strip.count())]
    return "".join({-1: "<", 1: ">"}.get(d, "c") if isinstance(d, int) else "c" for d in data)


def test_strip_pages_show_triangles_only_where_there_are_more(ed, tmp_path):
    captures = many_captures(tmp_path, 20)
    ed.open_capture(captures[0], None)
    assert kinds(ed) == "c" * 20  # one full page: no triangle
    captures = many_captures(tmp_path, 45)
    ed.open_capture(captures[0], None)
    assert kinds(ed) == "c" * 20 + ">" and ed.strip.item(20).toolTip() == "Older captures"
    assert ed.strip.item(20).text() == "" and ed.strip.item(20).data(Qt.ItemDataRole.AccessibleTextRole) == "Older captures"
    ed.page_strip(1)
    assert kinds(ed) == "<" + "c" * 20 + ">" and ed.strip.item(0).toolTip() == "Newer captures"
    assert ed.strip.item(1).toolTip() == captures[20].name
    ed.page_strip(1)
    assert kinds(ed) == "<" + "c" * 5  # the last page holds the rest
    assert ed.strip.item(5).toolTip() == captures[44].name and ed.entry == captures[0]


def test_a_triangle_pages_without_opening_and_sets_the_mark(ed, tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    captures = many_captures(tmp_path, 45)
    ed.resize(800, 600)
    ed.open_capture(captures[0], None)
    active(ed)
    opened = []
    monkeypatch.setattr(ed, "open_entry", opened.append)
    bar = ed.strip.horizontalScrollBar()
    ed.strip.itemClicked.emit(ed.strip.item(20))  # click on "Older captures"
    QtWidgets.QApplication.processEvents()  # nothing scrolls it away later
    assert ed.strip_page == 1 and ed.entry == captures[0] and opened == []
    assert kinds(ed)[ed.strip.currentRow()] == ">" and bar.value() == bar.maximum() > 0  # on the same triangle, in view
    assert ed.strip.viewport().rect().intersects(ed.strip.visualItemRect(ed.strip.item(21)))
    assert "editor: strip page 2 of 3" in caplog.text
    ed.strip.setFocus()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Return)  # Enter on "Older captures": the last page has none
    assert ed.strip_page == 2 and ed.strip.currentItem().toolTip() == captures[44].name  # its last capture
    assert opened == [] and ed.strip.hasFocus() and bar.value() == bar.maximum()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Home)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Space)  # space on "Newer captures": one page per press
    QtWidgets.QApplication.processEvents()
    assert ed.strip_page == 1 and kinds(ed)[ed.strip.currentRow()] == "<" and ed.strip.currentRow() == 0
    assert bar.value() == bar.minimum() and opened == []
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Space)  # the first page has no "Newer captures"
    assert ed.strip_page == 0 and ed.strip.currentRow() == 0 and ed.strip.currentItem().toolTip() == captures[0].name
    assert bar.value() == bar.minimum() and ed.entry == captures[0] and opened == []
    assert "editor: strip page 1 of 3" in caplog.text
    ed.strip.itemClicked.emit(ed.strip.item(20))
    ed.strip.itemClicked.emit(ed.strip.item(0))  # a click on "Newer captures"
    assert ed.strip_page == 0 and ed.strip.currentRow() == 0 and opened == []


def test_left_and_right_on_a_triangle_page_with_the_mark_on_a_capture(ed, tmp_path, monkeypatch):
    captures = many_captures(tmp_path, 45)
    ed.resize(800, 600)
    ed.open_capture(captures[0], None)
    active(ed)
    opened = []
    monkeypatch.setattr(ed, "open_entry", opened.append)
    ed.strip.setFocus()
    bar = ed.strip.horizontalScrollBar()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_End)  # "Older captures"
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Left)  # the other arrow only moves the mark
    assert ed.strip_page == 0 and ed.strip.currentRow() == 19
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)  # on "Older captures": the first capture of page two
    QtWidgets.QApplication.processEvents()
    assert ed.strip_page == 1 and ed.strip.currentItem().toolTip() == captures[20].name and bar.value() == bar.minimum()
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Left)  # onto "Newer captures"
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)  # and off it again
    assert ed.strip_page == 1 and ed.strip.currentRow() == 1
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Left)
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Left)  # on "Newer captures": the last capture of page one
    QtWidgets.QApplication.processEvents()
    assert ed.strip_page == 0 and ed.strip.currentItem().toolTip() == captures[19].name
    assert bar.value() == bar.maximum() > 0
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Home)
    for _ in range(60):  # a held key runs through all captures and pages, then stops
        QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Right)
    assert ed.strip_page == 2 and ed.strip.currentItem().toolTip() == captures[44].name
    for _ in range(60):
        QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_Left)
    assert ed.strip_page == 0 and ed.strip.currentRow() == 0 and opened == [] and ed.entry == captures[0]


def test_left_and_right_in_the_image_cross_the_pages_and_stop_at_the_ends(ed, tmp_path):
    captures = many_captures(tmp_path, 45)
    ed.open_capture(captures[0], None)
    active(ed)
    ed.view.setFocus()
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)  # the very newest: nothing
    assert ed.entry == captures[0] and ed.strip_page == 0
    ed.open_entry(captures[19])
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right)  # last of page one: first of page two
    assert ed.entry == captures[20] and ed.strip_page == 1 and ed.strip.currentRow() == 1 and kinds(ed)[0] == "<"
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)  # and back, over the triangle
    assert ed.entry == captures[19] and ed.strip_page == 0 and ed.strip.currentRow() == 19
    ed.open_entry(captures[44])
    assert ed.strip_page == 2 and ed.strip.currentItem().toolTip() == captures[44].name
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Right)  # the very oldest: nothing
    assert ed.entry == captures[44] and ed.problems == []
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)
    assert ed.entry == captures[43] and ed.strip_page == 2
    ed.page_strip(-1)
    ed.page_strip(-1)  # the strip shows another page than the image
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_Left)  # starts from the image shown, the strip follows
    assert ed.entry == captures[42] and ed.strip_page == 2


def test_a_new_capture_and_open_editor_return_the_strip_to_page_one(ed, tmp_path):
    captures = many_captures(tmp_path, 45)
    ed.open_latest()
    ed.page_strip(1)
    ed.page_strip(1)
    newest = make_image(tmp_path / "out" / "2026-12-18_11-00-00_region.png", size=(20, 12))
    ed.open_capture(newest, None)
    assert ed.strip_page == 0 and ed.strip.currentRow() == 0 and ed.entry == newest
    ed.page_strip(1)
    ed.open_latest()  # the window is open: the image stays, the strip returns
    assert ed.strip_page == 0 and kinds(ed) == "c" * 20 + ">" and ed.entry == newest
    ed.open_entry(captures[30])
    pixmap = QtGui.QPixmap(50, 40)
    pixmap.fill(QtGui.QColor("blue"))
    ed.open_capture(None, pixmap)  # a capture that could not be saved
    assert ed.strip_page == 0
    ed.open_entry(captures[30])
    ed.close()
    ed.open_latest()  # a closed window: the newest
    assert ed.strip_page == 0 and ed.entry == newest


def test_the_triangles_grow_with_the_strip(ed, tmp_path):
    captures = many_captures(tmp_path, 45)
    ed.resize(1000, 800)
    ed.open_capture(captures[0], None)
    ed.page_strip(1)
    for size in editor_module.THUMBS:
        while ed.strip.iconSize().width() < size[0]:
            ed.strip_step(1)
        assert ed.strip.iconSize() == QtCore.QSize(*size)
        images = []
        for row in (0, ed.strip.count() - 1):
            icon = ed.strip.item(row).icon()
            assert QtCore.QSize(*size) in icon.availableSizes()
            image = icon.pixmap(QtCore.QSize(*size)).toImage()
            assert image.size() == QtCore.QSize(*size)
            alpha = [x for x in range(size[0]) for y in range(size[1]) if image.pixelColor(x, y).alpha() > 128]
            assert max(alpha) - min(alpha) > size[1] / 3  # drawn, about half the height wide
            images.append(sum(alpha) / len(alpha) - size[0] / 2)  # the base side has more pixels
        assert images[0] > 0 > images[1]  # newer points left, older right
    assert kinds(ed) == "<" + "c" * 20 + ">"  # the page stays with the size


# --- focus on showing, green frame for Steps (F-66) -------------------------------------------

def test_showing_the_editor_puts_the_focus_into_the_image(ed, tmp_path, monkeypatch):
    strip_with_three(ed, tmp_path, monkeypatch)
    ed.strip.setFocus()
    ed.present()  # e.g. Open editor on the open window, or a new capture
    assert ed.view.hasFocus()


def frame_colour(ed, widget=None):
    """The frame as painted into the window: on offscreen, grabWindow copies the backing store
    without repainting, unlike widget.grab(), which repaints and so hid a missing update (F-66)."""
    widget = widget or ed.view
    for _ in range(3):
        QtWidgets.QApplication.processEvents()
    at = widget.mapTo(ed, QtCore.QPoint(0, widget.height() // 2))
    return ed.screen().grabWindow(ed.winId()).toImage().pixelColor(at).name()


def test_the_frame_colour_follows_left_and_right_with_the_focus_in_the_image(ed, tmp_path, monkeypatch):
    strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    assert frame_colour(ed) == "#0078d4"
    seen = []
    for key in (Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Right):  # capture -> first Steps image -> ...
        QtTest.QTest.keyClick(ed.view, key)
        seen.append(frame_colour(ed))
    assert seen == ["#5fd35f", "#0078d4", "#5fd35f"] and ed.view.hasFocus()


def test_the_frame_is_green_for_steps_images_and_blue_otherwise(ed, tmp_path):
    out = tmp_path / "out"
    folder = out / "2026-12-18_10-00-00_steps"
    for n in (1, 2, 3):
        make_image(folder / f"{n:03d}.png")
    single = out / "2026-12-18_10-00-01_steps"
    make_image(single / "001.png")
    capture = make_image(out / "2026-12-18_10-00-02_region.png")
    ed.open_steps(folder)
    active(ed)
    assert ed.view.hasFocus()
    seen = []
    for i in (0, 1, 2):
        ed.go_to(i)
        seen.append((ed.view.property("steps"), frame_colour(ed)))
    assert seen == [("end", "#5fd35f"), ("mid", "#1e7d32"), ("end", "#5fd35f")]
    ed.open_steps(single)
    assert (ed.view.property("steps"), frame_colour(ed)) == ("end", "#5fd35f")
    ed.open_capture(capture, None)
    assert (ed.view.property("steps"), frame_colour(ed)) == ("", "#0078d4")
    ed.open_steps(folder)
    ed.strip.setFocus()  # without the focus: no frame; the strip's stays blue
    assert frame_colour(ed) != "#5fd35f"
    assert frame_colour(ed, ed.strip) == "#0078d4"


# --- key help (F-65) ---------------------------------------------------------------------------

def test_f1_shows_the_keys_and_the_current_hotkeys_and_closes_again(ed, tmp_path):
    ed.open_latest()
    active(ed)
    ed.settings["hotkeys"] = {**ed.settings["hotkeys"], "region": "Ctrl+Shift+X"}  # as the settings dialog does
    QtTest.QTest.keyClick(ed.view, Qt.Key.Key_F1)
    assert ed.help.isVisible() and ed.help.parent() is ed
    text = ed.help.text()
    assert "Ctrl+Shift+X" in text and "Region" in text and "Ctrl+Alt+E" in text and "Open editor" in text
    assert "Frame tool" in text and "In the strip: open the marked capture" in text
    QtTest.QTest.keyClick(ed.help, Qt.Key.Key_Escape)
    assert not ed.help.isVisible()
    help_button = next(a for a in ed.findChildren(QtGui.QAction) if a.text() == "?")
    assert "F1" in help_button.toolTip()
    help_button.trigger()
    assert ed.help.isVisible()
    QtTest.QTest.keyClick(ed.help, Qt.Key.Key_F1)
    assert not ed.help.isVisible()
    help_button.trigger()
    QtTest.QTest.mouseClick(ed.help, Qt.MouseButton.LeftButton)
    assert not ed.help.isVisible()
    help_button.trigger()
    ed.set_tool("frame")
    ed.escape()  # Esc reaching the editor closes it too, the tool stays
    assert not ed.help.isVisible() and ed.tool == "frame"


def test_the_help_follows_always_on_top_and_hides_with_the_editor(ed, tmp_path):
    ed.open_latest()
    ed.top_action.trigger()
    ed.show_help()
    assert ed.help.isVisible() and ed.help.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    ed.hide()  # as for a capture (F-06)
    assert not ed.help.isVisible()


def test_help_lists_every_toolbar_shortcut_and_readme_every_help_line(ed):
    ed.show_help()
    text = ed.help.text()
    native = QtGui.QKeySequence.SequenceFormat.NativeText
    for act in ed.findChildren(QtGui.QAction):
        if act.shortcut().toString() and act.text():
            assert html.escape(act.shortcut().toString(native)) in text, act.text()
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    for _keys, line in editor_module.HELP_KEYS:
        assert line in readme


# --- toolbar icons (F-68) ----------------------------------------------------------------------

def test_every_toolbar_button_has_an_icon_and_a_tooltip_with_its_key(ed):
    bar = ed.findChild(QtWidgets.QToolBar)
    assert bar.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly and bar.iconSize() == QtCore.QSize(24, 24)
    native = QtGui.QKeySequence.SequenceFormat.NativeText
    buttons = [a for a in bar.actions() if not a.isSeparator() and not isinstance(a, QtWidgets.QWidgetAction)]
    assert [a.text() for a in buttons] == ["Play", "Select", "Frame", "Arrow", "Text", "Number", "Blur", "Redact",
                                          "Suggest redactions", "Crop", "Reset crop", "Undo", "Redo", "Delete", "Copy", "Paste", "Copy text", "Save", "Save as", "< Prev", "Next >",
                                          "Always on top", "?"]
    pixels = set()
    for act in buttons:
        assert not act.icon().isNull(), act.text()
        assert act.shortcut().toString(native) in act.toolTip(), act.text()
        image = act.icon().pixmap(24, 24).toImage()
        pixels.add(bytes(image.constBits()))
        assert any(image.pixelColor(x, y).alpha() for x in range(24) for y in range(24)), act.text()  # drawn
    assert len(pixels) == len(buttons)  # no two alike
    assert ed.tool_actions["frame"].toolTip() == "Frame (R)" and ed.save_action.toolTip().startswith("Save (")
    page_up = QtGui.QKeySequence(Qt.Key.Key_PageUp).toString(native)  # "PgUp", on macOS a symbol
    assert ed.prev_action.toolTip() == f"Previous image ({page_up})" and ed.top_action.toolTip() == "Always on top"
    icon = ed.save_action.icon()  # disabled until a change: its own, paler pixmap
    normal = icon.pixmap(24, 24, QtGui.QIcon.Mode.Normal).toImage()
    disabled = icon.pixmap(24, 24, QtGui.QIcon.Mode.Disabled).toImage()
    assert normal != disabled
    text = ed.palette().color(QtGui.QPalette.ColorRole.ButtonText)
    assert any(normal.pixelColor(x, y).rgb() == text.rgb() for x in range(24) for y in range(24))  # theme colour


# --- copy text (F-70, F-71: bundled Tesseract) -------------------------------------------------

LINES = ("Größe der Datei überschreitet das Limit", "Click Save to keep your changes")


def text_capture(path, lines=LINES):
    """Dark text at about 12 pt on white, drawn here so the test does not depend on a file."""
    img = QtGui.QImage(420, 40 * len(lines) + 20, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    font = p.font()
    font.setPixelSize(16)
    p.setFont(font)
    p.setPen(QtGui.QColor("black"))
    for i, line in enumerate(lines):
        p.drawText(10, 40 * (i + 1), line)
    p.end()
    assert any(img.pixelColor(x, 30).lightness() < 128 for x in range(420)), "no font: the text was not drawn"
    path.parent.mkdir(parents=True, exist_ok=True)
    assert img.save(str(path))
    return path


@pytest.fixture
def ed_with(qapp, tmp_path, monkeypatch):
    """An editor whose Tesseract check returned `version` (None: not available)."""
    made = []

    def make(version):
        monkeypatch.setattr(editor_module, "tesseract", lambda: version)
        made.append(Editor(default_settings(), tmp_path / "settings.json", tmp_path / "out"))
        return made[-1]
    yield make
    for e in made:
        e.stop_ocr()
        e.hide()


def wait_done(e):
    """Process events until the recognition has ended (PySide has no qWaitFor); at most 40 s."""
    clock = QtCore.QElapsedTimer()
    clock.start()
    while e.ocr is not None and clock.elapsed() < 40000:
        QtCore.QCoreApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.WaitForMoreEvents)
    assert e.ocr is None


def recognise(e):
    """Start Copy text and wait until it ended; returns the temporary image it used."""
    e.ocr_action.trigger()
    assert e.ocr is not None and not e.ocr_action.isEnabled()
    png = Path(e.ocr[1])
    assert png.exists() and e.statusBar().currentMessage() == "Recognising text…"
    wait_done(e)
    assert not png.exists() and not Path(f"{png}.txt").exists() and e.ocr_action.isEnabled()
    return png


def test_ocr_text_removes_empty_lines_only_at_the_start_and_the_end():
    assert editor_module.ocr_text("\n  \nA  b\n\n  c \n \n\f") == "A  b\n\n  c "
    assert editor_module.ocr_text(" \n\f") == ""


def test_the_bundled_tesseract_is_logged_and_without_its_languages_copy_text_is_disabled(
        qapp, tmp_path, monkeypatch, ed_with, caplog):
    caplog.set_level("INFO", "screenshot")
    assert editor_module.tesseract().startswith("5.")
    assert f"(bundled), deu+eng from {ocr.TESSDATA}" in caplog.text
    monkeypatch.setattr(ocr, "TESSDATA", tmp_path)  # a broken package: no language files
    assert editor_module.tesseract() is None
    assert "cannot be loaded" in caplog.text and "deu, eng.traineddata missing" in caplog.text
    e = ed_with(None)
    e.open_capture(text_capture(tmp_path / "out" / "2026-12-20_10-00-00_region.png"), None)
    assert not e.ocr_action.isEnabled() and e.ocr_action.toolTip().startswith("Text recognition is not available")
    e.copy_text()  # as the key would; nothing starts
    assert e.ocr is None


def test_the_recognition_process_hands_over_the_error_in_its_result_file(tmp_path):
    result = tmp_path / "missing.png.txt"
    assert ocr.recognise(str(tmp_path / "missing.png"), str(result)) == 1
    assert "cannot read" in result.read_text(encoding="utf-8")


def test_the_recognition_process_reads_german_and_english(qapp, tmp_path):
    png, result = text_capture(tmp_path / "c.png"), tmp_path / "c.png.txt"
    assert ocr.recognise(str(png), str(result)) == 0
    text = result.read_text(encoding="utf-8")
    if "Größe der Datei" in text and "Click Save" in text:
        return
    import tesserocr  # what Tesseract reads from the file itself, to tell the pixel hand-over from Tesseract
    img = QtGui.QImage(str(png)).convertToFormat(QtGui.QImage.Format.Format_RGB888)
    buf = bytes(img.constBits())
    with tesserocr.PyTessBaseAPI(path=str(ocr.TESSDATA), lang=ocr.LANGS) as api:
        api.SetImageFile(str(png))
        own = api.GetUTF8Text()
    pytest.fail(f"recognise: {text!r}; Tesseract from the file: {own!r}; image {img.width()}x{img.height()}, "
                f"{img.bytesPerLine()} bytes per line, buffer {len(buf)} bytes, {buf.count(0)} black, "
                f"{img.dotsPerMeterX()} dots per metre")


def test_tesseract_reads_the_capture_without_annotations_cut_to_the_crop(ed, tmp_path):
    img = QtGui.QImage(200, 120, QtGui.QImage.Format.Format_RGB32)
    img.fill(QtGui.QColor("white"))
    QtGui.QPainter(img).fillRect(30, 20, 10, 10, QtGui.QColor("black"))  # the painter ends with the statement
    img.save(str(tmp_path / "c.png"))
    ed.open_capture(tmp_path / "c.png", None)
    add_shape(ed, "frame", 0, 0, 199, 119, colour="#ff0000")
    ed.crop_to(QtCore.QRectF(20, 10, 100, 50))
    seen = ed.ocr_image()
    assert seen.size() == QtCore.QSize(200, 100)  # twice the crop
    assert seen.pixelColor(30, 30).lightness() < 50 and seen.pixelColor(150, 80).lightness() > 200
    assert all(seen.pixelColor(x, y).red() == seen.pixelColor(x, y).green()  # no red frame
               for x in range(0, 200, 3) for y in range(0, 100, 3))
    add_shape(ed, "redact", 20, 10, 35, 40)  # F-76: the left and the right half of the black square
    add_shape(ed, "blur", 35, 10, 60, 40)
    seen = ed.ocr_image()
    assert all(seen.pixelColor(x, y).lightness() > 200 for x in range(0, 200, 3) for y in range(0, 100, 3))
    assert ed.image.pixelColor(32, 25) == QtGui.QColor("black")  # the capture itself is untouched


def test_a_failing_recognition_is_reported_with_its_stderr(ed_with, tmp_path, monkeypatch, caplog):
    e = ed_with("5")
    e.open_capture(text_capture(tmp_path / "c.png"), None)
    monkeypatch.setattr(ocr, "command", lambda png, txt: (sys.executable, [png]))  # Python fails on the PNG as a script
    recognise(e)
    assert e.statusBar().currentMessage() == "Text recognition failed, details in the log"
    assert "exit code 1" in caplog.text and "Error" in caplog.text  # Python's error from stderr
    monkeypatch.setattr(ocr, "command", lambda png, txt: (sys.executable, ["-c", "pass"]))  # ends well, writes nothing
    recognise(e)
    assert e.statusBar().currentMessage() == "Text recognition failed, details in the log"
    assert "exit code 0 (NormalExit), result file missing" in caplog.text
    crash = "import os, sys; open(sys.argv[1], 'w').write('secret text'); os._exit(3)"
    monkeypatch.setattr(ocr, "command", lambda png, txt: (sys.executable, ["-c", crash, txt]))  # dies after writing
    recognise(e)
    assert "exit code 3 (NormalExit), result file written" in caplog.text and "secret text" not in caplog.text
    monkeypatch.setattr(ocr, "command", lambda png, txt: (str(tmp_path / "missing" / "screenshot"), []))
    e.ocr_action.trigger()  # not recognise(): Windows reports the failed start before trigger returns
    wait_done(e)
    assert e.statusBar().currentMessage().startswith("Could not start the text recognition") and e.ocr_action.isEnabled()


def test_copy_text_copies_the_text_of_the_image_also_when_the_image_changes(ed, tmp_path, caplog):
    caplog.set_level("INFO", "screenshot")
    ed.open_capture(text_capture(tmp_path / "c.png"), None)
    ed.ocr_action.trigger()
    ed.open_capture(make_image(tmp_path / "blank.png"), None)  # meanwhile another image
    wait_done(ed)
    text = QtGui.QGuiApplication.clipboard().text()
    assert "Größe der Datei" in text and "Click Save" in text and text == text.strip()
    assert ed.statusBar().currentMessage() == f"Copied {len(text)} characters"
    assert f"{len(text)} characters of recognised text copied" in caplog.text


def test_no_text_leaves_the_clipboard(ed, tmp_path):
    ed.open_capture(make_image(tmp_path / "blank.png"), None)
    QtGui.QGuiApplication.clipboard().setText("keep")
    recognise(ed)
    assert QtGui.QGuiApplication.clipboard().text() == "keep"
    assert ed.statusBar().currentMessage() == "No text found in the image"


def test_a_slow_recognition_is_aborted_and_quit_kills_a_running_one(ed, tmp_path, monkeypatch):
    ed.open_capture(text_capture(tmp_path / "c.png"), None)
    monkeypatch.setattr(editor_module, "OCR_TIMEOUT", 1)
    recognise(ed)
    assert "aborted" in ed.statusBar().currentMessage()
    monkeypatch.setattr(editor_module, "OCR_TIMEOUT", 30000)
    ed.ocr_action.trigger()
    proc, png, *_ = ed.ocr
    ed.close()  # only hides: the recognition goes on
    assert ed.ocr is not None
    ed.stop_ocr()  # what Quit does
    assert ed.ocr is None and proc.state() == QtCore.QProcess.ProcessState.NotRunning and not Path(png).exists()


# --- suggest redactions (F-83) -----------------------------------------------------------------

CONTACT = ("Mail: max.muster@example.com", "Rechnung vom 23.12.2026", "Tel: 040 1234567")


def suggest(e):
    e.suggest_action.trigger()
    assert e.ocr is not None and not e.suggest_action.isEnabled() and not e.ocr_action.isEnabled()
    wait_done(e)
    assert e.suggest_action.isEnabled() and e.ocr_action.isEnabled()


def dark(image, x1, y1, x2, y2):
    """Pixels of `image` in the rectangle that are neither white nor covered: visible text."""
    return sum(image.pixelColor(x, y).lightness() < 128 for x in range(x1, x2) for y in range(y1, y2))


def test_suggested_redactions_cover_the_values_as_one_undo_step(ed, tmp_path, caplog):
    caplog.set_level("INFO", "screenshot")
    ed.open_capture(text_capture(tmp_path / "c.png", CONTACT), None)
    QtGui.QGuiApplication.clipboard().setText("keep")
    suggest(ed)
    areas = sorted((i.pixels() for i in annotations(ed)), key=lambda r: r.top())
    assert [i.kind for i in annotations(ed)] == ["redact", "redact"]
    assert areas[0].top() < 32 < areas[0].bottom() and areas[1].top() < 112 < areas[1].bottom()  # lines 1 and 3
    assert areas[0].left() > 30 and areas[1].left() > 20  # "Mail:" and "Tel:" stay
    right = max(x for x in range(420) if dark(ed.image, x, 20, x + 1, 50))  # where the address ends
    assert areas[0].right() >= right
    assert ed.statusBar().currentMessage() == "2 areas redacted, please check the image"
    assert QtGui.QGuiApplication.clipboard().text() == "keep" and not ed.scene.selectedItems()
    assert "max.muster" not in caplog.text and "1234567" not in caplog.text
    suggest(ed)  # what is covered already is not proposed again
    assert len(annotations(ed)) == 2
    assert ed.statusBar().currentMessage().startswith("No e-mail address, IBAN or phone number found")
    ed.stack.undo()
    assert annotations(ed) == []


def test_suggestions_fit_a_crop_and_look_under_a_blur(ed, tmp_path):
    ed.open_capture(text_capture(tmp_path / "c.png", CONTACT), None)
    add_shape(ed, "blur", 0, 90, 300, 119)
    ed.crop_to(QtCore.QRectF(5, 85, 400, 50))
    suggest(ed)
    [item] = [i for i in annotations(ed) if i.kind == "redact"]
    assert item.pixels().top() < 112 < item.pixels().bottom() and item.pixels().left() > 20
    assert ed.crop.contains(QtCore.QRectF(item.pixels()))
    assert ed.statusBar().currentMessage() == "1 area redacted, please check the image"


def test_suggestions_are_dropped_when_another_image_is_shown(ed, tmp_path):
    ed.open_capture(text_capture(tmp_path / "c.png", CONTACT), None)
    ed.suggest_action.trigger()
    ed.open_capture(make_image(tmp_path / "blank.png"), None)
    wait_done(ed)
    assert annotations(ed) == [] and "nothing was redacted" in ed.statusBar().currentMessage()


def test_without_tesseract_suggest_redactions_is_disabled(ed_with, tmp_path):
    e = ed_with(None)
    e.open_capture(text_capture(tmp_path / "c.png", CONTACT), None)
    assert not e.suggest_action.isEnabled() and "not available" in e.suggest_action.toolTip()


# --- dragging out of the strip (F-84) ----------------------------------------------------------

@pytest.fixture
def dragged(monkeypatch):
    """Every drag started: (file names, allowed action); no real drag, which would wait for the mouse."""
    seen = []

    class Drag(QtGui.QDrag):
        def exec(self, action):
            seen.append(([Path(u.toLocalFile()).name for u in self.mimeData().urls()], action))
            return action

    monkeypatch.setattr(editor_module.QtGui, "QDrag", Drag)
    return seen


def test_a_strip_entry_is_dragged_as_a_copy_of_its_newest_version(ed, tmp_path, monkeypatch, dragged):
    older, folder, _newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    make_image(edited_path(folder / "002.png"))
    for row in (2, 1):
        ed.strip.setCurrentRow(row)
        ed.strip.startDrag(Qt.DropAction.MoveAction)
    copy = Qt.DropAction.CopyAction
    assert dragged == [([older.name], copy), (["001.png", "002_edited.png"], copy)]
    assert older.exists() and opened == []
    older.unlink()
    ed.strip.setCurrentRow(2)
    ed.strip.startDrag(copy)
    assert len(dragged) == 2 and "no longer there" in ed.statusBar().currentMessage()


def test_unsaved_redactions_are_saved_before_the_drag_or_nothing_is_dragged(ed, tmp_path, monkeypatch, dragged):
    _older, _folder, newest, _opened = strip_with_three(ed, tmp_path, monkeypatch)
    add_shape(ed, "redact", 10, 10, 60, 60)
    ed.strip.setCurrentRow(0)

    def full(*_a, **_k):
        raise OSError("disk full")
    with monkeypatch.context() as m:
        m.setattr(ed, "save", full)
        ed.strip.startDrag(Qt.DropAction.CopyAction)
    assert dragged == [] and "disk full" in ed.problems[0] and "Nothing was dragged" in ed.problems[0]
    ed.strip.startDrag(Qt.DropAction.CopyAction)
    assert dragged == [([edited_path(newest).name], Qt.DropAction.CopyAction)] and ed.stack.isClean()
    assert QtGui.QImage(str(edited_path(newest))).pixelColor(30, 30) == QtGui.QColor("black")


def test_moving_the_mouse_with_the_button_down_starts_the_drag(ed, tmp_path, monkeypatch, dragged):
    older, _folder, _newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    vp, start = ed.strip.viewport(), ed.strip.visualItemRect(ed.strip.item(2)).center()
    QtTest.QTest.mousePress(vp, Qt.MouseButton.LeftButton, pos=start)
    for dx in (10, 40):
        pos = QtCore.QPointF(start + QtCore.QPoint(dx, 0))
        QtWidgets.QApplication.sendEvent(vp, QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseMove, pos, vp.mapToGlobal(pos), Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert [names for names, _action in dragged] == [[older.name]] and opened == []
