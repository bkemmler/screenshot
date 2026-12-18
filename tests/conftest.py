import os

import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # tests run without a display

from PySide6 import QtWidgets  # noqa: E402 - after the platform is chosen


@pytest.fixture(scope="session")
def qapp():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
