import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtGui import QFileOpenEvent
from PySide6.QtWidgets import QApplication

from lmmt.ui.opening import FileOpener, files_from_arguments


class Window:
    closing = False

    def __init__(self):
        self.imported = []

    def import_files(self, paths):
        self.imported.append(list(paths))

    def collapse_sources(self):
        self.collapsed = getattr(self, "collapsed", 0)+1

    def isMinimized(self):
        return False

    def raise_(self):
        pass

    def activateWindow(self):
        pass


class OpeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.one = Path(self.temp.name).resolve() / "one file.pdf"
        self.two = self.one.with_name("two.pdf")
        self.one.write_bytes(b"x")
        self.two.write_bytes(b"y")

    def tearDown(self):
        self.temp.cleanup()

    def test_arguments_keep_existing_files_only(self):
        argv = ["lmmt", str(self.one), "-psn_0_1", "missing.pdf", str(self.two), self.temp.name]
        self.assertEqual(files_from_arguments(argv), [str(self.one), str(self.two)])
        self.assertEqual(files_from_arguments(["lmmt", "--import-report", "r.json", str(self.one)]), [])

    def test_events_before_the_window_are_delivered_once(self):
        opener = FileOpener(self.app)
        try:
            opener.add([str(self.one)])
            for path in (self.one, self.two):
                QApplication.sendEvent(self.app, QFileOpenEvent(str(path)))
            opener.flush()  # No window yet: nothing is lost.
            window = Window()
            opener.attach(window)
            opener.flush()
            opener.flush()
            self.assertEqual(window.imported, [[str(self.one), str(self.two)]])
        finally:
            self.app.removeEventFilter(opener)
            opener.deleteLater()


if __name__ == "__main__":
    unittest.main()
