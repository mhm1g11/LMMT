import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from PySide6.QtWidgets import QApplication, QDialog
from pypdf import PdfReader, PdfWriter

from lmmt.document.organisation import duplicate_pages
from lmmt.editing import add_annotation
from lmmt.editing.assets import image_snapshot
from lmmt.editing.elements import make_element, element_data, update_element
from lmmt.export.pdf import export_pdf
from lmmt.ui.window import MainWindow


class EditingIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, condition):
        deadline = time.monotonic()+10
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Background work did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def test_ui_insert_update_delete_history_and_export_after_organisation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "input.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=200, height=300)
            writer.write(path)
            writer.close()
            image = root / "signature.png"
            Image.new("RGBA", (60, 20), (10, 40, 100, 128)).save(image)
            w = MainWindow()
            w.show()
            try:
                w.import_files([str(path)])
                self.wait(lambda: w.preview_key is not None)
                page_id = w.document.pages[0].id
                w.pending_asset = image_snapshot(image)
                w.edit_mode = "signature"
                w.insert_element(page_id, 30, 250)
                element = w.document.pages[0].annotations[0]
                self.assertIn(element.id, w.preview.elements)
                before = w.document
                w.change_element(page_id, element.id, dict(x=40, width=100, height=100/3))
                self.assertEqual(element_data(w.document.pages[0].annotations[0])["x"], 40)
                self.assertEqual(w.preview.page_id, page_id)
                w.undo()
                self.assertEqual(w.document, before)
                w.redo()
                w.preview.elements[element.id].setSelected(True)
                w.preview.delete_selected()
                self.assertEqual(w.document.pages[0].annotations, ())
                w.undo()
                self.assertEqual(w.document.pages[0].annotations[0].id, element.id)
                w.thumbnails.setCurrentRow(0)
                w.duplicate_selected_pages()
                w.rotate_selected_pages()
                out = root / "saved.pdf"
                w.export_to(out)
                self.wait(lambda: w.export_task is None)
                self.assertEqual(len(PdfReader(out).pages), 2)
                self.assertEqual(PdfReader(out).pages[1].rotation, 90)
                self.assertTrue(PdfReader(out).pages[1]["/Resources"]["/XObject"])
            finally:
                w.close()
                self.wait(lambda: w.cleaned)

    def test_duplicated_pages_export_independent_text(self):
        from lmmt.document import Document, SourceReference
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "input.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=200, height=300)
            writer.write(path)
            writer.close()
            doc = Document().add_source(SourceReference(path, path), 1)
            element = make_element("text", 20, 200, 150, 40, text="First", font="Arial",
                                   size=14, color="#000000", align="center")
            doc = add_annotation(doc, doc.pages[0].id, element)
            doc = duplicate_pages(doc, [doc.pages[0].id])
            doc = update_element(doc, doc.pages[1].id, element.id, text="Second")
            out = root / "out.pdf"
            export_pdf(doc, out)
            pages = PdfReader(out).pages
            self.assertEqual(pages[0].extract_text().strip(), "First")
            self.assertEqual(pages[1].extract_text().strip(), "Second")


if __name__ == "__main__":
    unittest.main()
