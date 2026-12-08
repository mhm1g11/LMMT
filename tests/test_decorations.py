import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from lmmt.document import Document, SourceReference, PageNumbers, Watermark


def application():
    """Qt application with Arial registered: offscreen Qt on Windows has no fonts."""
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    for name in ("arial.ttf", "arialbd.ttf"):
        font = Path("C:/Windows/Fonts") / name
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))
    return app


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document().add_source(SourceReference("a.pdf", "a.pdf"), 3)

    def test_labels_follow_position_start_and_skipped_cover(self):
        doc = replace(self.doc, page_numbers=PageNumbers("{page} of {total}", start=5))
        self.assertEqual([doc.number_label(i, 3) for i in range(3)], ["5 of 7", "6 of 7", "7 of 7"])
        doc = replace(self.doc, page_numbers=PageNumbers("Page {page} of {total}", skip_first=True))
        self.assertEqual([doc.number_label(i, 3) for i in range(3)],
                         [None, "Page 1 of 2", "Page 2 of 2"])
        self.assertEqual(doc.decorations(0, 3), ())
        self.assertEqual(self.doc.decorations(0, 3), ())

    def test_round_trip_and_older_data(self):
        doc = replace(self.doc, page_numbers=PageNumbers(), watermark=Watermark("DRAFT"))
        self.assertEqual(Document.from_dict(json.loads(json.dumps(doc.to_dict()))), doc)
        old = self.doc.to_dict()
        del old["page_numbers"], old["watermark"]
        self.assertEqual(Document.from_dict(old), self.doc)

    def test_edits_keep_settings(self):
        doc = replace(self.doc, watermark=Watermark("DRAFT"))
        self.assertEqual(doc.rotate(doc.pages[0].id, 90).watermark, doc.watermark)

    def test_invalid_values(self):
        for bad in (lambda: PageNumbers("{x}"), lambda: PageNumbers(start=-1),
                    lambda: PageNumbers(size=200), lambda: Watermark("  "),
                    lambda: Watermark("A", color="red"), lambda: Watermark("A", opacity=0)):
            with self.assertRaises(ValueError):
                bad()


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source.pdf"
        writer = PdfWriter()
        writer.add_blank_page(400, 600)
        rotated = writer.add_blank_page(400, 600)
        rotated.rotate(90)
        cropped = writer.add_blank_page(500, 700)
        cropped.cropbox = RectangleObject((40, 60, 440, 660))
        writer.write(self.source)
        writer.close()
        self.doc = Document().add_source(SourceReference(self.source, self.source), 3)

    def tearDown(self):
        self.temp.cleanup()

    def dark_region(self, path, index):
        """Bounding box of ink as fractions of the displayed page."""
        from PIL import ImageOps
        from lmmt.rendering.pdfium import render_page
        with render_page(path, index, 800, 800) as image:
            box = ImageOps.invert(image.convert("L")).getbbox()
            self.assertIsNotNone(box)
            return (box[0]/image.width, box[1]/image.height,
                    box[2]/image.width, box[3]/image.height)

    def test_numbers_sit_where_asked_on_rotated_and_cropped_pages(self):
        from lmmt.export.pdf import export_pdf
        for position, vertical, horizontal in (("bottom-center", "bottom", "center"),
                                               ("top-right", "top", "right"),
                                               ("bottom-left", "bottom", "left")):
            output = self.root / f"{position}.pdf"
            export_pdf(replace(self.doc, page_numbers=PageNumbers(position=position, size=14)), output)
            for index in range(3):
                left, top, right, bottom = self.dark_region(output, index)
                with self.subTest(position=position, page=index):
                    self.assertTrue(top > .85 if vertical == "bottom" else bottom < .15)
                    if horizontal == "center":
                        self.assertAlmostEqual((left+right)/2, .5, delta=.03)
                    else:
                        self.assertTrue(right < .2 if horizontal == "left" else left > .8)

    def test_watermark_is_centred_text_and_extracts_renumber(self):
        from lmmt.export.pdf import export_pdf
        output = self.root / "marked.pdf"
        doc = replace(self.doc, watermark=Watermark("DRAFT", "#000000", 1))
        export_pdf(doc, output)
        self.assertEqual(len(PdfReader(output).pages), 3)
        for index in range(3):
            left, top, right, bottom = self.dark_region(output, index)
            self.assertAlmostEqual((left+right)/2, .5, delta=.05)
            self.assertAlmostEqual((top+bottom)/2, .5, delta=.05)
        self.assertIn("DRAFT", PdfReader(output).pages[0].extract_text())
        extract = self.root / "extract.pdf"
        export_pdf(replace(self.doc, page_numbers=PageNumbers("Page {page} of {total}")),
                   extract, [doc.pages[2].id])
        # Extractors report word gaps as spaces or tabs depending on the platform.
        self.assertIn("Page 1 of 1", " ".join(PdfReader(extract).pages[0].extract_text().split()))


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()

    def wait(self, condition):
        deadline = time.monotonic()+15
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Worker did not finish")
            time.sleep(.01)

    def test_preview_thumbnails_reorder_and_undo(self):
        from lmmt.document.organisation import move_pages
        from lmmt.ui.window import MainWindow
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "three.pdf"
            writer = PdfWriter()
            for _ in range(3):
                writer.add_blank_page(300, 400)
            writer.write(path)
            writer.close()
            w = MainWindow()
            w.resize(1100, 760)
            w.show()
            try:
                w.import_files([str(path)])
                self.wait(lambda: w.preview_key is not None and len(w.thumbnail_ids) == 3)
                plain = w.thumbnails.item(0).icon().pixmap(104, 132).toImage()
                w.apply_document(replace(w.document, page_numbers=PageNumbers("{page} of {total}")))
                first = w.document.pages[0].id
                self.wait(lambda: len(w.thumbnail_ids) == 3 and w.preview.decorations
                          and w.preview.decorations[0] == "1 of 3")
                self.assertNotEqual(w.thumbnails.item(0).icon().pixmap(104, 132).toImage(), plain)
                w.apply_document(move_pages(w.document, [first], 3))
                self.assertEqual(w.page_decorations[first][0], "3 of 3")
                self.wait(lambda: len(w.thumbnail_ids) == 3
                          and first in w.scroll.canvases
                          and w.scroll.canvases[first].decorations[:1] == ("3 of 3",))
                w.undo()
                w.undo()
                self.assertEqual(w.page_decorations, {})
                self.wait(lambda: w.preview.decorations == () and len(w.thumbnail_ids) == 3)
            finally:
                w.close()
                self.wait(lambda: w.cleaned)

    def test_dialog_values(self):
        from lmmt.ui.decorations import DecorationDialog
        dialog = DecorationDialog()
        self.assertEqual(dialog.values(), (None, None))
        numbers = PageNumbers("Page {page}", "top-left", 3, True, 9)
        mark = Watermark("COPY", "#ff0000", .5, False)
        self.assertEqual(DecorationDialog(numbers, mark).values(), (numbers, mark))


if __name__ == "__main__":
    unittest.main()
