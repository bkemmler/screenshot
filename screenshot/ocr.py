"""Text recognition with the bundled Tesseract (F-70, F-71): the package tesserocr brings
Tesseract and its libraries, screenshot/tessdata the German and English language data.

The editor runs `recognise` in a second process of screenshot itself (`--ocr IMAGE RESULT [words]`,
see __main__.py): the library cannot be stopped inside a thread, a process can be killed after
OCR_TIMEOUT and on Quit. That process imports neither the app nor its logging; it hands the
text, or on failure the error, to the editor in the file RESULT.
"""
import sys
import traceback
from pathlib import Path

TESSDATA = Path(__file__).resolve().parent / "tessdata"  # frozen: bundled by screenshot.spec
LANGS = "deu+eng"  # F-70: always both, no setting


def version():
    """Tesseract's version, e.g. '5.5.4'. Raises if tesserocr cannot be loaded or a language
    file is missing; the editor then disables Copy text."""
    import tesserocr
    langs = tesserocr.get_languages(str(TESSDATA))[1]
    missing = [lang for lang in LANGS.split("+") if lang not in langs]
    if missing:
        raise FileNotFoundError(f"{', '.join(missing)}.traineddata missing in {TESSDATA}")
    return tesserocr.tesseract_version().split()[1]  # "tesseract 5.5.4\n leptonica-…"


def recognise(image, result, words=None):
    """Write the text of the PNG `image` to `result` (UTF-8); exit code 1 with the error there.
    With `words` (any value) Tesseract's table of words and their positions instead (F-83).
    Qt reads the image: Leptonica's own reader cannot open non-ASCII paths on Windows
    (a user folder like C:\\Users\\Jürgen)."""
    try:
        from PySide6 import QtGui
        from tesserocr import PyTessBaseAPI
        img = QtGui.QImage(image)
        if img.isNull():
            raise OSError(f"cannot read {image}")
        img = img.convertToFormat(QtGui.QImage.Format.Format_RGB888)
        with PyTessBaseAPI(path=str(TESSDATA), lang=LANGS) as api:
            api.SetImageBytes(bytes(img.constBits()), img.width(), img.height(), 3, img.bytesPerLine())
            api.SetSourceResolution(round(img.dotsPerMeterX() * 0.0254))  # as the Tesseract program reads the PNG
            text, code = api.GetTSVText(0) if words else api.GetUTF8Text(), 0
    except Exception:
        text, code = traceback.format_exc(), 1
    Path(result).write_text(text, encoding="utf-8")
    return code


def command(image, result):
    """Program and arguments that run `recognise` in a second process of screenshot."""
    args = ["--ocr", str(image), str(result)]
    if getattr(sys, "frozen", False):
        return sys.executable, args
    return sys.executable, ["-m", "screenshot", *args]
