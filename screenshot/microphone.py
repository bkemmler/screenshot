"""Choice and test of the microphone in the settings dialog (F-91)."""
import array
import gc
import math
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from . import sound
from .core import log
from .editor import open_outside, outside_env

SECONDS = 5
BYTES = sound.RATE * 4  # per second
LIMIT, QUIET = 32760, 100  # of 32767: overdriven from here on; nothing but hiss below (-50 dB)


class WindowsPlayer:
    """What this module uses of a Popen."""
    returncode = 0

    def __init__(self, path):
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
        self.end = time.monotonic() + SECONDS + 0.5

    def poll(self):
        return None if time.monotonic() < self.end else 0

    def kill(self):
        import winsound
        winsound.PlaySound(None, 0)

    def wait(self):
        pass


def play(path):
    """Play a WAV file in the background with what the system brings. Returns a Popen or the like, or None
    if the system's player program was opened instead."""
    if sys.platform == "win32":
        return WindowsPlayer(path)
    for name in ("afplay",) if sys.platform == "darwin" else ("paplay", "pw-play", "aplay"):
        if program := shutil.which(name):
            return subprocess.Popen([program, str(path)], env=outside_env(), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    open_outside(path)
    return None


def peak(samples):
    return max(max(samples), -min(samples)) if samples else 0


def verdict(samples):
    """What the user should know about the level of a test recording."""
    samples = samples[sound.RATE * 2:]  # without the first second: many microphones begin with a loud click
    if peak(samples) < QUIET:
        return ("Almost nothing arrived. Is the microphone muted, turned down in the sound settings of your system,"
                " or not allowed for screenshot?")
    if sum(abs(v) >= LIMIT for v in samples) > len(samples) / 1000:
        return "Too loud, the sound is distorted. Turn the microphone down in the sound settings of your system."
    return "The level is fine."


class MicrophoneChoice(QtWidgets.QWidget):
    """List of the microphones with a test: it records some seconds, says whether the level is right and
    plays the recording, which is deleted afterwards. `chosen` is settings["microphone"]; `busy()` tells
    whether a video is being recorded."""
    lost = QtCore.Signal(tuple, object)  # from the sound thread, so queued to this one

    def __init__(self, chosen, busy):
        super().__init__()
        self.busy = busy
        self.sound = self.player = self.folder = None
        self.box = QtWidgets.QComboBox()
        self.box.setAccessibleName("Microphone")
        self.box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.button = QtWidgets.QPushButton("Test")
        self.button.setAutoDefault(False)  # Enter saves the dialog
        self.button.setToolTip(f"Record {SECONDS} seconds and play them back")
        self.level = QtWidgets.QProgressBar(maximum=60, textVisible=False)
        self.level.setFixedHeight(8)
        self.level.setAccessibleName("Level of the microphone")
        self.level.hide()
        self.hint = QtWidgets.QLabel()
        self.hint.setWordWrap(True)
        self.hint.hide()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(self.box, 0, 0)
        grid.addWidget(self.button, 0, 1)
        grid.addWidget(self.level, 1, 0, 1, 2)
        grid.addWidget(self.hint, 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        self.fill(chosen)
        self.timer = QtCore.QTimer(self, interval=50)
        self.timer.timeout.connect(self.tick)
        self.button.clicked.connect(self.toggle)
        self.box.currentIndexChanged.connect(lambda: (self.stop(), self.say("")))  # the hint was for the other one
        self.lost.connect(self.on_lost)

    def fill(self, chosen):
        try:
            found, default = sound.microphones()
        except Exception as e:
            log.exception("could not list the microphones")
            found, default = [], None
            self.say(f"The microphones cannot be listed: {e}")
        now = dict(found).get(default)
        self.box.addItem("System default" + (f" (now {now})" if now else ""), None)
        for device_id, name in found:
            self.box.addItem(name, {"id": device_id, "name": name})
        if chosen:
            at = next((i for i, (device_id, _) in enumerate(found, 1) if device_id == chosen["id"]), None)
            if at is None:
                self.box.addItem(f"{chosen['name']} (not connected)", chosen)
                at = self.box.count() - 1
                if found:  # else the list says why
                    self.say(f"{chosen['name']} is not connected.")  # the list cuts long names off
            self.box.setCurrentIndex(at)

    def chosen(self):
        """For settings["microphone"]."""
        return self.box.currentData()

    def say(self, text):
        self.hint.setText(text)
        self.hint.setVisible(bool(text))

    def toggle(self):
        if self.timer.isActive():
            self.stop()
            self.say("")
        elif self.busy():
            self.say("Not while a video is being recorded.")
        else:
            self.start()

    def start(self):
        self.stop()  # also deletes a recording that the system's player program had
        self.data, self.seen = bytearray(), 0
        gc.disable()  # until close_sound(): not in the sound thread, see VideoWriter
        chosen = self.chosen()
        self.sound = sound.Sound(self.data.extend, self.lost.emit, chosen and chosen["id"])
        self.sound.switch("microphone", True)
        log.info("microphone test: %s", chosen["name"] if chosen else "system default")
        self.button.setText("Stop")
        self.level.setValue(0)
        self.level.show()
        self.say(f"Recording {SECONDS} seconds, please speak ...")
        self.timer.start()

    def tick(self):
        if self.sound is not None:
            new = array.array("h", bytes(self.data[self.seen:]))
            self.seen += len(new) * 2
            if new:
                self.level.setValue(max(0, round(60 + 20 * math.log10(max(1, peak(new)) / 32768))))  # -60 to 0 dB
            if self.seen >= SECONDS * BYTES:
                self.play_back()
        elif self.player.poll() is not None:
            failed = self.player.returncode
            text = self.result
            self.stop()
            if failed:
                log.error("microphone test: the player ended with %s", failed)
                text += " It could not be played back, details in the log."
            self.say(text)

    def play_back(self):
        self.close_sound()
        self.level.hide()
        samples = array.array("h", bytes(self.data[:SECONDS * BYTES]))
        self.result = verdict(samples)
        log.info("microphone test: peak %d of 32767. %s", peak(samples), self.result)
        self.say(f"{self.result} Playing it back ...")
        try:
            self.folder = tempfile.TemporaryDirectory(prefix="screenshot-", ignore_cleanup_errors=True)
            path = Path(self.folder.name) / "microphone.wav"
            with wave.open(str(path), "wb") as f:
                f.setnchannels(2)
                f.setsampwidth(2)
                f.setframerate(sound.RATE)
                f.writeframes(samples.tobytes())
            self.player = play(path)
        except Exception as e:
            log.exception("microphone test: could not play it back")
            self.stop()
            self.say(f"{self.result} It could not be played back: {e}")
            return
        if self.player is None:  # the file stays for the other program until stop()
            self.timer.stop()
            self.button.setText("Test")
            self.say(f"{self.result} The recording opens in your player.")

    def on_lost(self, names, error):
        if self.sound is None:  # stopped meanwhile
            return
        self.stop()
        self.say("This microphone could not be recorded" + (f": {error}." if error else ".")
                 + (" Allow screenshot in System Settings > Privacy & Security > Microphone."
                    if sys.platform == "darwin" else ""))

    def close_sound(self):
        if self.sound is not None:
            self.sound.close()
            self.sound = None
            gc.enable()

    def stop(self):
        """End a running test and delete its recording. Also when the dialog closes or a video starts."""
        self.timer.stop()
        self.close_sound()
        if self.player is not None:
            if self.player.poll() is None:
                self.player.kill()
            self.player.wait()
            self.player = None
        if self.folder is not None:
            self.folder.cleanup()
            self.folder = None
        self.level.hide()
        self.button.setText("Test")
