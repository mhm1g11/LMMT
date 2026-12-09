import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path

from PySide6.QtGui import QImage, QPainter, QColor, QFontDatabase
from PySide6.QtWidgets import QApplication

from lmmt.editing import add_annotation
from lmmt.editing.elements import make_element, is_note, note_count, element_data, NOTE_FILL
from lmmt.editing.painting import paint_element
from lmmt.rendering.pdfium import find_text
from lmmt.ui.chrome import NOTE_ROLE
from lmmt.ui.window import MainWindow
from PySide6.QtCore import Qt


def write_text_pdf(path):
    body = (b"BT /F1 24 Tf 50 700 Td (Hello Needle world) Tj ET "
            b"BT /F1 24 Tf 50 600 Td (another needle here) Tj ET")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(body) + body + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, item in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + item + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects)+1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects)+1, xref)
    Path(path).write_bytes(out)


class NotesAndSearchTests(unittest.TestCase):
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

    def note(self, **extra):
        return make_element("text", 40, 300, 170, 150, 0, text="Remember", font="Helvetica",
                            size=12, color="#000000", align="left", fill=NOTE_FILL, **extra)

    def test_a_note_is_a_text_element_on_coloured_paper(self):
        note = self.note()
        plain = make_element("text", 0, 0, 100, 40, 0, text="Hi", font="Helvetica", size=12,
                             color="#000000", align="left")
        self.assertTrue(is_note(note))
        self.assertFalse(is_note(plain))
        with self.assertRaises(ValueError):
            make_element("text", 0, 0, 100, 40, 0, text="Hi", font="Helvetica", size=12,
                         color="#000000", align="left", fill="yellow")

    def test_note_paper_is_painted_behind_the_text(self):
        image = QImage(170, 150, QImage.Format.Format_RGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        paint_element(painter, "text", element_data(self.note()))
        painter.end()
        self.assertEqual(QColor(image.pixel(160, 10)).name(), NOTE_FILL)

    def test_search_finds_every_match_with_boxes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "text.pdf"
            write_text_pdf(path)
            matches = find_text(str(path), 0, "needle")
            self.assertEqual(len(matches), 2)
            self.assertTrue(all(len(rects[0]) == 4 for rects in matches))
            self.assertEqual(find_text(str(path), 0, "absent"), ())
            self.assertEqual(find_text(str(path), 0, ""), ())

    def test_window_search_counter_notes_and_toolbar_position(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "text.pdf"
            write_text_pdf(path)
            w = MainWindow()
            w.show()
            try:
                self.assertFalse(w.page_counter.isEnabled())
                w.import_files([str(path)])
                self.wait(lambda: w.preview_key is not None and w.preview.isEnabled())
                self.assertEqual((w.page_counter.field.text(), w.page_counter.label.text()), ("1", "/ 1"))
                # Search
                w.open_find()
                self.assertTrue(w.find_bar.isVisible())
                w.find_bar.field.setText("needle")
                w.find_bar.timer.stop()
                w._run_find()
                self.wait(lambda: w.finder.status() == "1 of 2")
                self.assertEqual(w.find_bar.status.text(), "1 of 2")
                w.finder.step(1)
                self.assertEqual(w.find_bar.status.text(), "2 of 2")
                w.finder.step(1)
                self.assertEqual(w.find_bar.status.text(), "1 of 2")
                self.assertEqual(len(w.finder.for_page(w.document.pages[0].id)), 2)
                self.wait(lambda: w.preview.find_layer is not None)
                w.close_find()
                self.assertFalse(w.find_bar.isVisible())
                self.assertIsNone(w.finder.current_match())
                # Counter and bar layout without editing controls: both centred
                w._arrange_bar()
                self.assertEqual([w.bar_layout.stretch(i) for i in range(5)], [1, 0, 0, 1, 0])
                # Post-it note: marker on the thumbnail, editing controls shown, bar moves right
                page = w.document.pages[0]
                note = self.note()
                w.apply_document(add_annotation(w.document, page.id, note))
                self.assertEqual(note_count(w.document.pages[0]), 1)
                self.assertEqual(w.thumbnails.item(0).data(NOTE_ROLE), 1)
                self.wait(lambda: note.id in w.preview.elements)
                w.preview.elements[note.id].setSelected(True)
                self.wait(lambda: w.context.has_controls())
                self.assertEqual([w.bar_layout.stretch(i) for i in range(5)], [0, 1, 0, 0, 0])
                w.undo()
                self.assertEqual(w.thumbnails.item(0).data(NOTE_ROLE), 0)
            finally:
                w.close()
                self.wait(lambda: w.cleaned)

    def test_ctrl_scroll_zooms_and_plain_scroll_does_not(self):
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QWheelEvent

        def wheel(w, delta, modifiers):
            point = QPointF(w.scroll.viewport().rect().center())
            event = QWheelEvent(point, w.scroll.viewport().mapToGlobal(point), QPoint(0, 0),
                                QPoint(0, delta), Qt.MouseButton.NoButton, modifiers,
                                Qt.ScrollPhase.NoScrollPhase, False)
            QApplication.sendEvent(w.scroll.viewport(), event)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "text.pdf"
            write_text_pdf(path)
            w = MainWindow()
            w.show()
            try:
                w.import_files([str(path)])
                self.wait(lambda: w.preview_key is not None and w.preview.isEnabled())
                self.assertEqual(w.zoom.currentText(), "Fit page")
                wheel(w, 120, Qt.KeyboardModifier.NoModifier)
                self.assertEqual(w.zoom.currentText(), "Fit page")
                wheel(w, 120, Qt.KeyboardModifier.ControlModifier)
                self.assertEqual(w.zoom.currentText(), "100%")
                wheel(w, 120, Qt.KeyboardModifier.ControlModifier)
                self.assertEqual(w.zoom.currentText(), "125%")
                wheel(w, -120, Qt.KeyboardModifier.ControlModifier)
                self.assertEqual(w.zoom.currentText(), "100%")
                for _ in range(3):  # Smooth trackpad deltas add up to one step.
                    wheel(w, 40, Qt.KeyboardModifier.ControlModifier)
                self.assertEqual(w.zoom.currentText(), "125%")
            finally:
                w.close()
                self.wait(lambda: w.cleaned)

    def test_system_opened_pdf_starts_with_the_import_pane_collapsed(self):
        w = MainWindow()
        w.show()
        try:
            self.assertFalse(w.source_panel.isHidden())
            w.collapse_sources()
            self.assertTrue(w.source_panel.isHidden())
            w.collapse_sources()
            self.assertTrue(w.source_panel.isHidden())
        finally:
            w.close()
            self.wait(lambda: w.cleaned)


if __name__ == "__main__":
    unittest.main()
