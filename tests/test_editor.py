"""Editor on the offscreen platform (F-17, F-20 to F-28, F-32 to F-36)."""
import json
import math

import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from screenshot import editor as editor_module
from screenshot.core import PALETTE, SIZES, default_settings
from screenshot.editor import (Editor, Number, Shape, Text, edited_path, latest_captures, pixelate, source_path,
                               step_images, write_image)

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
    QtTest.QTest.keyClick(ed.strip, Qt.Key.Key_R)  # tool shortcuts still work in the strip
    assert ed.tool == "frame"


def test_arrow_keys_outside_the_strip_leave_the_mark(ed, tmp_path, monkeypatch):
    _older, _folder, newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    ed.view.setFocus()
    for key in (Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Down, Qt.Key.Key_Return):
        QtTest.QTest.keyClick(ed.view, key)
    assert ed.strip.currentRow() == 0 and ed.entry == newest and opened == []


def test_a_click_in_the_strip_opens_once(ed, tmp_path, monkeypatch):
    older, _folder, _newest, opened = strip_with_three(ed, tmp_path, monkeypatch)
    vp = ed.strip.viewport()
    QtTest.QTest.mouseClick(vp, Qt.MouseButton.LeftButton, pos=ed.strip.visualItemRect(ed.strip.item(2)).center())
    assert opened == [older] and ed.entry == older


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
    ed.open_entry(first)  # opens the edited version, flat (F-34)
    assert ed.image.pixelColor(20, 40) == QtGui.QColor(PALETTE[0]) and not annotations(ed)
    add_shape(ed, "frame", 100, 70, 150, 100, PALETTE[3])
    ed.show()
    ed.close()
    assert not ed.isVisible()
    edited = QtGui.QImage(str(edited_path(first)))
    assert edited.pixelColor(20, 40) == QtGui.QColor(PALETTE[0])  # still there
    assert edited.pixelColor(100, 85) == QtGui.QColor(PALETTE[3])  # overwritten with the new one
    assert first.read_bytes() == original and sorted(p.name for p in first.parent.iterdir()) == [
        first.name, edited_path(first).name, second.name]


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
    assert ed.image.pixelColor(20, 40) == QtGui.QColor(PALETTE[3])  # back on the edited first image
    assert sorted(p.name for p in folder.iterdir()) == ["001.png", "001_edited.png", "002.png", "003.png"]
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
