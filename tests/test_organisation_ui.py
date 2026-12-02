import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QMimeData, QPointF, Qt
from PySide6.QtWidgets import QApplication
from pypdf import PdfReader, PdfWriter

from lmmt.ui.window import MainWindow


class DropEvent:
    def __init__(self, widget, ids, position):
        self.widget = widget
        self.mime = QMimeData()
        self.mime.setData(widget.mime_type, json.dumps(ids).encode())
        self.point = QPointF(position)
        self.accepted = False

    def source(self):
        return self.widget

    def mimeData(self):
        return self.mime

    def position(self):
        return self.point

    def acceptProposedAction(self):
        self.accepted = True

    def ignore(self):
        self.accepted = False


class OrganisationInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, condition):
        deadline = time.monotonic() + 10
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Background work did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.window = MainWindow()
        self.window.show()
        for name in ("first.pdf", "second.pdf"):
            writer = PdfWriter()
            for _ in range(3):
                writer.add_blank_page(width=200, height=300)
            writer.write(self.root / name)
            writer.close()
        self.window.import_files([str(self.root / name) for name in ("first.pdf", "second.pdf")])
        self.wait(lambda: self.window.completed == 2)
        self.wait(lambda: self.window.preview_key is not None
                  and len(self.window.thumbnail_ids) >= 3)

    def tearDown(self):
        self.window.close()
        self.wait(lambda: self.window.cleaned)
        self.temp.cleanup()

    def select(self, rows):
        widget = self.window.thumbnails
        widget.clearSelection()
        for row in rows:
            widget.item(row).setSelected(True)

    def test_drag_move_preserves_selection_zoom_and_thumbnail_icons(self):
        w = self.window
        self.select([0, 2])
        ids = w.selected_page_ids()
        w.zoom.setCurrentText("150%")
        self.wait(lambda: w.preview_key and w.preview_key[1] == "150%")
        icon = w.thumbnails.item(0).icon().cacheKey()
        item = w.thumbnails.item(4)
        event = DropEvent(w.thumbnails, ids, w.thumbnails.visualItemRect(item).bottomLeft())
        w.thumbnails.dropEvent(event)
        self.assertTrue(event.accepted)
        self.assertEqual([p.id for p in w.document.pages[3:5]], ids)
        self.assertEqual(w.selected_page_ids(), ids)
        self.assertEqual(w.thumbnails.item(3).icon().cacheKey(), icon)
        self.assertEqual(w.zoom.currentText(), "150%")
        w.undo()
        self.assertEqual([p.id for p in w.document.pages if p.id in ids], ids)
        self.assertEqual(w.selected_page_ids(), ids)
        w.redo()
        self.assertEqual([p.id for p in w.document.pages[3:5]], ids)

    def test_source_drag_remove_and_undo_synchronize_counts(self):
        w = self.window
        first, second = w.document.sources
        first_pages = [p.id for p in w.document.pages[:3]]
        position = w.sources.visualItemRect(w.sources.item(1)).bottomLeft()
        event = DropEvent(w.sources, [first.id], position)
        w.sources.dropEvent(event)
        self.assertEqual([s.id for s in w.document.sources], [second.id, first.id])
        self.assertEqual([p.id for p in w.document.pages[-3:]], first_pages)
        w.sources.clearSelection()
        w.sources.item(1).setSelected(True)
        self.assertEqual(len(w.selected_page_ids()), 3)
        w.remove_source_items()
        self.assertEqual(len(w.document.pages), 3)
        self.assertEqual(w.sources.count(), 1)
        w.undo()
        self.assertEqual(w.sources.count(), 2)
        self.assertEqual(len(w.document.pages), 6)
        self.assertIn("PDF | 3 pages", w.sources.item(1).text())

    def test_page_actions_blank_export_and_undo(self):
        w = self.window
        self.select([0, 1])
        w.duplicate_selected_pages()
        self.assertEqual(len(w.document.pages), 8)
        self.assertEqual(len(w.selected_page_ids()), 2)
        # Exercise QAction's bool signal: it must not be interpreted as degrees.
        w.page_actions[2].trigger()
        self.assertEqual([p.rotation for p in w.document.pages if p.id in w.selected_page_ids()], [90, 90])
        w.undo()
        self.assertTrue(all(p.rotation == 0 for p in w.document.pages))
        w.redo()
        selected = w.selected_page_ids()
        out = self.root / "extract.pdf"
        w.export_to(out, tuple(selected))
        self.wait(lambda: w.export_task is None)
        self.assertEqual([p.rotation for p in PdfReader(out).pages], [90, 90])
        w.delete_selected_pages()
        self.assertEqual(len(w.document.pages), 6)
        w.undo()
        self.assertEqual(w.selected_page_ids(), selected)
        w.insert_blank_page()
        self.assertEqual(len(w.document.pages), 9)
        self.assertEqual(len(w.selected_page_ids()), 1)
        all_out = self.root / "all.pdf"
        w.export_to(all_out)
        self.wait(lambda: w.export_task is None)
        self.assertEqual(len(PdfReader(all_out).pages), 9)
        w.undo()
        self.assertEqual(len(w.document.pages), 8)
        w.redo()
        self.assertEqual(len(w.document.pages), 9)

    def test_render_result_for_old_rotation_is_discarded(self):
        w = self.window
        page = w.document.pages[0]
        self.select([0])
        w.rotate_selected_pages()
        old_token = ("thumbnail", (page.id, "", (120, 156), page.rotation))
        # Wait for real worker before injecting a stale completion.
        self.wait(lambda: w.render_pool.activeThreadCount() == 0)
        w._render_done(old_token, None, "stale error")
        self.assertNotIn(page.id, w.thumbnail_errors)


if __name__ == "__main__":
    unittest.main()
