import sys

if sys.argv[1:2] == ["--ocr"]:  # F-71: the editor's text recognition runs in a second process
    from screenshot.ocr import recognise
    sys.exit(recognise(*sys.argv[2:5]))
if sys.argv[1:2] == ["--video-test"]:
    from screenshot.video import self_test
    sys.exit(self_test(sys.argv[2]))

from screenshot.app import main  # absolute: PyInstaller runs this file as a top-level script

sys.exit(main())
