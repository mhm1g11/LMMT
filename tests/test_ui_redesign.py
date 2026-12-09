import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from pypdf import PdfWriter, PdfReader
from pypdf.generic import RectangleObject
from PySide6.QtCore import Qt, QPoint, QSize
from PySide6.QtGui import QImage, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from lmmt.document import Document, SourceReference
from lmmt.editing import add_annotation
from lmmt.editing.elements import element_data, make_element
from lmmt.editing.geometry import PageGeometry, centred_anchor, rotated_about_center
from lmmt.editing.assets import image_snapshot
from lmmt.editing.composite import composite_image
from lmmt.export.pdf import export_pdf
from lmmt.rendering.pdfium import render_page, page_geometry
from lmmt.ui.canvas import PageCanvas
from lmmt.ui.window import MainWindow


class RedesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        font = Path("C:/Windows/Fonts/arial.ttf")
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))

    def wait(self, condition):
        deadline = time.monotonic()+10
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Background work did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / ("a-very-long-filename-" * 5 + ".pdf")
        writer = PdfWriter()
        page = writer.add_blank_page(width=400, height=600)
        page.cropbox = RectangleObject((20, 40, 380, 560))
        page.rotate(90)
        writer.add_blank_page(width=400, height=600)
        writer.write(self.path)
        writer.close()
        self.image = self.root / "image.png"
        Image.new("RGBA", (90, 30), (200, 30, 50, 180)).save(self.image)
        self.w = MainWindow()
        self.w.show()
        self.w.import_files([str(self.path)])
        self.wait(lambda: self.w.preview_key is not None and self.w.preview.isEnabled())

    def tearDown(self):
        self.w.close()
        self.wait(lambda: self.w.cleaned)
        self.temp.cleanup()

    def assert_centered(self, element, expected):
        data = element_data(element)
        anchor_x, anchor_y = centred_anchor(0, 0, data["width"], data["height"], data["angle"])
        center = (data["x"]-anchor_x, data["y"]-anchor_y)
        actual = self.w.preview.geometry.to_view(*center)
        self.assertAlmostEqual(actual[0], expected.x(), delta=1)
        self.assertAlmostEqual(actual[1], expected.y(), delta=1)

    def test_icon_order_collapsible_sources_and_compact_thumbnails(self):
        w = self.w
        self.assertEqual(list(w.rail_actions),
                         ["import", "text", "note", "image", "signature", "highlight", "draw", "stamp",
                          "undo", "redo", "print", "save", "compress", "protect"])
        for action in w.rail_actions.values():
            self.assertFalse(action.icon().isNull())
            self.assertTrue(action.toolTip())
        for key in ("print", "compress"):
            self.assertTrue(w.rail_actions[key].isEnabled())
        self.assertTrue(w.rail_actions["highlight"].isEnabled())
        self.assertTrue(w.rail_actions["draw"].isEnabled())
        before = w.document
        w.rail_actions["import"].trigger()
        self.app.processEvents()
        self.assertTrue(w.source_panel.isHidden())
        self.assertFalse(w.rail_actions["import"].isChecked())
        self.assertTrue(w.rail.isVisible())
        w.rail_actions["import"].trigger()
        self.app.processEvents()
        self.assertFalse(w.source_panel.isHidden())
        self.assertEqual(w.document, before)
        self.assertTrue(130 <= w.thumbnails.width() <= 150)
        self.assertEqual(w.sources.textElideMode(), Qt.TextElideMode.ElideMiddle)
        self.assertIn(self.path.name, w.sources.item(0).toolTip())
        self.assertEqual(w.sources.horizontalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.assertEqual(w.thumbnails.horizontalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.assertEqual(w.font().families()[:2], ["Helvetica", "Arial"])
        self.assertIn("Drag & drop files or click here to import", w.drop_zone.text())
        with patch("lmmt.ui.window.QFileDialog.getOpenFileNames", return_value=([], "")) as chooser:
            QTest.mouseClick(w.drop_zone, Qt.MouseButton.LeftButton)
            chooser.assert_called_once()

    def test_image_and_signature_insert_immediately_at_visible_center_after_zoom(self):
        w = self.w
        w.zoom.setCurrentText("200%")
        self.wait(lambda: w.preview_key and w.preview_key[1] == "200%" and w.preview.isEnabled())
        w.scroll.horizontalScrollBar().setValue(100)
        w.scroll.verticalScrollBar().setValue(50)
        self.app.processEvents()
        expected = w._visible_page_rect().center()
        with patch("lmmt.ui.window.QFileDialog.getOpenFileName", return_value=(str(self.image), "")):
            w.set_edit_mode("image")
        self.assertEqual(len(w.document.pages[0].annotations), 1)
        element = w.document.pages[0].annotations[0]
        self.assert_centered(element, expected)
        self.assertEqual(w.preview.selected_element_id(), element.id)
        self.assertEqual(w.edit_mode, "select")
        self.assertEqual(w.preview.mode, "select")
        self.assertTrue(w.context.image_group.isVisible())
        self.assertFalse(w.context.text_group.isVisible())
        with patch("lmmt.ui.window.SignatureDialog") as dialog:
            dialog.return_value.exec.return_value = QDialog.DialogCode.Accepted
            dialog.return_value.path = self.image
            dialog.return_value.original_path = None
            w.set_edit_mode("signature")
        self.assertEqual(len(w.document.pages[0].annotations), 2)
        signature = w.document.pages[0].annotations[-1]
        self.assertEqual(signature.kind, "signature")
        self.assert_centered(signature, expected)
        self.assertEqual(w.preview.selected_element_id(), signature.id)

    def test_text_context_styles_history_and_cancel(self):
        w = self.w
        expected = w._visible_page_rect().center()
        properties = dict(text="Immediate text", font="Arial", size=18,
                          color="#123456", align="center", bold=False, italic=False)
        with patch("lmmt.ui.window.TextDialog") as dialog:
            dialog.return_value.exec.return_value = QDialog.DialogCode.Accepted
            dialog.return_value.properties.return_value = properties
            w.set_edit_mode("text")
        element = w.document.pages[0].annotations[0]
        self.assert_centered(element, expected)
        self.assertEqual(w.preview.selected_element_id(), element.id)
        self.assertTrue(w.context.text_group.isVisible())
        self.assertFalse(w.context.image_group.isVisible())
        w.context.bold.click()
        self.assertTrue(element_data(w.document.pages[0].annotations[0])["bold"])
        w.context.italic.click()
        self.assertTrue(element_data(w.document.pages[0].annotations[0])["italic"])
        w.undo()
        self.assertFalse(element_data(w.document.pages[0].annotations[0])["italic"])
        w.redo()
        self.assertTrue(element_data(w.document.pages[0].annotations[0])["italic"])
        before = w.document
        with patch("lmmt.ui.window.TextDialog") as dialog:
            dialog.return_value.exec.return_value = QDialog.DialogCode.Rejected
            w.set_edit_mode("text")
        self.assertEqual(w.document, before)
        self.assertEqual(w.edit_mode, "select")

    def test_image_context_opacity_rotation_and_focus_sensitive_delete(self):
        w = self.w
        with patch("lmmt.ui.window.QFileDialog.getOpenFileName", return_value=(str(self.image), "")):
            w.set_edit_mode("image")
        element = w.document.pages[0].annotations[0]
        before = element_data(element)
        w.context.opacity.setValue(45)
        w.context.rotation.setValue(35)
        after = element_data(w.document.pages[0].annotations[0])
        self.assertEqual(after["opacity"], .45)
        self.assertAlmostEqual(after["angle"], w.preview.geometry.rotation-35)
        self.assertAlmostEqual(after["x"], rotated_about_center(before, after["angle"])["x"])
        # Delete in the preview removes only the overlay.
        w.preview.setFocus()
        QTest.keyClick(w.preview, Qt.Key.Key_Delete)
        self.assertEqual(len(w.document.pages), 2)
        self.assertFalse(w.document.pages[0].annotations)
        w.undo()
        self.assertTrue(w.document.pages[0].annotations)
        # Delete in a spinbox edits the control, not the document.
        w.preview.elements[element.id].setSelected(True)
        self.assertTrue(w.context.opacity.isVisible())
        w.context.opacity.setFocus()
        self.app.processEvents()
        self.assertTrue(w.context.opacity.hasFocus() or w.context.opacity.slider.hasFocus())
        before = w.document
        QTest.keyClick(w.context.opacity, Qt.Key.Key_Delete)
        self.assertEqual(w.document, before)
        # Delete in thumbnails removes only the selected page, then source focus removes a source.
        w.thumbnails.setCurrentRow(0)
        w.thumbnails.setFocus()
        QTest.keyClick(w.thumbnails, Qt.Key.Key_Delete)
        self.assertEqual(len(w.document.pages), 1)
        w.undo()
        w.sources.setCurrentRow(0)
        w.sources.setFocus()
        QTest.keyClick(w.sources, Qt.Key.Key_Delete)
        self.assertEqual(len(w.document.pages), 0)
        w.undo()
        self.assertEqual(len(w.document.pages), 2)

    def test_scrolled_thumbnails_render_only_near_visible_rows(self):
        path = self.root / "many.pdf"
        writer = PdfWriter()
        for _ in range(32):
            writer.add_blank_page(width=200, height=300)
        writer.write(path)
        writer.close()
        self.w.import_files([str(path)])
        self.wait(lambda: self.w.completed == 2)
        self.w.thumbnails.setCurrentRow(25)
        self.app.processEvents()
        target = self.w.document.pages[25].id
        self.wait(lambda: target in self.w.thumbnail_ids)
        self.assertIn(25, self.w._visible_rows())
        self.assertLess(len(self.w.thumbnail_ids), 15)

    def test_high_dpi_canvas_preserves_logical_coordinates(self):
        canvas = PageCanvas()
        bitmap = QImage(800, 600, QImage.Format.Format_RGB888)
        bitmap.setDevicePixelRatio(2)
        bitmap.fill(Qt.GlobalColor.white)
        doc = Document().add_source(SourceReference("a.pdf", "a.pdf"), 1)
        geometry = PageGeometry(0, 0, 400, 300)
        canvas.set_page(bitmap, geometry, doc.pages[0])
        self.assertEqual(canvas.size(), QSize(400, 300))
        point = canvas.mapFromScene(200, 150)
        self.assertEqual(point, QPoint(200, 150))
        canvas.close()

    def test_new_style_fields_match_export_and_keep_text_searchable(self):
        w = self.w
        encoded, _ = image_snapshot(self.image)
        page_id = w.document.pages[0].id
        image = make_element("image", 80, 400, 100, 40, 35,
                             image_base64=encoded, opacity=.35)
        text = make_element("text", 50, 200, 250, 90, 0, text="Bold italic PDF",
                            font="Arial", size=20, color="#234567", align="center",
                            bold=True, italic=True)
        doc = add_annotation(add_annotation(w.document, page_id, image), page_id, text)
        output = self.root / "styles.pdf"
        export_pdf(doc, output)
        self.assertIn("Bold italic PDF", " ".join(PdfReader(output).pages[0].extract_text().split()))
        base = render_page(self.path, 0, 780, 780)
        qimage = QImage(base.tobytes(), base.width, base.height,
                        base.width*3, QImage.Format.Format_RGB888).copy()
        expected = composite_image(qimage, page_geometry(self.path, 0), doc.pages[0].annotations)
        expected = expected.convertToFormat(QImage.Format.Format_RGB888)
        pil = Image.frombytes("RGB", (expected.width(), expected.height()),
                               bytes(expected.bits()), "raw", "RGB", expected.bytesPerLine())
        actual = render_page(output, 0, 780, 780)
        self.assertLess(max(ImageStat.Stat(ImageChops.difference(pil, actual)).mean), 1.5)
        base.close()
        actual.close()


if __name__ == "__main__":
    unittest.main()
