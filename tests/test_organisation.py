import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject
from PIL import Image

from lmmt.document import Document, SourceReference, Annotation
from lmmt.document.organisation import (
    move_pages, move_sources, remove_sources, delete_pages, duplicate_pages,
    rotate_pages, insert_blank,
)
from lmmt.history import History
from lmmt.export.pdf import export_pdf


class OrganisationTests(unittest.TestCase):
    def setUp(self):
        self.a = SourceReference("a.pdf", "a.pdf")
        self.b = SourceReference("b.pdf", "b.pdf")
        self.c = SourceReference("c.pdf", "c.pdf")
        self.doc = Document().add_source(self.a, 3).add_source(self.b, 2).add_source(self.c, 2)
        self.ids = [p.id for p in self.doc.pages]

    def test_multi_page_move_uses_document_order_and_original_boundary(self):
        moved = move_pages(self.doc, [self.ids[3], self.ids[1]], 6)
        self.assertEqual([p.id for p in moved.pages],
                         [self.ids[i] for i in (0, 2, 4, 5, 1, 3, 6)])
        self.assertEqual(move_pages(self.doc, self.ids[:2], 2), self.doc)

    def test_source_move_preserves_internal_order_and_unmoved_order(self):
        interleaved = self.doc.reorder([self.ids[i] for i in (3, 2, 5, 1, 4, 0, 6)])
        moved = move_sources(interleaved, [self.a.id], 3)
        self.assertEqual([s.id for s in moved.sources], [self.b.id, self.c.id, self.a.id])
        self.assertEqual([p.id for p in moved.pages],
                         [self.ids[i] for i in (3, 5, 4, 6, 2, 1, 0)])
        front = move_sources(interleaved, [self.c.id], 0)
        self.assertEqual([p.id for p in front.pages[:2]], [self.ids[5], self.ids[6]])

    def test_remove_duplicate_rotate_annotations_and_history(self):
        note = Annotation("note", '{"text":"preserved"}')
        doc = self.doc.replace_page(replace(self.doc.pages[1], annotations=(note,)))
        duplicated = duplicate_pages(doc, [self.ids[1]])
        original, clone = duplicated.pages[1:3]
        self.assertNotEqual(original.id, clone.id)
        self.assertEqual(original.annotations, clone.annotations)
        rotated = rotate_pages(duplicated, [clone.id], -90)
        self.assertEqual(rotated.pages[2].rotation, 270)
        self.assertEqual(rotated.pages[1], original)
        removed = remove_sources(rotated, [self.a.id])
        self.assertFalse(any(p.source_id == self.a.id for p in removed.pages))
        history = History(doc)
        for state in (duplicated, rotated, removed):
            history.apply(state)
        self.assertEqual(history.undo(), rotated)
        self.assertEqual(history.undo(), duplicated)
        self.assertEqual(history.redo(), rotated)
        history.apply(delete_pages(rotated, [clone.id]))
        self.assertEqual(history.redo(), history.current)

    def test_blank_and_input_validation(self):
        blank = SourceReference("blank.pdf", "blank.pdf")
        inserted = insert_blank(self.doc, blank, 2)
        self.assertEqual(inserted.pages[2].source_id, blank.id)
        self.assertEqual([p.id for p in inserted.pages if p.source_id != blank.id], self.ids)
        self.assertEqual(insert_blank(inserted, blank, 3).sources.count(blank), 1)
        for operation in (
            lambda: move_pages(self.doc, ["missing"], 0),
            lambda: move_sources(self.doc, ["missing"], 0),
            lambda: move_pages(self.doc, self.ids, -1),
            lambda: rotate_pages(self.doc, self.ids, 45),
            lambda: insert_blank(self.doc, blank, 99),
        ):
            with self.assertRaises(ValueError):
                operation()


class ExportTests(unittest.TestCase):
    def test_order_duplicate_rotations_and_stream_quality(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "vector.pdf"
            writer = PdfWriter()
            for width in (200, 300):
                page = writer.add_blank_page(width=width, height=400)
                stream = DecodedStreamObject()
                stream.set_data(b"0 0 1 rg 10 10 50 50 re f")
                page[NameObject("/Contents")] = writer._add_object(stream)
            writer.pages[0].rotate(90)
            writer.write(path)
            writer.close()
            before = path.read_bytes()
            source = SourceReference(path, path)
            doc = Document().add_source(source, 2)
            doc = duplicate_pages(doc, [doc.pages[0].id])
            doc = rotate_pages(doc, [doc.pages[1].id], 90)
            doc = doc.reorder([doc.pages[i].id for i in (2, 1, 0)])
            output = root / "output.pdf"
            export_pdf(doc, output)
            reader = PdfReader(output)
            self.assertEqual([int(p.mediabox.width) for p in reader.pages], [300, 200, 200])
            self.assertEqual([p.rotation for p in reader.pages], [0, 180, 90])
            for page in reader.pages:
                self.assertEqual(page.get_contents().get_data(), b"0 0 1 rg 10 10 50 50 re f")
            self.assertEqual(path.read_bytes(), before)
            extract = root / "extract.pdf"
            export_pdf(doc, extract, [doc.pages[2].id, doc.pages[0].id])
            self.assertEqual([int(p.mediabox.width) for p in PdfReader(extract).pages], [300, 200])

    def test_image_stream_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_path = root / "image.pdf"
            Image.new("RGB", (64, 64), "red").save(source_path, "PDF")
            source = SourceReference(source_path, source_path)
            doc = Document().add_source(source, 1)
            output = root / "out.pdf"
            export_pdf(doc, output)
            def image_stream(path):
                xobjects = PdfReader(path).pages[0]["/Resources"]["/XObject"]
                return next(iter(xobjects.values())).get_object()._data
            self.assertEqual(image_stream(source_path), image_stream(output))

    def test_protection_atomic_failure_and_unsupported_annotations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "original.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=100, height=100)
            writer.write(path)
            writer.close()
            doc = Document().add_source(SourceReference(path, path), 1)
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                export_pdf(doc, path)
            output = root / "existing.pdf"
            output.write_bytes(b"keep")
            with patch("lmmt.export.pdf.PdfWriter.write", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    export_pdf(doc, output)
            self.assertEqual(output.read_bytes(), b"keep")
            self.assertEqual(list(root.glob(".lmmt-*")), [])
            with self.assertRaises(ValueError):
                export_pdf(doc, output, protected_paths=[output])
            annotated = doc.replace_page(replace(doc.pages[0], annotations=(Annotation("note"),)))
            with self.assertRaises(ValueError):
                export_pdf(annotated, output)
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
