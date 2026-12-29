"""Video file of a recording (F-88) with sound (F-89): H.264 and AAC in MP4, encoded in a thread of its
own, because the screen can only be grabbed in the GUI thread."""
import collections
import gc
import queue
import threading
from fractions import Fraction

import av
from PySide6 import QtGui

from .core import log
from .sound import RATE

MS = Fraction(1, 1000)
FAST_ABOVE = 2560 * 1440  # pixels: larger images need the fastest encoder setting to keep 30 per second
SOUND_WAIT = RATE // 2  # samples: how late sound may arrive before silence takes its place
SOUND_DRIFT = RATE // 20  # samples: how far it may be off its time


def first_image(path):
    """The first image of the video `path` as QImage, a null image if there is none."""
    try:
        with av.open(str(path)) as video:
            frame = next(video.decode(video=0)).reformat(format="bgra", src_colorspace="ITU709")
            plane = frame.planes[0]
            return QtGui.QImage(bytes(plane), frame.width, frame.height, plane.line_size,
                                QtGui.QImage.Format.Format_RGB32).copy()
    except (av.FFmpegError, OSError, StopIteration, IndexError) as e:  # empty after a crash, or no video at all
        log.warning("video: no image in %s: %r", path, e)
        return QtGui.QImage()


def self_test(path):
    """`screenshot --video-test <file>`: does the package contain working encoders and the library for
    the sound devices? (tests/frozen_check.py)"""
    import capture_system_or_process_audio  # noqa: F401 (fails if its library is missing)
    writer = VideoWriter(path, 320, 200)
    for i in range(30):
        writer.add_sound(bytes(RATE // 30 * 4), (i + 1) / 30)
        writer.add(writer.image(), i * 33)
    writer.close()
    return 1 if writer.error else 0


class VideoWriter:
    """Writes images of `width` x `height` pixels (both even) to `path`. After an error `error` is
    set, further images are dropped, and what was written so far stays playable."""

    def __init__(self, path, width, height):
        self.path, self.width, self.height = path, width, height
        self.line = av.VideoFrame(width, height, "bgra").planes[0].line_size // 4  # FFmpeg pads its lines
        self.frames, self.error = 0, None
        self.queue = queue.Queue(maxsize=3)  # small: an image of a 4K screen has 33 MB
        self.sound = collections.deque()  # (samples, seconds), from the sound thread
        # length of the sound track so far; AAC puts 1024 silent samples in front, so the first 21 ms are left
        # out: otherwise the file begins with them and every image is shown 21 ms late
        self.samples = 1024
        self.offsets, self.placed = [], False  # see _add_sound
        # Python's garbage collection runs in whatever thread allocates; in the video thread it would delete
        # old Qt windows there, which hangs the program. So until close() only add() collects, in the GUI thread.
        gc.disable()
        self.thread = threading.Thread(target=self._run, name="video", daemon=True)
        self.thread.start()

    def image(self):
        """An empty image to paint the next frame on; pixels right of `width` are not in the video."""
        image = QtGui.QImage(self.line, self.height, QtGui.QImage.Format.Format_RGB32)
        image.fill(0)
        return image

    def full(self):
        return self.queue.full()

    def add(self, image, ms):
        """`image` from image(), shown from `ms` after the start of the video on."""
        self.queue.put((image, ms))
        gc.collect(0)  # only what is new: far below a millisecond

    def add_sound(self, pcm, seconds):
        """Samples (see sound.RATE) that ended `seconds` after the start of the video; from any thread."""
        if self.error is None:
            self.sound.append((pcm, seconds))

    def close(self):
        """Write everything still waiting and finish the file."""
        self.queue.put(None)
        self.thread.join()
        gc.enable()

    def _run(self):
        item = True
        try:
            # fragments every 2 seconds: after a crash the file is still playable; close() makes it a normal MP4
            with av.open(str(self.path), "w", format="mp4", options={
                    "movflags": "+hybrid_fragmented", "frag_duration": "2000000", "flush_packets": "1"}) as out:
                preset = "ultrafast" if self.width * self.height > FAST_ABOVE else "veryfast"
                # no B-frames: they would delay the start of the video by up to the longest gap between two images
                stream = out.add_stream("libx264", rate=30, options={"preset": preset, "crf": "23", "bf": "0"})
                codec = stream.codec_context
                codec.width, codec.height, codec.pix_fmt, codec.time_base = self.width, self.height, "yuv420p", MS
                codec.colorspace = codec.color_primaries = codec.color_trc = 1  # BT.709, what players assume for HD
                codec.color_range = 1  # limited
                # always there, silent at first: a track cannot be added once the file has begun
                self.out, self.track = out, out.add_stream("aac", rate=RATE, layout="stereo")
                last = -1
                while (item := self.queue.get()) is not None:
                    image, ms = item
                    frame = av.VideoFrame(self.width, self.height, "bgra")
                    frame.planes[0].update(image.constBits())
                    frame = frame.reformat(format="yuv420p", dst_colorspace="ITU709", dst_color_range="MPEG")
                    last = max(ms, last + 1)  # times must rise
                    frame.pts, frame.time_base = last, MS
                    out.mux(stream.encode(frame))
                    self.frames += 1
                    self._write_sound(last * RATE // 1000 - SOUND_WAIT)
                self._write_sound(last * RATE // 1000)
                out.mux(stream.encode())
                out.mux(self.track.encode())
        except Exception as e:
            log.exception("video: could not write %s after %d images", self.path, self.frames)
            self.error = e
            self.sound.clear()
            while item is not None:  # nobody may wait for a place in the queue
                item = self.queue.get()

    def _write_sound(self, until):
        """What has arrived; then silence, if the track is not `until` samples long."""
        while self.sound:
            self._add_sound(*self.sound.popleft())
        if self.samples < until:
            self._silence(until - self.samples)
            self.placed = False

    def _add_sound(self, pcm, seconds):
        """Keeps the sound at its time. Blocks arrive late when the computer is busy, but never early, so
        only the smallest offset within a second counts, not that of each block."""
        offset = round(seconds * RATE) - len(pcm) // 4 - self.samples
        if self.placed:
            self.offsets.append(offset)
            if len(self.offsets) * len(pcm) // 4 < RATE:
                offset = 0
            else:
                # shortcut: a jump of 50 ms, about every 15 minutes with usual clocks; resample if users hear it
                offset = min(self.offsets)
                self.offsets.clear()
                if abs(offset) < SOUND_DRIFT:
                    offset = 0
        else:
            self.offsets.clear()
        if offset > 0:
            self._silence(offset)
        elif offset < 0:
            pcm = pcm[-offset * 4:]
        self.placed = bool(pcm)  # nothing left: the next block still has to find its place
        self._encode(pcm)

    def _silence(self, samples):
        while samples > 0:
            n = min(samples, RATE)
            self._encode(bytes(n * 4))
            samples -= n

    def _encode(self, pcm):
        if not pcm:
            return
        frame = av.AudioFrame(format="s16", layout="stereo", samples=len(pcm) // 4)
        frame.planes[0].update(pcm)
        frame.sample_rate, frame.pts, frame.time_base = RATE, self.samples, Fraction(1, RATE)
        self.out.mux(self.track.encode(frame))
        self.samples += len(pcm) // 4
