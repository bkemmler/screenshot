"""Sound for a video recording (F-89): the only module that uses capture_system_or_process_audio."""
import sys
import threading
import time
from functools import partial

from .core import log

RATE = 48000  # samples per second, 16 bit, stereo: 4 bytes per frame
BLOCK = RATE // 50  # 20 ms
REOPEN_AFTER = 5  # seconds: a source that fails again sooner than this is given up


def microphones():
    """The microphones connected now as [(id, name)], and the id of the system's default one. Raises an
    exception if the system has no sound service."""
    import capture_system_or_process_audio as cap
    return [(d.device_id, d.name or d.device_id) for d in cap.input_devices()], cap.default_input_device_id()


def open_stream(names, microphone=None):
    """One stream with the sources `names` mixed. `microphone` is the id of the one to use (F-91), None
    follows the system's default as the system sound does. Raises an exception if one is missing or not allowed.
    macOS asks for the permission here and waits for the answer."""
    import capture_system_or_process_audio as cap  # only when it is needed
    make = {"microphone": partial(cap.input_device, microphone) if microphone else cap.microphone,
            "system": cap.default_output}
    # Not the package's PipeWire way: 1.4.2 asks PipeWire for 24 bit in 32 (0x107) where it means 16 bit (0x103),
    # which made noise of every microphone that is not 32 bit float. PipeWire answers PulseAudio clients too.
    backend = "pulseaudio" if sys.platform == "linux" else None
    return cap.capture([make[n](backend=backend) for n in names], output_converter=cap.OutputConverter(RATE, 2, "i16"),
                       silence_on_idle=True, request_permissions=True)


class Sound:
    """Reads the switched on sources in a thread of its own and hands the samples to `sink(bytes)`.
    A source that cannot be opened or is lost is switched off and told with `lost(names, exception or None)`.
    Both are called in that thread. A source is open only while it is on, so the system's
    microphone sign is honest. Python's garbage collection must be off meanwhile, see VideoWriter."""

    def __init__(self, sink, lost, microphone=None):
        self.sink, self.lost, self.microphone = sink, lost, microphone
        self.wanted = ()  # sorted names
        self.lock = threading.Lock()  # for `wanted`, changed by both threads
        self.wake = threading.Event()
        self.closing = False
        self.stream, self.active, self.reopened = None, (), -REOPEN_AFTER
        self.thread = threading.Thread(target=self._run, name="sound", daemon=True)
        self.thread.start()

    def switch(self, name, on):
        with self.lock:
            self.wanted = tuple(sorted({*self.wanted, name} if on else {*self.wanted} - {name}))
        self.wake.set()

    def close(self):
        self.closing = True
        self.wake.set()
        self.thread.join(3)
        if self.thread.is_alive():  # e.g. the permission question of macOS is still open
            log.warning("sound: still busy, left behind")

    def _run(self):
        while not self.closing:
            try:
                self._step()
            except Exception as e:
                log.exception("sound: failed")
                self._replace(None, ())
                self._give_up(self.wanted, e)
        self._replace(None, ())

    def _step(self):
        wanted = self.wanted
        if wanted != self.active:
            try:
                # opened before the old one closes: no gap, and after an error the old one goes on
                self._replace(open_stream(wanted, self.microphone) if wanted else None, wanted)
            except Exception as e:
                log.exception("sound: could not open %s", ", ".join(wanted))
                self._give_up(set(wanted) - set(self.active) or wanted, e)
            return
        if self.stream is None:
            self.wake.wait()
            self.wake.clear()
            return
        result = self.stream.read(BLOCK, 100)
        for block in result.blocks:
            self.sink(block.to_bytes())
        failed = [self.active[h.target_index] for h in self.stream.input_handles()
                  if h.participation_state.name == "FAILED"]
        if result.reason.name in ("EOF", "FAILURE"):
            failed = failed or self.active
        if failed:
            log.warning("sound: %s failed (%s %s)", ", ".join(failed), result.reason, result.failure)
            self._recover(failed)

    def _recover(self, failed):
        """Once, with the new default device if none was chosen, e.g. after a headset was unplugged; otherwise
        go on without."""
        error = None
        if time.monotonic() - self.reopened >= REOPEN_AFTER:
            self.reopened = time.monotonic()
            try:
                self._replace(open_stream(self.active, self.microphone), self.active)
                return
            except Exception as e:
                log.exception("sound: could not reopen %s", ", ".join(self.active))
                error = e
        self._give_up(failed, error)

    def _replace(self, stream, names):
        old, self.stream, self.active = self.stream, stream, names
        log.info("sound: recording %s", ", ".join(names) or "nothing")
        if old is not None:
            try:
                old.stop()
            except Exception:
                log.exception("sound: could not stop")

    def _give_up(self, names, error):
        with self.lock:
            self.wanted = tuple(n for n in self.wanted if n not in names)
        if names:
            self.lost(tuple(names), error)
