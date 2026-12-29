"""F-91: choice and test of the microphone in the settings, with fake devices and a fake player."""
import array
import gc
import json
import sys
import time
import types
import wave

import pytest

from screenshot import microphone as mic_module
from screenshot import sound as sound_module
from screenshot.microphone import MicrophoneChoice, verdict
from screenshot.sound import BLOCK, RATE
from test_app import settings_app, wait_for  # noqa: F401 (settings_app is a fixture)

USB = {"id": "usb-1", "name": "Headset"}


def pcm(value):
    return array.array("h", [value, -value] * BLOCK).tobytes()


class Stream:
    """A microphone much faster than a real one."""

    def __init__(self, data):
        self.data, self.stopped = data, False

    def read(self, frames, timeout_ms):
        time.sleep(0.001)
        return types.SimpleNamespace(blocks=[types.SimpleNamespace(to_bytes=lambda: self.data)] * 5, failure=None,
                                     reason=types.SimpleNamespace(name="COMPLETE"))

    def input_handles(self):
        return []

    def stop(self):
        self.stopped = True


class Player:
    def __init__(self, path):
        self.path, self.returncode, self.killed = path, None, False
        with wave.open(str(path)) as f:
            self.format, self.frames = (f.getframerate(), f.getnchannels(), f.getsampwidth()), f.getnframes()

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed, self.returncode = True, -9

    def wait(self):
        return self.returncode


@pytest.fixture
def lab(qapp, monkeypatch):
    s = types.SimpleNamespace(data=pcm(5000), streams=[], asked=[], players=[], error=None, busy=False)

    def open_stream(names, microphone=None):
        s.asked.append((names, microphone))
        if s.error:
            raise s.error
        s.streams.append(Stream(s.data))
        return s.streams[-1]

    def play(path):
        s.players.append(Player(path))
        return s.players[-1]
    monkeypatch.setattr(sound_module, "microphones", lambda: ([("pci-0", "Built-in"), ("usb-1", "Headset")], "pci-0"))
    monkeypatch.setattr(sound_module, "open_stream", open_stream)
    monkeypatch.setattr(mic_module, "play", play)
    s.make = lambda chosen=None: MicrophoneChoice(chosen, lambda: s.busy)
    yield s
    assert gc.isenabled() and all(stream.stopped for stream in s.streams)
    assert not any(p.path.exists() for p in s.players)


def names(choice):
    return [choice.box.itemText(i) for i in range(choice.box.count())]


def test_the_list(lab):
    c = lab.make()
    assert names(c) == ["System default (now Built-in)", "Built-in", "Headset"] and c.chosen() is None
    assert lab.make(USB).chosen() == USB
    c = lab.make({"id": "gone", "name": "Old one"})
    assert c.hint.text() == "Old one is not connected."
    assert c.box.currentText() == "Old one (not connected)" and c.chosen() == {"id": "gone", "name": "Old one"}


def test_without_a_sound_service_the_choice_is_kept(lab, monkeypatch):
    def fail():
        raise RuntimeError("no server")
    monkeypatch.setattr(sound_module, "microphones", fail)
    c = lab.make(USB)
    assert names(c) == ["System default", "Headset (not connected)"] and c.chosen() == USB
    assert "cannot be listed: no server" in c.hint.text()


def test_record_judge_play_delete(lab):
    c = lab.make(USB)
    c.button.click()
    assert c.button.text() == "Stop" and not c.level.isHidden() and "please speak" in c.hint.text()
    wait_for(lambda: c.level.value() > 0)
    assert c.level.value() == 44  # 5000 of 32768 is -16 dB
    wait_for(lambda: lab.players)
    assert lab.asked == [(("microphone",), "usb-1")] and lab.streams[0].stopped and gc.isenabled()
    player = lab.players[0]
    assert player.format == (RATE, 2, 2) and player.frames == 5 * RATE
    assert c.hint.text() == "The level is fine. Playing it back ..." and player.path.exists()
    player.returncode = 0
    wait_for(lambda: c.button.text() == "Test")
    assert c.hint.text() == "The level is fine." and c.level.isHidden() and not player.path.exists()


def test_a_player_that_fails_is_told(lab):
    c = lab.make()
    c.button.click()
    wait_for(lambda: lab.players)
    lab.players[0].returncode = 1
    wait_for(lambda: c.button.text() == "Test")
    assert "could not be played back" in c.hint.text()


@pytest.mark.parametrize("value, text", [(0, "Almost nothing"), (40, "Almost nothing"), (300, "fine"),
                                         (30000, "fine"), (32767, "Too loud")])
def test_verdict(value, text):
    assert text in verdict(array.array("h", [value, -value] * RATE * 2))


def test_a_loud_click_at_the_beginning_is_no_reason(lab):
    assert "fine" in verdict(array.array("h", [-32768, -32768] * RATE + [900, -900] * RATE * 4))


def test_a_missing_microphone_is_told(lab):
    lab.error = OSError("not found")
    c = lab.make(USB)
    c.button.click()
    wait_for(lambda: c.button.text() == "Test")
    assert "could not be recorded: not found" in c.hint.text() and not lab.players


def test_stop_and_another_choice_end_the_test(lab):
    c = lab.make()
    for end in (c.button.click, lambda: c.box.setCurrentIndex(2)):
        n = len(lab.streams)
        c.button.click()
        wait_for(lambda: len(lab.streams) > n)
        end()
        assert lab.streams[-1].stopped and c.button.text() == "Test" and c.hint.isHidden()
    c.button.click()
    wait_for(lambda: lab.players)
    c.button.click()
    assert lab.players[0].killed


def test_without_a_player_the_file_stays_for_the_system_until_the_end(lab, monkeypatch):
    opened = []
    monkeypatch.setattr(mic_module, "play", opened.append)  # returns None
    c = lab.make()
    c.button.click()
    wait_for(lambda: opened)
    assert c.button.text() == "Test" and "opens in your player" in c.hint.text() and opened[0].exists()
    c.stop()
    assert not opened[0].exists()


def test_play_takes_what_the_system_has(monkeypatch, tmp_path):
    started, opened = [], []
    monkeypatch.setattr(mic_module.sys, "platform", "linux")
    monkeypatch.setattr(mic_module.subprocess, "Popen", lambda command, **options: started.append(command) or "player")
    monkeypatch.setattr(mic_module, "open_outside", opened.append)
    monkeypatch.setattr(mic_module.shutil, "which", lambda name: "/bin/pw-play" if name == "pw-play" else None)
    assert mic_module.play(tmp_path / "x.wav") == "player" and started == [["/bin/pw-play", str(tmp_path / "x.wav")]]
    monkeypatch.setattr(mic_module.shutil, "which", lambda name: None)
    assert mic_module.play(tmp_path / "x.wav") is None and opened == [tmp_path / "x.wav"]


@pytest.mark.skipif(sys.platform != "win32", reason="winsound")
def test_windows_player(tmp_path):
    with wave.open(str(tmp_path / "x.wav"), "wb") as f:
        f.setparams((2, 2, RATE, 0, "NONE", ""))
        f.writeframes(pcm(0))
    try:
        player = mic_module.WindowsPlayer(tmp_path / "x.wav")
    except RuntimeError:
        pytest.skip("no sound device")
    assert player.poll() is None
    player.kill()


# --- in the settings dialog ---------------------------------------------------------------------

def test_save_and_cancel(lab, settings_app, tmp_path):  # noqa: F811
    a = settings_app
    a.open_settings()
    a.dialog.microphone.box.setCurrentIndex(2)
    a.dialog.reject()
    assert a.settings["microphone"] is None
    a.open_settings()
    a.dialog.microphone.box.setCurrentIndex(2)
    a.dialog.accept()
    assert a.settings["microphone"] == USB
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["microphone"] == USB
    a.open_settings()
    assert a.dialog.microphone.chosen() == USB
    a.dialog.microphone.box.setCurrentIndex(0)
    a.dialog.accept()
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["microphone"] is None


def test_closing_the_dialog_or_a_video_ends_the_test(lab, settings_app, monkeypatch):  # noqa: F811
    a = settings_app
    a.open_settings()
    c = a.dialog.microphone
    c.button.click()
    wait_for(lambda: lab.streams)
    a.dialog.reject()
    assert lab.streams[0].stopped and gc.isenabled()
    a.open_settings()
    c = a.dialog.microphone
    a.video = object()
    c.button.click()
    assert "Not while a video" in c.hint.text() and len(lab.streams) == 1
    a.video = None
    c.button.click()
    wait_for(lambda: len(lab.streams) == 2)

    def recorder(*args):
        assert lab.streams[1].stopped and gc.isenabled()
        raise OSError("enough")
    monkeypatch.setattr("screenshot.app.VideoRecorder", recorder)
    a.start_video(None, None)
    a.box.close()
    a.dialog.reject()
