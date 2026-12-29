"""Video file of a recording (F-88): H.264 in MP4, encoded in a thread of its own, because the
screen can only be grabbed in the GUI thread."""
import gc
import queue
import threading
from fractions import Fraction

import av
from PySide6 import QtGui

from .core import log

MS = Fraction(1, 1000)
FAST_ABOVE = 2560 * 1440  # pixels: larger images need the fastest encoder setting to keep 30 per second


def self_test(path):
    """`screenshot --video-test <file>`: does the package contain a working encoder? (tests/frozen_check.py)"""
    writer = VideoWriter(path, 320, 200)
    for i in range(30):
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
                out.mux(stream.encode())
        except Exception as e:
            log.exception("video: could not write %s after %d images", self.path, self.frames)
            self.error = e
            while item is not None:  # nobody may wait for a place in the queue
                item = self.queue.get()
