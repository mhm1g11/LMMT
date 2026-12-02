import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

from lmmt.document import Annotation, Document, Page, SourceReference
from lmmt.editing import add_annotation
from lmmt.history import History


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.source = SourceReference("original.docx", "workspace.pdf")
        self.doc = Document().add_source(self.source, 3)

    def test_order_and_rotation_preserve_identity(self):
        ids = [p.id for p in self.doc.pages]
        changed = self.doc.reorder(reversed(ids)).rotate(ids[0], -90)
        self.assertEqual([p.id for p in changed.pages], list(reversed(ids)))
        self.assertEqual(changed.pages[-1].rotation, 270)
        self.assertEqual(changed.pages[-1].source_page_index, 0)
        self.assertEqual(self.doc.pages[0].rotation, 0)
        self.assertEqual(changed.id, self.doc.id)

    def test_json_round_trip_preserves_annotations_and_ids(self):
        changed = add_annotation(self.doc, self.doc.pages[0].id,
                                 Annotation("note", '{"text": "hello"}'))
        restored = Document.from_dict(json.loads(json.dumps(changed.to_dict())))
        self.assertEqual(restored, changed)

    def test_invalid_order_is_rejected(self):
        ids = [p.id for p in self.doc.pages]
        for order in (ids[:-1], ids + [ids[0]], [ids[0]] * 3, ["missing"] * 3):
            with self.assertRaises(ValueError):
                self.doc.reorder(order)

    def test_invalid_references_and_duplicate_ids(self):
        for operation in (
            lambda: Document(pages=(Page("missing", 0),)),
            lambda: replace(self.doc, pages=(self.doc.pages[0],) * 2),
            lambda: self.doc.add_source(self.source, 1),
            lambda: Page(self.source.id, -1),
            lambda: Page(self.source.id, 0, rotation=45),
            lambda: self.doc.add_source(SourceReference("x", "y"), -1),
            lambda: Document.from_dict({"schema_version": 99}),
        ):
            with self.assertRaises(ValueError):
                operation()

    def test_missing_page_and_invalid_rotation(self):
        with self.assertRaises(KeyError):
            self.doc.rotate("missing", 90)
        for degrees in (45, 90.0, True):
            with self.assertRaises(ValueError):
                self.doc.rotate(self.doc.pages[0].id, degrees)

    def test_duplicate_source_page_has_distinct_identity(self):
        page = Page(self.source.id, 0)
        doc = replace(self.doc, pages=self.doc.pages + (page,))
        self.assertNotEqual(doc.pages[0].id, doc.pages[-1].id)

    def test_immutable_collections(self):
        pages = list(self.doc.pages)
        doc = replace(self.doc, pages=pages)
        pages.clear()
        self.assertEqual(len(doc.pages), 3)
        with self.assertRaises(FrozenInstanceError):
            doc.pages[0].rotation = 90

    def test_history_and_branching(self):
        history = History(self.doc)
        changed = self.doc.rotate(self.doc.pages[0].id, 90)
        history.apply(changed)
        self.assertEqual(history.undo(), self.doc)
        self.assertEqual(history.redo(), changed)
        history.undo()
        other = self.doc.rotate(self.doc.pages[1].id, 180)
        history.apply(other)
        self.assertEqual(history.redo(), other)
        history.apply(other)
        self.assertEqual(history.undo(), self.doc)
        with self.assertRaises(ValueError):
            history.apply(Document())

    def test_model_does_not_change_source_files(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.pdf"
            source.write_bytes(b"untouched")
            doc = Document().add_source(SourceReference(source, source), 1)
            doc.rotate(doc.pages[0].id, 90).to_dict()
            self.assertEqual(source.read_bytes(), b"untouched")


if __name__ == "__main__":
    unittest.main()
