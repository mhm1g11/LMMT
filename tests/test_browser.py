import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pypdf import PdfWriter
from PySide6.QtWidgets import QApplication
from lmmt.conversion.workspace import Workspace
from lmmt.rendering.pdfium import render_page, render_zoom
from lmmt.ui.window import MainWindow


def make_pdf(path, count=2):
    writer = PdfWriter()
    for _ in range(count):
        writer.add_blank_page(width=200, height=300)
    with path.open("wb") as stream:
        writer.write(stream)
    writer.close()


class ImportRenderTests(unittest.TestCase):
    def test_import_copy_image_failure_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdf = root / "input.pdf"
            make_pdf(pdf)
            before = pdf.read_bytes()
            image = root / "image.png"
            Image.new("RGBA", (30, 40), (255, 0, 0, 128)).save(image)
            workspace = Workspace()
            try:
                source, count = workspace.import_file(pdf)
                self.assertEqual(count, 2)
                self.assertNotEqual(source.pdf_path, pdf)
                self.assertEqual(pdf.read_bytes(), before)
                self.assertEqual(workspace.import_file(image)[1], 1)
                broken = root / "bad.pdf"
                broken.write_bytes(b"not a pdf")
                files = set(workspace.path.iterdir())
                with self.assertRaises(Exception):
                    workspace.import_file(broken)
                self.assertEqual(set(workspace.path.iterdir()), files)
                with patch("lmmt.conversion.workspace.convert_to_pdf") as convert:
                    def office(source, target):
                        make_pdf(target, 1)
                    convert.side_effect = office
                    office_path = root / "sample.docx"
                    office_path.write_bytes(b"unchanged")
                    self.assertEqual(workspace.import_file(office_path)[1], 1)
                    self.assertEqual(office_path.read_bytes(), b"unchanged")
            finally:
                workspace.close()
            self.assertFalse(workspace.path.exists())

    def test_renderer_dimensions_rotation_and_release(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "page.pdf"
            make_pdf(path, 1)
            for rotation, expected in ((0, (80, 120)), (90, (120, 80))):
                image = render_page(path, 0, 120, 120, rotation)
                self.assertEqual(image.size, expected)
                image.close()
            image = render_zoom(path, 0, 2)
            self.assertEqual(image.size, (400, 600))
            image.close()
            path.unlink()  # No PDFium handles remain open on Windows.


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_for(self, condition, timeout=15):
        deadline = time.monotonic() + timeout
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Timed out waiting for background work")
            time.sleep(.01)
        self.app.processEvents()

    def test_import_selection_lazy_rendering_and_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "many.pdf"
            make_pdf(path, 60)
            window = MainWindow()
            window.show()
            try:
                window.import_files([str(path), str(Path(directory) / "missing.pdf")])
                self.wait_for(lambda: window.completed == 2)
                self.assertEqual(len(window.document.pages), 60)
                self.assertEqual(window.failed, 1)
                self.assertIn("Failed", window.sources.item(1).text())
                self.wait_for(lambda: window.preview_key is not None)
                self.assertLess(len(window.thumbnail_ids), 60)
                old_key = window.preview_key
                window.centralWidget().setSizes([300, 240, 600])
                self.wait_for(lambda: window.preview_key != old_key)
                window.thumbnails.setCurrentRow(30)
                self.wait_for(lambda: window.preview_key is not None
                              and window.preview_key[0] == window.document.pages[30].id)
                window.zoom.setCurrentText("150%")
                self.wait_for(lambda: window.preview_key[1] == "150%")
                self.assertIsNotNone(window.preview.pixmap())
            finally:
                window.close()
                self.wait_for(lambda: window.cleaned)
            self.assertFalse(window.workspace.path.exists())

    def test_close_during_import_defers_cleanup(self):
        window = MainWindow()
        original_import = window.workspace.import_file
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "one.pdf"
            make_pdf(path, 1)
            def delayed(path):
                time.sleep(.15)
                return original_import(path)
            with patch.object(window.workspace, "import_file", side_effect=delayed):
                window.import_files([str(path), str(path)])
                window.close()
                self.assertTrue(window.workspace.path.exists())
                self.wait_for(lambda: window.cleaned)
                self.assertFalse(window.workspace.path.exists())
                self.assertEqual(len(window.pending), 0)


if __name__ == "__main__":
    unittest.main()
