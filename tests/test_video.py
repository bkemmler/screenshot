"""Video of a region (F-88): real encoding and decoding, the screen replaced by painted images."""
import gc
import subprocess
import threading
import types

import av
import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from screenshot import app as app_module
from screenshot import editor as editor_module
from screenshot.video import VideoWriter
from test_app import FakeScreen, answer, make_app, pointer, select, tray_messages, wait_for

RED, BLUE, GREEN = "#e61e1e", "#0078d4", "#2fb344"


def read(path):
    """[(seconds, image)] of a video, and its codec."""
    with av.open(str(path)) as video:
        stream = video.streams.video[0]
        frames = []
        for f in video.decode(stream):
            rgb = f.reformat(format="bgra", src_colorspace="ITU709")
            image = QtGui.QImage(bytes(rgb.planes[0]), f.width, f.height, rgb.planes[0].line_size,
                                 QtGui.QImage.Format.Format_RGB32).copy()
            frames.append((f.time, image))
        return frames, stream.codec_context.name


def near(image, x, y, colour):
    a, b = image.pixelColor(x, y), QtGui.QColor(colour)
    return max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())) < 12


def fill(writer, colour):
    image = writer.image()
    image.fill(QtGui.QColor(colour))
    return image


@pytest.mark.parametrize("size", [(320, 200), (1366, 768), (50, 30), (6, 6)])
def test_writer_makes_h264_with_the_given_times_and_colours(qapp, tmp_path, size):
    writer = VideoWriter(tmp_path / "v.mp4", *size)
    times = [0, 33, 500, 500, 1500]  # irregular; a repeated time must not break the file
    for ms, colour in zip(times, (RED, RED, BLUE, BLUE, GREEN)):
        writer.add(fill(writer, colour), ms)
    writer.close()
    assert writer.error is None
    frames, codec = read(tmp_path / "v.mp4")
    assert codec == "h264" and [round(t * 1000) for t, _ in frames] == [0, 33, 500, 501, 1500]
    assert all(image.size().toTuple() == size for _, image in frames)
    right, bottom = size[0] - 1, size[1] - 1
    for (_, image), colour in zip(frames, (RED, RED, BLUE, BLUE, GREEN)):
        assert near(image, 0, 0, colour) and near(image, right, bottom, colour)


def test_a_crash_leaves_a_playable_file(qapp, tmp_path):
    writer = VideoWriter(tmp_path / "v.mp4", 64, 64)
    for i in range(200):  # 20 seconds
        writer.add(fill(writer, RED if i % 2 else BLUE), i * 100)
    wait_for(lambda: writer.frames == 200)
    (tmp_path / "copy.mp4").write_bytes((tmp_path / "v.mp4").read_bytes())  # what a killed program leaves
    writer.close()
    frames, _ = read(tmp_path / "copy.mp4")
    assert frames[-1][0] > 10


def test_no_garbage_collection_in_the_video_thread(qapp, tmp_path):
    """It deleted Qt windows of earlier recordings there: every second test run hung."""
    threads = []

    def seen(phase, info):
        threads.append(threading.current_thread())
    gc.callbacks.append(seen)
    try:
        writer = VideoWriter(tmp_path / "v.mp4", 64, 64)
        for i in range(100):
            writer.add(writer.image(), i * 33)
        writer.close()
    finally:
        gc.callbacks.remove(seen)
    assert threads and set(threads) == {threading.main_thread()} and gc.isenabled()


def test_writer_error_does_not_block_the_recording(qapp, tmp_path, caplog):
    writer = VideoWriter(tmp_path / "missing" / "v.mp4", 64, 64)
    for i in range(10):
        writer.add(writer.image(), i)
    writer.close()
    assert writer.error and "could not write" in caplog.text


# --- recording ------------------------------------------------------------------------------

@pytest.fixture
def desk(qapp, tmp_path, monkeypatch):
    """The app with one 800x600 screen, and the videos it played."""
    screen = FakeScreen(0, QtGui.QColor(RED))
    screen.geometry = screen.availableGeometry = lambda: QtCore.QRect(0, 0, 800, 600)
    monkeypatch.setattr(app_module.QtGui.QGuiApplication, "screens", staticmethod(lambda: [screen]))
    monkeypatch.setattr(app_module, "grab", lambda s: s.grabWindow(0, 0, 0, 800, 600))
    monkeypatch.setattr(app_module, "grab_region", lambda s, sel: s.grabWindow(0, *sel.getRect()))
    pointer(monkeypatch, 700, 500)
    opened = []
    monkeypatch.setattr(editor_module, "open_outside", opened.append)
    a = make_app(tmp_path, monkeypatch)
    messages = tray_messages(a, monkeypatch)
    yield types.SimpleNamespace(app=a, screen=screen, opened=opened, messages=messages, out=tmp_path / "out")
    if a.video:
        a.video.cancel()
    a.editor.hide()


def start(desk, x=10, y=20, w=101, h=61, begin=True):
    desk.app.hotkeys.triggered.emit("video")
    wait_for(lambda: desk.app.selector is not None)
    select(desk.app.selector, x, y, x + w, y + h)
    if begin and desk.app.video:
        desk.app.video.control.pause.click()
    return desk.app.video


def test_the_recording_waits_for_start(desk):
    a = desk.app
    video = start(desk, begin=False)
    c = video.control
    assert c.pause.text() == "Start" and video.frame.colour == app_module.PAUSED
    assert a.actions["video"].text() == "Start video\tCtrl+Alt+V"
    QtTest.QTest.qWait(400)
    assert video.writer is None and c.label.text() == "0:00"
    a.capture("region")  # already blocked
    assert a.selector is None
    desk.screen.color = QtGui.QColor(BLUE)  # what was prepared meanwhile
    a.hotkeys.triggered.emit("video")  # the shortcut starts too
    assert a.video is video and c.pause.text() == "Pause" and video.frame.colour == app_module.RED
    assert a.actions["video"].text() == "Stop video\tCtrl+Alt+V"
    wait_for(lambda: video.elapsed() > 0.3)
    a.hotkeys.triggered.emit("video")
    frames, _ = read(video.path)
    assert a.video is None and frames[0][0] == 0 and frames[-1][0] < 0.8 and near(frames[0][1], 5, 5, BLUE)


@pytest.mark.parametrize("name", ["stop", "cancel"])
def test_stop_or_cancel_before_start_leaves_nothing(desk, monkeypatch, name):
    asked = answer(monkeypatch, False)
    video = start(desk, begin=False)
    getattr(video.control, name).click()
    assert desk.app.video is None and not video.path.exists() and not asked and desk.opened == []
    assert desk.app.box is None and not video.control.isVisible() and not video.frame.isVisible()


def test_video_of_a_region(desk, monkeypatch, caplog):
    caplog.set_level("INFO", "screenshot")
    a = desk.app
    video = start(desk)
    assert video.path.parent == desk.out and video.path.name.endswith("_video.mp4")
    assert a.actions["video"].text() == "Stop video\tCtrl+Alt+V" and a.busy()
    c = video.control
    assert c.isVisible() and not c.geometry().intersects(video.frame.geometry())
    assert c.label.text() == "0:00"
    wait_for(lambda: video.writer and video.writer.frames > 5)
    a.capture("region")  # everything else is blocked
    a.capture("editor")
    assert a.selector is None and not a.editor.isVisible() and "video recording is running" in desk.messages[-1]
    wait_for(lambda: c.label.text() == "0:01")
    a.hotkeys.triggered.emit("video")
    assert a.video is None and not c.isVisible() and not video.frame.isVisible()
    assert a.actions["video"].text() == "Video\tCtrl+Alt+V"
    assert a.editor.isVisible() and a.editor.entry == video.path and desk.opened == []  # F-90
    assert video.path.name in desk.messages[-1]
    frames, codec = read(video.path)
    assert codec == "h264" and frames[0][1].size() == QtCore.QSize(100, 60)  # H.264 needs even sizes
    assert 1.0 <= frames[-1][0] < 3 and near(frames[-1][1], 99, 59, RED)
    assert "video stopped" in caplog.text and [p.name for p in desk.out.iterdir()] == [video.path.name]


def test_pauses_are_missing_in_the_video(desk):
    a = desk.app
    video = start(desk)
    wait_for(lambda: video.elapsed() > 0.4)
    video.control.pause.click()
    before, n = video.elapsed(), video.writer.frames
    assert video.control.pause.text() == "Resume" and video.frame.colour == app_module.PAUSED
    desk.screen.color = QtGui.QColor(GREEN)  # never seen
    QtTest.QTest.qWait(1000)
    assert video.elapsed() == before and video.writer.frames <= n + 3  # only what was still waiting
    desk.screen.color = QtGui.QColor(BLUE)
    video.control.pause.click()
    assert video.control.pause.text() == "Pause" and video.frame.colour == app_module.RED
    wait_for(lambda: video.elapsed() > before + 0.3)
    video.control.stop.click()
    frames, _ = read(video.path)
    assert a.video is None and before + 0.25 < frames[-1][0] < before + 0.95
    assert near(frames[0][1], 5, 5, RED) and near(frames[-1][1], 5, 5, BLUE)
    assert not any(near(image, 5, 5, GREEN) for _, image in frames)


def test_stop_while_paused(desk):
    video = start(desk)
    wait_for(lambda: video.elapsed() > 0.2)
    video.control.pause.click()
    desk.app.hotkeys.triggered.emit("video")
    assert desk.app.video is None and len(read(video.path)[0]) > 0


def test_the_pointer_is_in_the_video(desk, monkeypatch):
    desk.screen.color = QtGui.QColor("white")
    pointer(monkeypatch, 50, 50)  # 40,30 in the region
    video = start(desk)
    wait_for(lambda: video.writer and video.writer.frames > 2)
    pointer(monkeypatch, 700, 500)  # outside: gone
    n = video.writer.frames
    wait_for(lambda: video.writer.frames > n + 5)
    desk.app.capture("video")
    frames, _ = read(video.path)
    first, last = frames[0][1], frames[-1][1]
    assert first.pixelColor(43, 38).lightness() < 90 and first.pixelColor(20, 30).lightness() > 240
    assert last.pixelColor(43, 38).lightness() > 240


def test_a_slow_screen_makes_fewer_images_with_the_right_times(desk, monkeypatch):
    def slow(s, sel):
        QtCore.QThread.msleep(150)
        return s.grabWindow(0, *sel.getRect())
    monkeypatch.setattr(app_module, "grab_region", slow)
    video = start(desk)
    wait_for(lambda: video.elapsed() > 1.2)
    length = video.elapsed()
    desk.app.capture("video")
    frames, _ = read(video.path)
    assert len(frames) < 12 and abs(frames[-1][0] - length) < 0.4


def test_cancel_asks_and_deletes(desk, monkeypatch):
    a = desk.app
    a.capture("fullscreen")
    shown = a.editor.entry
    video = start(desk)
    wait_for(lambda: video.writer is not None)
    asked = answer(monkeypatch, False, during=lambda: states.append(video.paused))
    states = []
    video.control.cancel.click()
    assert len(asked) == 1 and states == [True] and a.video is video and not video.paused  # goes on
    answer(monkeypatch, True)
    video.control.cancel.click()
    assert a.video is None and not video.path.exists() and desk.opened == []
    assert a.editor.isVisible() and a.editor.entry == shown and a.actions["video"].text().startswith("Video")


def test_shortcut_stop_during_the_question_keeps_the_video(desk, monkeypatch):
    video = start(desk)
    wait_for(lambda: video.writer is not None)
    answer(monkeypatch, True, during=lambda: desk.app.hotkeys.triggered.emit("video"))
    video.control.cancel.click()
    assert desk.app.video is None and read(video.path)[0]


def test_a_lost_screen_keeps_what_was_recorded(desk, monkeypatch, caplog):
    def gone(s, sel):
        raise RuntimeError("Internal C++ object (QScreen) already deleted")
    video = start(desk)
    wait_for(lambda: video.writer and video.writer.frames > 5)
    monkeypatch.setattr(app_module, "grab_region", gone)
    wait_for(lambda: desk.app.video is None)
    assert "recording failed" in caplog.text and len(read(video.path)[0]) > 5
    assert desk.app.editor.entry == video.path


def test_a_full_disk_is_told(desk):
    video = start(desk)
    wait_for(lambda: video.writer and video.writer.frames > 5)
    video.writer.error = OSError("No space left on device")
    wait_for(lambda: desk.app.video is None)
    assert "ends early: No space left" in desk.app.box.text()


def test_a_screen_without_images_is_told_and_leaves_no_file(desk, monkeypatch):
    monkeypatch.setattr(app_module, "grab_region", lambda s, sel: QtGui.QPixmap())
    video = start(desk)
    QtTest.QTest.qWait(app_module.HIDE_DELAY_MS + 100)
    desk.app.capture("video")
    assert "No video was saved" in desk.app.box.text() and not video.path.exists() and desk.opened == []


def test_unwritable_folder_is_told(desk, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    desk.app.out = blocker / "sub"
    assert start(desk) is None and "could not start" in desk.app.box.text()


def test_no_room_for_the_window(desk):
    video = start(desk, -1, -1, 802, 602, begin=False)
    assert not video.control.isVisible() and "Start and stop the recording with Ctrl+Alt+V or" in desk.messages[0]
    desk.app.capture("video")
    assert not video.waiting and not video.control.isVisible()
    wait_for(lambda: video.writer is not None)
    desk.app.capture("video")
    assert video.path.exists() and desk.app.video is None


def test_quit_completes_the_video(desk):
    video = start(desk)
    wait_for(lambda: video.writer and video.writer.frames > 5)
    QtWidgets.QApplication.instance().aboutToQuit.emit()
    desk.app.video = None
    assert len(read(video.path)[0]) > 5


# --- in the editor (F-90) ---------------------------------------------------------------------

@pytest.fixture
def shown(desk):
    """An image, then a newer video, shown in the editor."""
    desk.app.capture("fullscreen")
    image = desk.app.editor.entry
    video = desk.out / "2099-01-01_10-00-00_video.mp4"
    writer = VideoWriter(video, 320, 200)
    for ms, colour in ((0, BLUE), (500, GREEN)):
        writer.add(fill(writer, colour), ms)
    writer.close()
    ed = desk.app.editor
    ed.refresh_strip()
    return types.SimpleNamespace(desk=desk, editor=ed, image=image, video=video)


def strip_pos(ed, path):
    ed.strip.doItemsLayout()
    return next(ed.strip.visualItemRect(i).center() for i in map(ed.strip.item, range(ed.strip.count()))
                if i.data(QtCore.Qt.ItemDataRole.UserRole) == str(path))


def double_click(widget, pos):
    """As a real one: press, release, double-click, release."""
    QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, pos=pos)
    QtTest.QTest.mouseDClick(widget, QtCore.Qt.MouseButton.LeftButton, pos=pos)


def test_a_double_click_plays_the_video(shown):
    ed, played = shown.editor, shown.desk.opened
    item = next(i for i in map(ed.strip.item, range(ed.strip.count())) if i.toolTip() == shown.video.name)
    assert item.text() == "10:00:00 video"
    thumb = item.icon().pixmap(ed.strip.iconSize()).toImage()
    assert near(thumb, 3, thumb.height() // 2, BLUE) and thumb.pixelColor(thumb.rect().center()).lightness() > 200
    QtTest.QTest.mouseClick(ed.strip.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=strip_pos(ed, shown.video))
    assert ed.entry == shown.video and played == []  # one click shows it
    assert near(ed.image, 5, 5, BLUE) and ed.image.pixelColor(160, 100).lightness() > 200  # the play sign
    double_click(ed.view.viewport(), ed.view.viewport().rect().center())
    assert played == [shown.video]
    ed.open_entry(shown.image)
    double_click(ed.strip.viewport(), strip_pos(ed, shown.image))
    double_click(ed.view.viewport(), ed.view.viewport().rect().center())
    assert played == [shown.video]
    double_click(ed.strip.viewport(), strip_pos(ed, shown.video))  # opened by the first click
    assert ed.entry == shown.video and played == [shown.video] * 2
    ed.play_action.trigger()
    assert played == [shown.video] * 3


def test_a_video_cannot_be_edited(shown, monkeypatch):
    ed = shown.editor
    ed.set_tool("arrow")
    assert not ed.play_action.isVisible()
    ed.open_entry(shown.video)
    assert ed.tool == "select" and ed.play_action.isVisible()
    assert [n for n, act in ed.tool_actions.items() if act.isEnabled()] == ["select"]
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *_: pytest.fail("Save as"))
    for action in (ed.copy, ed.save_as, ed.copy_text, ed.suggest_redactions):
        ed.statusBar().clearMessage()
        action()
        assert "This is a video" in ed.statusBar().currentMessage()
    ed.open_entry(shown.image)
    assert all(act.isEnabled() for act in ed.tool_actions.values()) and not ed.play_action.isVisible()
    assert sorted(p.name for p in shown.desk.out.iterdir()) == [shown.image.name, shown.video.name]


def test_drag_and_delete_a_video(shown, monkeypatch):
    ed, trashed = shown.editor, []
    ed.open_entry(shown.video)
    assert ed.drag_files(shown.video) == [shown.video]
    monkeypatch.setattr(editor_module, "move_to_trash", lambda p: trashed.append(p) or p.unlink())
    ed.delete_or_trash()
    assert trashed == [shown.video] and ed.entry == shown.image


def test_a_broken_video_is_told(shown):
    broken = shown.desk.out / "2099-01-02_10-00-00_video.mp4"  # what a crash right after the start leaves
    broken.write_bytes(b"")
    ed = shown.editor
    ed.refresh_strip()
    ed.open_entry(broken)
    assert ed.entry == shown.image and "Could not open" in shown.desk.app.box.text()


def test_no_program_for_videos_is_told(shown, monkeypatch):
    def missing(_):
        raise FileNotFoundError("xdg-open")
    monkeypatch.setattr(editor_module, "open_outside", missing)
    shown.editor.open_entry(shown.video)
    shown.editor.play()
    assert "xdg-open" in shown.desk.app.box.text()


def test_play_on_linux_without_our_libraries(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(editor_module.sys, "platform", "linux")
    monkeypatch.setattr(editor_module.autostart, "program", lambda: "/apps/screenshot.AppImage")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/.mount/_internal")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda args, **kw: started.append((args, kw)))
    editor_module.open_outside(tmp_path / "v.mp4")
    (args, kw), = started
    assert args == ["xdg-open", str(tmp_path / "v.mp4")] and "LD_LIBRARY_PATH" not in kw["env"]
