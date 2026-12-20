import os

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # tests run without a display
if os.name == "nt":  # offscreen looks for fonts in Qt's own folder, which PySide6 lacks: text came out as boxes
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"))

from PySide6 import QtWidgets  # noqa: E402 - after the platform is chosen


@pytest.fixture(scope="session")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture(autouse=True)
def close_message_boxes():
    """A warning box left open by one test is modal and would block the shortcuts of the next."""
    yield
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox):
            w.close()
