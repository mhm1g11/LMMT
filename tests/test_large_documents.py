import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path

from pypdf import PdfWriter

from lmmt.document import Document, SourceReference
from lmmt.document.organisation import rotate_pages
from lmmt.history import History


def blank_pdf(path, pages, width=300, height=400):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=width, height=height)
    with open(path, "wb") as stream:
        writer.write(stream)
    writer.close()


class BoundedHistoryTests(unittest.TestCase):
    def setUp(self):
        self.doc = Document().add_source(SourceReference("a.pdf", "a.pdf"), 2)
        self.page = self.doc.pages[0].id

    def test_oldest_steps_drop_and_ids_survive(self):
        history = History(self.doc, limit=3)
        states = [self.doc]
        for _ in range(5):
            states.append(rotate_pages(states[-1], [self.page], 90))
            history.apply(states[-1])
        undone = 0
        while history.can_undo:
            history.undo()
            undone += 1
        self.assertEqual(undone, 3)
        self.assertIs(history.current, states[2])
        for _ in range(3):
            history.redo()
        self.assertIs(history.current, states[5])
        self.assertFalse(history.can_redo)
        self.assertEqual([p.id for p in history.current.pages], [p.id for p in self.doc.pages])

    def test_snapshots_cover_undo_present_and_redo(self):
        history = History(self.doc, limit=2)
        a = rotate_pages(self.doc, [self.page], 90)
        b = rotate_pages(a, [self.page], 90)
        c = rotate_pages(b, [self.page], 90)
        for state in (a, b, c):
            history.apply(state)
        history.undo()
        self.assertEqual(history.snapshots(), (a, b, c))

    def test_invalid_limit(self):
        for limit in (0, -1, 1.5, None):
            with self.assertRaises(ValueError):
                History(self.doc, limit=limit)


class WorkspaceSizeTests(unittest.TestCase):
    def test_sizes_come_from_the_validating_pass(self):
        from lmmt.conversion.workspace import Workspace
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "two.pdf"
            blank_pdf(path, 2, 200, 500)
            workspace = Workspace()
            try:
                source, count, sizes, _ = workspace.import_file(path, with_sizes=True)
                self.assertEqual(count, 2)
                self.assertEqual([tuple(map(float, s)) for s in sizes], [(200., 500., 0)]*2)
                self.assertEqual(len(workspace.import_file(path)), 2)
            finally:
                workspace.close()


class LargeWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, condition):
        deadline = time.monotonic()+20
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Worker did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def setUp(self):
        from lmmt.ui.window import MainWindow
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "many.pdf"
        blank_pdf(self.path, 300)
        self.w = MainWindow()
        self.w.history = History(self.w.document, limit=5)
        self.w.resize(1100, 760)
        self.w.show()
        self.w.import_files([str(self.path)])
        self.wait(lambda: self.w.completed == 1 and self.w.preview_key is not None)

    def tearDown(self):
        self.w.close()
        self.wait(lambda: self.w.cleaned)
        self.temp.cleanup()

    def test_page_widgets_stay_bounded_while_scrolling(self):
        w = self.w
        self.assertEqual(len(w.document.pages), 300)
        self.assertLess(len(w.scroll.slots), 20)
        bar = w.scroll.verticalScrollBar()
        bar.setValue(w.scroll.positions[200])
        self.wait(lambda: w.thumbnails.currentRow() in range(198, 203)
                  and w.document.pages[0].id not in w.scroll.slots)
        self.assertLess(len(w.scroll.slots), 20)
        self.assertIn(w.document.pages[200].id, w.scroll.slots)
        slot = w.scroll.slots[w.document.pages[200].id]
        self.assertEqual(slot.y(), w.scroll.positions[200])
        self.assertEqual(slot.accessibleName(), "Page 201 of 300")

    def test_in_place_edits_keep_items_and_history_stays_bounded(self):
        from PySide6.QtCore import Qt
        w = self.w
        items = [w.thumbnails.item(i) for i in range(w.thumbnails.count())]
        page = w.document.pages[3].id
        for _ in range(8):
            w.apply_document(rotate_pages(w.document, [page], 90))
        self.assertEqual([w.thumbnails.item(i) for i in range(w.thumbnails.count())], items)
        self.assertEqual(w.document.pages[3].rotation, 0)
        self.assertNotIn("rotated", w.thumbnails.item(3).data(Qt.ItemDataRole.AccessibleTextRole))
        w.undo()
        self.assertIn("rotated 270 degrees",
                      w.thumbnails.item(3).data(Qt.ItemDataRole.AccessibleTextRole))
        w.redo()
        self.assertLessEqual(len(w.view_states), 6)
        undone = 0
        while w.history.can_undo:
            w.undo()
            undone += 1
        self.assertEqual(undone, 5)
        self.assertEqual(w.document.pages[3].rotation, (8-5)*90 % 360)
        self.assertEqual(w.thumbnails.count(), 300)

    def test_accessible_names_and_keyboard_routes(self):
        from PySide6.QtCore import Qt
        w = self.w
        self.assertEqual(w.thumbnails.accessibleName(), "Pages")
        self.assertEqual(w.zoom.accessibleName(), "Zoom")
        text = w.thumbnails.item(1).data(Qt.ItemDataRole.AccessibleTextRole)
        self.assertEqual(text, "Page 2 of 300: many.pdf, page 2")
        names = {w.rail.widgetForAction(a).accessibleName() for a in w.rail_actions.values()}
        self.assertTrue({"Import", "Add text", "Undo", "Redo", "Save PDF"} <= names)
        w.step_zoom(1)
        self.assertEqual(w.zoom.currentText(), "100%")
        w.step_zoom(1)
        self.assertEqual(w.zoom.currentText(), "125%")
        w.zoom.setCurrentIndex(0)
        w.thumbnails.setCurrentRow(0)
        w.step_page(1)
        self.assertEqual(w.thumbnails.currentRow(), 1)
        w.step_page(-5)
        self.assertEqual(w.thumbnails.currentRow(), 0)
        w.thumbnails.setFocus()
        self.app.processEvents()
        w.cycle_focus(1)
        self.app.processEvents()
        self.assertTrue(w.preview.hasFocus() or w.scroll.isAncestorOf(w.focusWidget()))
        w.cycle_focus(-1)
        self.app.processEvents()
        self.assertTrue(w.thumbnails.hasFocus())

    def test_arrow_keys_nudge_selected_element_in_pdf_points(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from lmmt.editing import add_annotation
        from lmmt.editing.elements import make_element, element_data
        w = self.w
        page = w.document.pages[0]
        element = make_element("text", 50, 300, 100, 40, 0, text="Move", font="Helvetica",
                               size=12, color="#000000", align="left", bold=False, italic=False)
        w.apply_document(add_annotation(w.document, page.id, element))
        w.thumbnails.setCurrentRow(0)
        self.wait(lambda: w.preview.page_id == page.id and element.id in w.preview.elements)
        w.preview.elements[element.id].setSelected(True)
        w.preview.setFocus()
        QTest.keyClick(w.preview, Qt.Key.Key_Right)
        QTest.keyClick(w.preview, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
        data = element_data(w.document.pages[0].annotations[0])
        self.assertAlmostEqual(data["x"], 51)
        self.assertAlmostEqual(data["y"], 310)
        self.assertEqual(w.document.pages[0].annotations[0].id, element.id)


if __name__ == "__main__":
    unittest.main()
