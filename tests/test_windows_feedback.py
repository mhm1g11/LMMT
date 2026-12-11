import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from lmmt.ui.window import MainWindow


def write_outline_pdf(path, password=None):
    from pypdf import PdfWriter
    writer = PdfWriter()
    for _ in range(3):
        writer.add_blank_page(300, 400)
    chapter = writer.add_outline_item(title="Chapter 1", page_number=0)
    writer.add_outline_item(title="Section 1.1", page_number=1, parent=chapter)
    writer.add_outline_item(title="Chapter 2", page_number=2)
    if password:
        writer.encrypt(password, algorithm="AES-256")
    with open(path, "wb") as handle:
        writer.write(handle)
    return path


class OutlineExportTests(unittest.TestCase):
    def test_saving_keeps_bookmarks_and_drops_ones_to_deleted_pages(self):
        from dataclasses import replace
        from lmmt.document import Document, SourceReference
        from lmmt.export.pdf import export_pdf
        from lmmt.rendering.outline import outline
        with tempfile.TemporaryDirectory() as folder:
            source = write_outline_pdf(Path(folder) / "book.pdf")
            document = Document().add_source(SourceReference(source, source), 3)
            out = Path(folder) / "out.pdf"
            export_pdf(document, out)
            self.assertEqual(outline(out), ((0, "Chapter 1", 0), (1, "Section 1.1", 1),
                                            (0, "Chapter 2", 2)))
            export_pdf(replace(document, pages=document.pages[1:]), out)
            self.assertEqual(outline(out), ((0, "Section 1.1", 0), (0, "Chapter 2", 1)))


class RetryTests(unittest.TestCase):
    def test_a_conversion_that_fails_once_is_tried_again(self):
        from lmmt.conversion.legacy import _with_one_retry
        calls = []

        def flaky(source, target):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("still starting")
            target.write_bytes(b"%PDF")
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "out.pdf"
            _with_one_retry(flaky, Path(folder) / "in.docx", target, pause=0)
            self.assertEqual(len(calls), 2)
            self.assertTrue(target.exists())


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, condition, seconds=15):
        deadline = time.monotonic()+seconds
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Background work did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"LMPT_DATA_DIR": str(self.root / "data")})
        self.env.start()
        self.w = MainWindow()
        self.w.resize(1200, 900)
        self.w.show()

    def tearDown(self):
        self.w.unsaved = False
        self.w.close()
        self.wait(lambda: self.w.cleaned)
        self.env.stop()
        self.temp.cleanup()

    def open(self, path):
        self.w.import_files([str(path)])
        self.wait(lambda: self.w.preview_key is not None and self.w.preview.isEnabled())

    def test_contents_pane_lists_headings_and_jumps_to_their_page(self):
        w = self.w
        self.open(write_outline_pdf(self.root / "book.pdf"))
        self.wait(lambda: w.contents.topLevelItemCount() == 2)
        self.assertTrue(w.contents_panel.isHidden())  # Collapsed until asked for.
        self.assertTrue(w.contents_button.isEnabled())
        w.contents_button.click()
        self.assertTrue(w.contents_panel.isVisibleTo(w))
        chapter = w.contents.topLevelItem(0)
        self.assertEqual((chapter.text(0), chapter.child(0).text(0)), ("Chapter 1", "Section 1.1"))
        self.assertTrue(chapter.isExpanded())
        self.assertEqual(chapter.child(0).text(1), "2")  # Page number.
        w._contents_clicked(w.contents.topLevelItem(1))
        self.wait(lambda: w.thumbnails.currentRow() == 2)
        # The pages move with the jump at once, not on the next scroll.
        self.assertEqual(w.scroll.widget().y(), -w.scroll.verticalScrollBar().value())
        w.contents_button.click()
        self.assertTrue(w.contents_panel.isHidden())

    def test_moving_a_page_far_down_keeps_the_view_drawn(self):
        from pypdf import PdfWriter
        w = self.w
        writer = PdfWriter()
        for _ in range(30):
            writer.add_blank_page(600, 800)
        path = self.root / "long.pdf"
        writer.write(str(path))
        self.open(path)
        first = w.document.pages[0].id
        w.move_page_items([first], 25)
        self.wait(lambda: w._row_for_id(first) is not None)
        self.app.processEvents()
        self.assertEqual(w.scroll.widget().y(), -w.scroll.verticalScrollBar().value())

    def test_merged_documents_each_get_a_heading_holding_their_own(self):
        w = self.w
        self.open(write_outline_pdf(self.root / "first.pdf"))
        from form_fixtures import write_form_pdf
        w.import_files([str(write_form_pdf(self.root / "second.pdf"))])
        self.wait(lambda: len(w.document.pages) == 4 and w.contents.topLevelItemCount() == 2
                  and w.contents.topLevelItem(0).text(0) == "first")
        first, second = w.contents.topLevelItem(0), w.contents.topLevelItem(1)
        self.assertEqual((first.text(0), first.text(1)), ("first", "1"))
        self.assertEqual([first.child(i).text(0) for i in range(first.childCount())],
                         ["Chapter 1", "Chapter 2"])
        self.assertEqual((second.text(0), second.text(1), second.childCount()), ("second", "4", 0))

    def test_remove_password_saves_the_opened_file_without_one(self):
        from pypdf import PdfReader
        w = self.w
        locked = write_outline_pdf(self.root / "locked.pdf", password="secret")
        with patch.object(MainWindow, "_ask_password", return_value="secret"):
            self.open(locked)
        self.assertTrue(PdfReader(locked).is_encrypted)
        self.assertIsNone(w.home_path)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            w.remove_password()
        self.wait(lambda: w.export_task is None and not PdfReader(locked).is_encrypted)
        self.assertEqual(w.home_path, locked.resolve())
        self.assertEqual(len(PdfReader(locked).pages), 3)

    def drag_note(self, start_offset, distance):
        from PySide6.QtTest import QTest
        w = self.w
        element = w.document.pages[0].annotations[-1]
        item = w.preview.elements[element.id]
        self.assertIsNotNone(item.editor)
        view = w.preview
        start = view.mapFromScene(item.mapToScene(start_offset))
        end = start + __import__("PySide6.QtCore", fromlist=["QPoint"]).QPoint(distance, 0)
        QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
        for step in range(1, 6):
            QTest.mouseMove(view.viewport(), start + (end-start)*step/5)
        QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        return element

    def test_a_new_post_it_can_be_dragged_straight_away_and_typing_continues(self):
        from lmmt.editing.elements import element_data
        w = self.w
        self.open(write_outline_pdf(self.root / "book.pdf"))
        w.set_edit_mode("note")
        element = self.drag_note(QPointF(60, 60), 60)
        before = element_data(element)["x"]
        self.wait(lambda: element_data(next(a for a in w.document.pages[0].annotations
                                            if a.id == element.id))["x"] > before+10)
        item = w.preview.elements[element.id]
        self.assertIsNotNone(item.editor)  # Still typing.
        from PySide6.QtTest import QTest
        QTest.keyClicks(w.preview.viewport(), "Hi")
        self.assertEqual(item.editor.toPlainText(), "Hi")

    def test_a_text_box_moves_by_its_frame_while_typing(self):
        from lmmt.editing.elements import element_data
        w = self.w
        self.open(write_outline_pdf(self.root / "book.pdf"))
        w.set_edit_mode("text")
        element = self.drag_note(QPointF(1.5, 30), 50)
        before = element_data(element)["x"]
        self.wait(lambda: element_data(next(a for a in w.document.pages[0].annotations
                                            if a.id == element.id))["x"] > before+10)
        self.assertIsNotNone(w.preview.elements[element.id].editor)
