import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lmmt.editing.elements import element_data, is_note
from lmmt.ui.window import MainWindow
from test_navigation_notes import write_text_pdf


class InlineEditingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        font = Path("C:/Windows/Fonts/arial.ttf")
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))

    def wait(self, condition):
        deadline = time.monotonic()+15
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Background work did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "text.pdf"
        write_text_pdf(path)
        self.w = MainWindow()
        self.w.show()
        self.w.import_files([str(path)])
        self.wait(lambda: self.w.preview_key is not None and self.w.preview.isEnabled())

    def tearDown(self):
        self.w.close()
        self.wait(lambda: self.w.cleaned)
        self.temp.cleanup()

    def annotation(self):
        return self.w.document.pages[0].annotations[-1]

    def editor(self):
        return self.w.preview.elements[self.annotation().id].editor

    def test_a_new_post_it_is_typed_on_the_page_without_a_dialog(self):
        w = self.w
        w.set_edit_mode("note")
        self.assertTrue(is_note(self.annotation()))
        self.assertIsNotNone(self.editor())
        self.assertEqual(self.editor().toPlainText(), "")
        self.editor().document().setPlainText("Buy milk")
        w.preview.finish_editing()
        self.wait(lambda: element_data(self.annotation())["text"] == "Buy milk")
        self.assertIsNone(w.preview.elements[self.annotation().id].editor)
        self.assertEqual(len(w.document.pages[0].annotations), 1)

    def test_real_keystrokes_reach_the_box_after_the_page_redraws(self):
        w = self.w
        w.set_edit_mode("note")
        # The page is redrawn after the insert; the keyboard must return to the box by itself.
        self.wait(lambda: w.preview.isEnabled() and w.preview.hasFocus())
        QTest.keyClicks(w.preview.viewport(), "Hello there")
        self.assertEqual(self.editor().toPlainText(), "Hello there")
        QTest.keyClick(w.preview.viewport(), Qt.Key.Key_Escape)
        self.wait(lambda: element_data(self.annotation())["text"] == "Hello there")

    def test_losing_focus_for_other_reasons_keeps_the_new_post_it_open(self):
        from PySide6.QtGui import QFocusEvent
        w = self.w
        w.set_edit_mode("note")
        self.wait(lambda: w.preview.isEnabled())
        editor = self.editor()
        for reason in (Qt.FocusReason.OtherFocusReason, Qt.FocusReason.PopupFocusReason,
                       Qt.FocusReason.ActiveWindowFocusReason):
            editor.focusOutEvent(QFocusEvent(QFocusEvent.Type.FocusOut, reason))
        self.wait(lambda: False if False else True)
        self.app.processEvents()
        self.assertEqual(len(w.document.pages[0].annotations), 1)
        self.assertIs(self.editor(), editor)
        # Clicking elsewhere ends editing but keeps the (empty) note.
        editor.focusOutEvent(QFocusEvent(QFocusEvent.Type.FocusOut, Qt.FocusReason.MouseFocusReason))
        self.wait(lambda: self.editor() is None)
        self.app.processEvents()
        self.assertEqual(len(w.document.pages[0].annotations), 1)

    def test_clicking_on_the_empty_paper_keeps_editing_and_places_the_cursor(self):
        w = self.w
        w.set_edit_mode("note")
        self.wait(lambda: w.preview.isEnabled() and w.preview.hasFocus())
        item = w.preview.elements[self.annotation().id]
        data = element_data(self.annotation())
        # The empty text is one line tall, but the sheet is much taller: click low on the sheet.
        point = w.preview.mapFromScene(item.mapToScene(data["width"]/2, data["height"]*.7))
        QTest.mouseClick(w.preview.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.wait(lambda: False if False else True)
        self.app.processEvents()
        self.assertEqual(len(w.document.pages[0].annotations), 1)
        self.assertIsNotNone(self.editor())
        QTest.keyClicks(w.preview.viewport(), "typed after clicking")
        self.assertEqual(self.editor().toPlainText(), "typed after clicking")

    def test_esc_on_an_untouched_new_post_it_takes_it_away_again(self):
        w = self.w
        before = w.document
        w.set_edit_mode("note")
        w.preview.finish_editing()
        self.app.processEvents()
        self.assertEqual(len(w.document.pages[0].annotations), 1)
        before = w.document
        w.set_edit_mode("note")
        self.wait(lambda: self.editor() is not None)
        QTest.keyClick(w.preview.viewport(), Qt.Key.Key_Escape)
        self.wait(lambda: w.document == before)

    def test_typing_keys_and_delete_do_not_remove_the_box(self):
        w = self.w
        w.set_edit_mode("text")
        element_id = self.annotation().id
        QTest.keyClick(w.preview, Qt.Key.Key_Delete)
        QTest.keyClick(w.preview, Qt.Key.Key_Backspace)
        self.app.processEvents()
        self.assertEqual([a.id for a in w.document.pages[0].annotations], [element_id])
        self.assertIsNotNone(self.editor())

    def test_the_box_grows_to_hold_long_text_and_keeps_typing_through_redraws(self):
        w = self.w
        w.set_edit_mode("note")
        height = element_data(self.annotation())["height"]
        self.editor().document().setPlainText("\n".join(f"line {i}" for i in range(30)))
        # Rebuilding the page image (zoom, resize) must not lose what was typed.
        w.preview.set_page(w.preview.base_pixmap.toImage(), w.preview.geometry, w.document.pages[0])
        self.assertIsNotNone(self.editor())
        self.assertIn("line 29", self.editor().toPlainText())
        w.preview.finish_editing()
        self.wait(lambda: element_data(self.annotation())["height"] > height)
        self.assertIn("line 29", element_data(self.annotation())["text"])

    def test_double_click_edits_an_existing_text_in_place(self):
        w = self.w
        w.set_edit_mode("text")
        w.preview.finish_editing()
        self.app.processEvents()
        element_id = self.annotation().id
        w.preview.start_editing(element_id)
        self.assertIsNotNone(self.editor())
        self.editor().document().setPlainText("Changed")
        w.preview.finish_editing()
        self.wait(lambda: element_data(self.annotation())["text"] == "Changed")


if __name__ == "__main__":
    unittest.main()
