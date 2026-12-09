import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

from lmmt.ui import recovery
from lmmt.ui.window import MainWindow
from test_navigation_notes import write_text_pdf


class UnsavedWorkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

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
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"LMPT_DATA_DIR": str(self.root / "data")})
        self.env.start()
        self.pdf = self.root / "text.pdf"
        write_text_pdf(self.pdf)
        self.w = MainWindow()
        self.w.show()
        self.w.import_files([str(self.pdf)])
        self.wait(lambda: self.w.preview_key is not None and self.w.preview.isEnabled())

    def tearDown(self):
        self.w.unsaved = False
        self.w.close()
        self.wait(lambda: self.w.cleaned)
        self.env.stop()
        self.temp.cleanup()

    def test_opening_a_file_is_not_unsaved_work_but_an_edit_is(self):
        self.assertFalse(self.w.unsaved)
        self.w.rotate_selected_pages(90)
        self.wait(lambda: self.w.unsaved)

    def test_closing_with_changes_asks_and_cancel_keeps_the_window(self):
        self.w.set_edit_mode("text")
        self.wait(lambda: self.w.unsaved)
        with patch.object(MainWindow, "_can_ask_user", return_value=True), \
             patch.object(QMessageBox, "exec", return_value=0), \
             patch.object(QMessageBox, "clickedButton", return_value=None):
            self.w.close()
        self.assertTrue(self.w.isVisible())
        self.assertFalse(self.w.closing)

    def test_save_marks_the_work_saved_and_autosave_keeps_an_editable_copy(self):
        self.w.set_edit_mode("note")
        self.w.preview.finish_editing()
        self.wait(lambda: self.w.unsaved)
        self.w.autosave()
        path = recovery.autosave_path()
        self.wait(lambda: self.w.autosave_task is None and path.exists())
        # A copy left behind by a session that is no longer running is offered on start.
        stale = path.with_name("unsaved-work-999999.pdf")
        path.replace(stale)
        self.assertEqual(recovery.leftover_autosaves(), [stale])
        out = self.root / "saved.pdf"
        self.w.export_to(out)
        self.wait(lambda: self.w.export_task is None and out.exists())
        self.assertFalse(self.w.unsaved)


if __name__ == "__main__":
    unittest.main()


class SaveInPlaceTests(UnsavedWorkTests):
    def test_save_writes_back_to_the_opened_pdf_and_save_as_moves_it(self):
        import pypdfium2
        from lmmt.export.pdf import export_pdf
        w = self.w
        self.assertEqual(w.home_path, self.pdf.resolve())
        w.set_edit_mode("note")
        editor = w.preview.elements[w.document.pages[0].annotations[-1].id].editor
        editor.document().setPlainText("Saved in place")
        w.preview.finish_editing()
        self.wait(lambda: w.unsaved and "Saved in place" in str(w.document.pages[0].annotations[-1].payload_json))
        before = self.pdf.read_bytes()
        w.save_pdf()
        self.wait(lambda: w.export_task is None and self.pdf.read_bytes() != before)
        self.assertFalse(w.unsaved)
        text = pypdfium2.PdfDocument(str(self.pdf))[0].get_textpage().get_text_range()
        self.assertIn("Saved in place", text)
        self.assertIn("Hello", text)
        # The working copy is untouched, so saving again does not double the note.
        w.rotate_selected_pages(90)
        self.wait(lambda: w.unsaved)
        w.save_pdf()
        self.wait(lambda: w.export_task is None and not w.unsaved)
        self.assertEqual(pypdfium2.PdfDocument(str(self.pdf))[0].get_textpage()
                         .get_text_range().count("Saved in place"), 1)
        # Save As: later saves go to the new file; the opened one stays as it was.
        other = self.root / "copy.pdf"
        with patch.object(MainWindow, "_ask_save_path", return_value=str(other)):
            w.save_as()
        self.wait(lambda: w.export_task is None and other.exists())
        self.assertEqual(w.home_path, other.resolve())
        # Working copies can never be the target, even when named.
        with self.assertRaises(ValueError):
            export_pdf(w.document, w.document.sources[0].pdf_path,
                       replaceable=w.document.sources[0].pdf_path)
        # Without being the chosen file, other originals stay protected.
        with self.assertRaises(ValueError):
            export_pdf(w.document, self.pdf)
