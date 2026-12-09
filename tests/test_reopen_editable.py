import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication

from lmmt.conversion.workspace import Workspace
from lmmt.document import Document, PageNumbers, Watermark, restore_edits
from lmmt.editing import add_annotation
from lmmt.editing.elements import NOTE_FILL, NOTE_TEXT, element_data, make_element
from lmmt.export.pdf import export_pdf
from test_navigation_notes import write_text_pdf


class ReopenEditableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = Workspace()

    def tearDown(self):
        self.workspace.close()
        self.temp.cleanup()

    def open(self, path):
        source, count, sizes, edits = self.workspace.import_file(path, with_sizes=True)
        return restore_edits(Document().add_source(source, count), source, edits), source

    def test_saved_elements_come_back_editable_and_the_page_comes_back_clean(self):
        import pypdfium2
        original = write_text_pdf(self.root / "plain.pdf") or self.root / "plain.pdf"
        document, _ = self.open(original)
        page = document.pages[0]
        note = make_element("text", 100, 500, 170, 150, 0, text="Remember this", font="Helvetica",
                            size=12, color=NOTE_TEXT, align="left", bold=False, italic=False,
                            fill=NOTE_FILL)
        ink = make_element("ink", 50, 50, 40, 40, 0, points=[[0, 0], [20, 20], [40, 0]],
                           color="#ff0000", opacity=1, stroke_width=2)
        document = add_annotation(add_annotation(document, page.id, note), page.id, ink)
        from dataclasses import replace
        document = replace(document, page_numbers=PageNumbers(), watermark=Watermark("DRAFT"))
        saved = self.root / "saved.pdf"
        export_pdf(document, saved)
        # Other viewers see the edits as part of the page.
        text = pypdfium2.PdfDocument(str(saved))[0].get_textpage().get_text_range()
        self.assertIn("Remember this", text)
        self.assertIn("DRAFT", text)

        reopened, source = self.open(saved)
        elements = reopened.pages[0].annotations
        self.assertEqual({a.id for a in elements}, {note.id, ink.id})
        self.assertEqual(element_data(next(a for a in elements if a.id == note.id))["text"],
                         "Remember this")
        self.assertEqual(reopened.watermark, Watermark("DRAFT"))
        self.assertEqual(reopened.page_numbers, PageNumbers())
        # The working copy shows only the original page: no drawn note, watermark or ink.
        clean = pypdfium2.PdfDocument(str(source.pdf_path))[0]
        clean_text = clean.get_textpage().get_text_range()
        self.assertNotIn("Remember this", clean_text)
        self.assertNotIn("DRAFT", clean_text)
        self.assertIn("Hello", clean_text)
        from pypdf import PdfReader
        self.assertFalse(PdfReader(source.pdf_path).pages[0].get("/Annots"))
        # The user's saved file is untouched by reopening.
        self.assertIn("Remember this", pypdfium2.PdfDocument(str(saved))[0].get_textpage().get_text_range())
        # Saving again does not stack a second copy of the edits.
        again = self.root / "again.pdf"
        export_pdf(reopened, again)
        twice, _ = self.open(again)
        self.assertEqual(len(twice.pages[0].annotations), 2)
        self.assertEqual(pypdfium2.PdfDocument(str(again))[0].get_textpage()
                         .get_text_range().count("Remember this"), 1)

    def test_edits_survive_compression(self):
        from lmmt.export.compression import compress_pdf
        path = self.root / "plain.pdf"
        write_text_pdf(path)
        document, _ = self.open(path)
        note = make_element("text", 100, 500, 170, 150, 0, text="Compressed note", font="Helvetica",
                            size=12, color=NOTE_TEXT, align="left", bold=False, italic=False,
                            fill=NOTE_FILL)
        document = add_annotation(document, document.pages[0].id, note)
        saved, small = self.root / "saved.pdf", self.root / "small.pdf"
        export_pdf(document, saved)
        compress_pdf(saved, small, "Balanced")
        reopened, source = self.open(small)
        self.assertEqual([a.id for a in reopened.pages[0].annotations], [note.id])
        import pypdfium2
        self.assertNotIn("Compressed note", pypdfium2.PdfDocument(str(source.pdf_path))[0]
                         .get_textpage().get_text_range())

    def test_a_plain_pdf_has_no_edits(self):
        path = self.root / "plain.pdf"
        write_text_pdf(path)
        _, _, _, edits = self.workspace.import_file(path, with_sizes=True)
        self.assertIsNone(edits)


if __name__ == "__main__":
    unittest.main()
