import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from lmmt.conversion import converter_setup, legacy


class ConverterSetupTests(unittest.TestCase):
    def test_newest_version_and_download_address(self):
        page = b'<a href="25.8.7/">x</a><a href="26.10.1/">x</a><a href="26.8.3/">x</a>'
        with patch.object(converter_setup, "_read", return_value=page):
            self.assertEqual(converter_setup.latest_version(), "26.10.1")
        self.assertTrue(converter_setup.download_url("26.8.3", "arm64").endswith(
            "26.8.3/mac/aarch64/LibreOffice_26.8.3_MacOS_aarch64.dmg"))
        self.assertTrue(converter_setup.download_url("26.8.3", "x86_64").endswith(
            "26.8.3/mac/x86_64/LibreOffice_26.8.3_MacOS_x86-64.dmg"))

    def test_a_damaged_download_is_never_installed(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, {"LMPT_DATA_DIR": folder}), \
                patch.object(converter_setup, "latest_version", return_value="1.0"), \
                patch.object(converter_setup, "_read", return_value=b"0"*64 + b"  x.dmg"), \
                patch.object(converter_setup, "_download", return_value="f"*64), \
                patch.object(converter_setup.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "damaged"):
                converter_setup.install()
            run.assert_not_called()
            self.assertFalse(converter_setup.install_path().exists())

    @unittest.skipUnless(sys.platform == "darwin", "Mac only")
    def test_cancel_stops_the_download(self):
        import subprocess
        real = subprocess.Popen
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(converter_setup, "_size", return_value=10), \
                patch.object(converter_setup.subprocess, "Popen",
                             side_effect=lambda *a, **k: real(["/bin/sleep", "5"])):
            started = time.monotonic()
            with self.assertRaises(converter_setup.Cancelled):
                converter_setup._download("https://example.invalid/x", Path(folder)/"x",
                                          lambda d, t: None, lambda: True)
            self.assertLess(time.monotonic()-started, 3)

    @unittest.skipUnless(sys.platform == "darwin", "Mac only")
    def test_the_downloaded_copy_is_found(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, {"LMPT_DATA_DIR": folder}), \
                patch.object(legacy.shutil, "which", return_value=None), \
                patch.object(legacy.macoffice, "APPLICATIONS", ()):
            self.assertIsNone(legacy.find_libreoffice())
            soffice = converter_setup.install_path() / "Contents" / "MacOS" / "soffice"
            soffice.parent.mkdir(parents=True)
            soffice.write_text("")
            self.assertEqual(legacy.find_libreoffice(), str(soffice))


@unittest.skipUnless(sys.platform == "darwin", "The converter download is offered on Mac only")
class OfferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_failed_office_files_offer_the_download_once(self):
        from PySide6.QtWidgets import QMessageBox
        from lmmt.ui.window import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            doc = Path(folder) / "letter.doc"
            doc.write_bytes(b"not really a doc")
            with patch.object(sys, "platform", "darwin"), \
                    patch.object(legacy, "find_libreoffice", return_value=None), \
                    patch.object(legacy.os, "name", "posix"):
                w = MainWindow()
                w.show()
                with patch.object(MainWindow, "_can_ask_user", return_value=True), \
                        patch.object(QMessageBox, "question",
                                     return_value=QMessageBox.StandardButton.No) as asked:
                    w.import_files([str(doc)])
                    deadline = time.monotonic()+10
                    while not w.converter_offered and time.monotonic() < deadline:
                        self.app.processEvents()
                        time.sleep(.01)
                    self.assertEqual(asked.call_count, 1)
                    self.assertEqual([p for p, _ in w.converter_needed], [str(doc)])
                    w.offer_converter()
                    self.assertEqual(asked.call_count, 1)
                w.close()
                deadline = time.monotonic()+10
                while not w.cleaned and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(.01)


if __name__ == "__main__":
    unittest.main()
