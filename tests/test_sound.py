"""Sound of a video (F-89): the audio package replaced by a source of our own, real encoding and decoding."""
import array
import gc
import math
import sys
import time
import types

import av
import pytest

from screenshot import app as app_module
from screenshot import sound as sound_module
from screenshot.sound import BLOCK, RATE, Sound
from screenshot.video import VideoWriter
from test_app import wait_for
from test_video import desk, fill, read, start  # noqa: F401 (desk is a fixture)

TONE = array.array("h", [v for i in range(BLOCK) for v in [round(12000 * math.sin(2 * math.pi * 1000 * i / RATE))] * 2]).tobytes()


def loud(path):
    """The sound track of a video as [is there sound?] for each 10 ms, and its codec."""
    with av.open(str(path)) as video:
        stream = video.streams.audio[0]
        resampler, samples, begin = av.AudioResampler(format="s16", layout="mono", rate=RATE), array.array("h"), None
        for frame in video.decode(stream):
            begin = frame.time if begin is None else begin
            for f in resampler.resample(frame):
                samples.frombytes(bytes(f.planes[0])[:f.samples * 2])
        assert abs(begin) < 0.03
        step = RATE // 100
        return [max(map(abs, samples[i:i + step])) > 3000 for i in range(0, len(samples) - step, step)], stream.codec_context.name


def ranges(flags):
    """[(first, last second)] of the loud parts."""
    found, begin = [], None
    for i, on in enumerate([*flags, False]):
        if on and begin is None:
            begin = i
        elif not on and begin is not None:
            found.append((begin / 100, i / 100))
            begin = None
    return found


# --- place of the sound in the video ---------------------------------------------------------

def write(path, seconds, blocks):
    """A video of `seconds` with `blocks` [(end in seconds, samples)], each handed over with the image after it."""
    writer = VideoWriter(path, 64, 64)
    blocks = list(blocks)
    for i in range(round(seconds * 25) + 1):
        while blocks and blocks[0][0] <= i / 25:
            end, pcm = blocks.pop(0)
            writer.add_sound(pcm, end)
        writer.add(fill(writer, "red"), i * 40)
    writer.close()
    assert writer.error is None
    return loud(path)


def near(found, expected, tolerance=0.05):
    return len(found) == len(expected) and all(
        abs(a - b) <= tolerance for f, e in zip(found, expected) for a, b in zip(f, e))


def test_without_sound_there_is_a_silent_track_of_the_same_length(qapp, tmp_path):
    flags, codec = write(tmp_path / "v.mp4", 3, [])
    assert codec == "aac" and not any(flags) and 2.9 < len(flags) / 100 < 3.1
    assert [round(t, 2) for t, _ in read(tmp_path / "v.mp4")[0]][:3] == [0, 0.04, 0.08]  # the images keep their times


def test_sound_is_at_its_time(qapp, tmp_path):
    blocks = [(1 + (i + 1) / 50, TONE) for i in range(50)] + [(3 + (i + 1) / 50, TONE) for i in range(25)]
    flags, _ = write(tmp_path / "v.mp4", 5, blocks)
    assert near(ranges(flags), [(1, 2), (3, 3.5)]) and 4.9 < len(flags) / 100 < 5.1


def test_late_blocks_leave_no_holes(qapp, tmp_path):
    """The computer was busy for 200 ms: the blocks arrive together, but none is lost or moved."""
    ends = [(i + 1) / 50 for i in range(200)]
    ends[60:70] = [ends[69]] * 10
    flags, _ = write(tmp_path / "v.mp4", 4, [(e, TONE) for e in ends])
    assert near(ranges(flags), [(0, 4)])


@pytest.mark.parametrize("speed", [1.03, 0.97])
def test_a_wrong_clock_is_corrected(qapp, tmp_path, speed):
    """3 % is far more than any device has: without the correction the sound would be 0.3 s off at the end."""
    n = round(500 * speed)
    blocks = [((i + 1) / 50 / speed, TONE) for i in range(n)] + [(11 + (i + 1) / 50 / speed, TONE) for i in range(10)]
    flags, _ = write(tmp_path / "v.mp4", 12, blocks)
    found = ranges(flags)
    assert abs(max(b for _, b in found if b < 10.8) - 10) < 0.12 and abs(len(flags) / 100 - 12) < 0.1


# --- the thread that reads the devices -------------------------------------------------------

class Stream:
    """What sound.py uses of the package's ManagedStream."""

    def __init__(self, names):
        self.names, self.stopped, self.broken = names, False, ()
        self.due = time.monotonic()

    def read(self, frames, timeout_ms):
        self.due += frames / RATE  # as a device: what a busy computer did not fetch in time comes at once
        time.sleep(max(0, self.due - time.monotonic()))
        block = types.SimpleNamespace(to_bytes=lambda: TONE)
        reason = "FAILURE" if set(self.broken) == set(self.names) else "COMPLETE"
        return types.SimpleNamespace(blocks=[block] if reason == "COMPLETE" else [], failure=None,
                                     reason=types.SimpleNamespace(name=reason))

    def input_handles(self):
        return [types.SimpleNamespace(target_index=i, participation_state=types.SimpleNamespace(
            name="FAILED" if n in self.broken else "ACTIVE")) for i, n in enumerate(self.names)]

    def stop(self):
        self.stopped = True


@pytest.fixture
def devices(monkeypatch):
    """The streams opened, and the sources that cannot be opened."""
    d = types.SimpleNamespace(streams=[], missing=set(), microphones=[])

    def open_stream(names, microphone=None):
        d.microphones.append(microphone)
        if d.missing & set(names):
            raise PermissionError("access denied")
        d.streams.append(Stream(names))
        return d.streams[-1]
    monkeypatch.setattr(sound_module, "open_stream", open_stream)
    return d


@pytest.fixture
def sound(devices):
    got, lost = [], []
    s = Sound(got.append, lambda names, error: lost.append((names, error)))
    s.got, s.told = got, lost
    yield s
    s.close()
    assert not s.thread.is_alive() and all(stream.stopped for stream in devices.streams)


def test_a_source_is_open_only_while_it_is_on(sound, devices):
    time.sleep(0.1)
    assert devices.streams == []
    sound.switch("system", True)
    wait_for(lambda: len(sound.got) > 3)
    sound.switch("microphone", True)
    wait_for(lambda: len(devices.streams) == 2 and devices.streams[0].stopped)
    assert [s.names for s in devices.streams] == [("system",), ("microphone", "system")]
    sound.switch("system", False)
    sound.switch("microphone", False)
    wait_for(lambda: all(s.stopped for s in devices.streams) and sound.stream is None)
    n = len(sound.got)
    time.sleep(0.1)
    assert len(sound.got) == n and sound.told == []


def test_a_source_that_does_not_open_leaves_the_other_one_alone(sound, devices):
    devices.missing = {"microphone"}
    sound.switch("system", True)
    wait_for(lambda: sound.got)
    sound.switch("microphone", True)
    wait_for(lambda: sound.told)
    assert sound.told[0][0] == ("microphone",) and "denied" in str(sound.told[0][1])
    n = len(sound.got)
    wait_for(lambda: len(sound.got) > n + 3)
    assert len(devices.streams) == 1 and not devices.streams[0].stopped and sound.wanted == ("system",)


@pytest.mark.parametrize("names", [("microphone",), ("microphone", "system")])
def test_an_unplugged_device_is_opened_again_once(sound, devices, names):
    for n in names:
        sound.switch(n, True)
    wait_for(lambda: devices.streams and devices.streams[-1].names == names and sound.got)
    n = len(devices.streams)
    devices.streams[-1].broken = ("microphone",)
    wait_for(lambda: len(devices.streams) == n + 1)  # the new default device
    assert sound.told == [] and devices.streams[-1].names == names
    devices.streams[-1].broken = ("microphone",)
    wait_for(lambda: sound.told)
    assert sound.told == [(("microphone",), None)] and sound.wanted == names[1:]
    if len(names) == 2:
        wait_for(lambda: devices.streams[-1].names == ("system",))
        n = len(sound.got)
        wait_for(lambda: len(sound.got) > n + 3)


# --- the switches in the control window -------------------------------------------------------

def test_the_switches(desk, devices):  # noqa: F811
    video = start(desk, begin=False)
    marks = video.control.marks
    assert list(marks) == ["microphone", "system"] and not any(b.isChecked() for b in marks.values())
    assert [b.toolTip() for b in marks.values()] == ["Microphone: off", "System sound: off"]
    assert all(not b.icon().isNull() for b in marks.values())
    video.control.pause.click()
    wait_for(lambda: video.elapsed() > 0.6)
    marks["system"].click()
    assert marks["system"].isChecked() and marks["system"].toolTip() == "System sound: on"
    begin = video.elapsed()
    wait_for(lambda: video.elapsed() > begin + 0.8)
    marks["system"].click()
    end = video.elapsed()
    wait_for(lambda: video.elapsed() > end + 0.8)
    video.control.stop.click()
    (first, last), = ranges(loud(video.path)[0])
    assert abs(first - begin) < 0.25 and abs(last - end) < 0.25
    assert gc.isenabled() and all(s.stopped for s in devices.streams)


def test_sound_switched_on_before_start_and_paused(desk, devices):  # noqa: F811
    video = start(desk, begin=False)
    video.control.marks["microphone"].click()
    wait_for(lambda: devices.streams)
    time.sleep(0.3)  # not in the video
    video.control.pause.click()
    wait_for(lambda: video.elapsed() > 0.5)
    video.control.pause.click()
    time.sleep(0.6)  # neither is this
    video.control.pause.click()
    wait_for(lambda: video.elapsed() > 1.0)
    length = video.elapsed()
    video.control.stop.click()
    flags, _ = loud(video.path)
    assert abs(len(flags) / 100 - length) < 0.3 and sum(flags) / 100 > length - 0.35


def test_a_refused_microphone_is_told_and_the_video_goes_on(desk, devices, monkeypatch):  # noqa: F811
    devices.missing = {"microphone"}
    video = start(desk)
    video.control.marks["microphone"].click()
    wait_for(lambda: any("Microphone could not be recorded: access denied" in m for m in desk.messages))
    assert not video.control.marks["microphone"].isChecked() and desk.app.video is video
    monkeypatch.setattr(app_module.sys, "platform", "darwin")
    video.on_sound_lost(("system",), None)
    assert "Screen & System Audio Recording" in desk.messages[-1]
    monkeypatch.undo()
    wait_for(lambda: video.writer and video.writer.frames > 5)
    video.control.stop.click()
    assert len(read(video.path)[0]) > 5


def test_the_chosen_microphone_is_used_and_named(desk, devices):  # noqa: F811
    desk.app.settings["microphone"] = {"id": "usb-1", "name": "Headset"}  # F-91
    video = start(desk, begin=False)
    video.control.marks["microphone"].click()
    wait_for(lambda: devices.streams)
    devices.missing = {"microphone"}  # unplugged: no other one instead of the chosen one
    devices.streams[0].broken = ("microphone",)
    wait_for(lambda: any("Microphone (Headset) could not be recorded: access denied" in m for m in desk.messages))
    assert devices.microphones == ["usb-1", "usb-1"] and not video.control.marks["microphone"].isChecked()
    video.control.cancel.click()


def test_cancel_before_start_closes_the_microphone(desk, devices):  # noqa: F811
    video = start(desk, begin=False)
    video.control.marks["microphone"].click()
    wait_for(lambda: devices.streams)
    assert not gc.isenabled()
    video.control.cancel.click()
    assert devices.streams[0].stopped and gc.isenabled() and not video.path.exists()


@pytest.mark.parametrize("platform, backend", [("linux", "PULSEAUDIO"), ("darwin", None), ("win32", None)])
def test_linux_does_not_use_the_pipewire_way(monkeypatch, platform, backend):
    """That one made noise of a 16 bit microphone, see open_stream()."""
    import capture_system_or_process_audio as cap
    asked = []
    monkeypatch.setattr(sound_module.sys, "platform", platform)
    monkeypatch.setattr(cap, "capture", lambda targets, **options: asked.extend(targets))
    sound_module.open_stream(("microphone", "system"))
    assert [t.backend and t.backend.name for t in asked] == [backend, backend]
    asked.clear()
    sound_module.open_stream(("microphone",), "usb-1")  # F-91
    assert [(t.device_id, t.backend and t.backend.name) for t in asked] == [("usb-1", backend)]


def test_the_package_has_what_open_stream_uses():
    """Without a sound server the capture itself fails, but every name and argument must be right."""
    import capture_system_or_process_audio as cap
    assert cap.__version__ == "1.4.2"  # the examined one, see REQUIREMENTS.md F-89
    if sys.platform != "linux":
        pytest.skip("would open real devices or ask for a permission")
    try:
        stream = sound_module.open_stream(("microphone", "system"))
    except (OSError, RuntimeError):  # no sound server, or no libpulse as on GitHub's runners
        return
    result = stream.read(BLOCK, 100)
    assert result.reason.name and [h.target_index for h in stream.input_handles()] == [0, 1]
    stream.stop()
