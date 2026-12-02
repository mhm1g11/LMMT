import base64
import io
import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject, DecodedStreamObject, NameObject
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QFontDatabase, QImage
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtTest import QTest

from lmmt.document import Document, SourceReference
from lmmt.document.organisation import duplicate_pages, move_pages, rotate_pages
from lmmt.editing import add_annotation
from lmmt.editing.elements import make_element, element_data, update_element, delete_element
from lmmt.editing.geometry import PageGeometry
from lmmt.editing.assets import image_snapshot, SignatureStore
from lmmt.history import History
from lmmt.export.pdf import export_pdf
from lmmt.rendering.pdfium import render_page, page_geometry
from lmmt.editing.composite import composite_image
from lmmt.ui.canvas import PageCanvas, TextDialog


def text(x=30, y=250, **kwargs):
    return make_element("text", x, y, 100, 50, **dict(
        text="Hello PDF", font="DejaVu Sans", size=14, color="#b02030", align="left", **kwargs))


def fixture(path, rotation=0):
    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=400)
    page.cropbox = RectangleObject((20, 40, 320, 240))
    page.rotate(rotation)
    stream = DecodedStreamObject()
    stream.set_data(b"0.9 0.9 0.5 rg 20 40 300 300 re f")
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)
    writer.close()
    return Document().add_source(SourceReference(path, path), 1)


class GeometryTests(unittest.TestCase):
    def test_corner_mapping_and_roundtrip_for_offset_crop_all_rotations(self):
        expected = {0: ((0, 0), (200, 100)), 90: ((100, 0), (0, 200)),
                    180: ((200, 100), (0, 0)), 270: ((0, 200), (100, 0))}
        for rotation in expected:
            geometry = PageGeometry(20, -40, 220, 60, rotation)
            self.assertEqual(geometry.to_view(20, 60), expected[rotation][0])
            self.assertEqual(geometry.to_view(220, -40), expected[rotation][1])
            for point in ((20, -40), (220, 60), (75.25, 16.125)):
                mapped = geometry.to_view(*point)
                for scale in (.25, 1, 2.5):
                    screen = tuple(v * scale for v in mapped)
                    restored = geometry.to_pdf(*(v / scale for v in screen))
                    self.assertAlmostEqual(restored[0], point[0])
                    self.assertAlmostEqual(restored[1], point[1])
            a, b, c, d, tx, ty = geometry.scene_matrix()
            self.assertEqual((a*20+c*-60+tx, b*20+d*-60+ty), geometry.to_view(20, 60))


class ElementPersistenceTests(unittest.TestCase):
    def test_roundtrip_organisation_and_undo_preserve_page_and_element_identity(self):
        doc = Document().add_source(SourceReference("a.pdf", "a.pdf"), 2)
        page_id = doc.pages[0].id
        element = text()
        doc = add_annotation(doc, page_id, element)
        changed = update_element(doc, page_id, element.id, text="Revised", x=44.5, width=123)
        history = History(doc)
        history.apply(changed)
        duplicated = duplicate_pages(changed, [page_id])
        moved = move_pages(duplicated, [page_id], len(duplicated.pages))
        moved = rotate_pages(moved, [page_id], 90)
        history.apply(moved)
        restored = Document.from_dict(json.loads(json.dumps(moved.to_dict())))
        self.assertEqual(restored, moved)
        self.assertEqual(restored.pages[-1].id, page_id)
        self.assertEqual(restored.pages[-1].annotations[0].id, element.id)
        self.assertEqual(element_data(restored.pages[-1].annotations[0])["text"], "Revised")
        self.assertEqual(history.undo(), changed)
        self.assertEqual(history.undo(), doc)
        history.apply(delete_element(doc, page_id, element.id))
        self.assertEqual(history.current.pages[0].annotations, ())
        self.assertEqual(history.undo(), doc)

    def test_assets_snapshot_transparency_and_local_signature_dedup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "signature.png"
            Image.new("RGBA", (30, 20), (10, 20, 30, 90)).save(path)
            encoded, size = image_snapshot(path)
            self.assertEqual(size, (30, 20))
            self.assertEqual(Image.open(io.BytesIO(base64.b64decode(encoded))).getpixel((0, 0)),
                             (10, 20, 30, 90))
            store = SignatureStore(Path(directory) / "library")
            stored = store.add(path)
            self.assertEqual(store.add(path), stored)
            path.unlink()
            self.assertEqual(store.list(), [stored])
            self.assertEqual(image_snapshot(stored)[0], encoded)
            doc = Document().add_source(SourceReference("a.pdf", "a.pdf"), 1)
            element = make_element("signature", 10, 20, 30, 20, image_base64=encoded)
            doc = add_annotation(doc, doc.pages[0].id, element)
            restored = Document.from_dict(json.loads(json.dumps(doc.to_dict())))
            self.assertEqual(element_data(restored.pages[0].annotations[0])["image_base64"], encoded)

    def test_invalid_geometry_and_schema_are_rejected(self):
        for changes in (dict(width=0), dict(x=float("nan")), dict(size=0),
                        dict(align="invalid"), dict(color="red"), dict(version=99)):
            annotation = text()
            data = element_data(annotation)
            data.update(changes)
            with self.assertRaises(ValueError):
                element_data(replace(annotation, payload_json=json.dumps(data)))


class QtEditingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        # Windows offscreen Qt does not enumerate installed system fonts.
        font = Path("C:/Windows/Fonts/segoeui.ttf")
        if font.exists():
            QFontDatabase.addApplicationFont(str(font))

    def test_export_matches_overlay_for_crop_rotation_and_transparency(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            asset = root / "alpha.png"
            image = Image.new("RGBA", (40, 20), (240, 10, 20, 128))
            image.putpixel((0, 0), (0, 0, 0, 0))
            image.save(asset)
            encoded, _ = image_snapshot(asset)
            for intrinsic in (0, 90, 180, 270):
                for additional in (0, 90):
                    source = root / f"source-{intrinsic}-{additional}.pdf"
                    doc = fixture(source, intrinsic)
                    page_id = doc.pages[0].id
                    rotation = (intrinsic + additional) % 360
                    geometry = page_geometry(source, 0, additional)
                    self.assertEqual(geometry.rotation, rotation)
                    x, y = geometry.to_pdf(50, 70)
                    element = make_element("image", x, y, 80, 40, rotation, image_base64=encoded)
                    doc = add_annotation(doc, page_id, element)
                    doc = rotate_pages(doc, [page_id], additional)
                    output = root / "out.pdf"
                    before = source.read_bytes()
                    export_pdf(doc, output)
                    base = render_page(source, 0, 600, 600, additional)
                    qimage = QImage(base.tobytes(), base.width, base.height,
                                    base.width*3, QImage.Format.Format_RGB888).copy()
                    expected = composite_image(qimage, geometry, doc.pages[0].annotations)
                    expected = expected.convertToFormat(QImage.Format.Format_RGB888)
                    expected_pil = Image.frombytes("RGB", (expected.width(), expected.height()),
                                                  bytes(expected.bits()), "raw", "RGB", expected.bytesPerLine())
                    actual = render_page(output, 0, 600, 600)
                    difference = ImageStat.Stat(ImageChops.difference(expected_pil, actual)).mean
                    self.assertLess(max(difference), 1.5, (intrinsic, additional, difference))
                    self.assertEqual(source.read_bytes(), before)
                    # Original vector operators still exist beneath the overlay.
                    self.assertIn(b"300 300 re", PdfReader(output).pages[0].get_contents().get_data())
                    base.close()
                    actual.close()

    def test_export_embeds_text_as_searchable_vector_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            doc = fixture(root / "source.pdf", 90)
            annotation = text(y=200)
            doc = add_annotation(doc, doc.pages[0].id, annotation)
            output = root / "text.pdf"
            export_pdf(doc, output)
            reader = PdfReader(output)
            self.assertIn("Hello PDF", " ".join(reader.pages[0].extract_text().split()))
            self.assertTrue(reader.pages[0]["/Resources"]["/Font"])
            geometry = page_geometry(root / "source.pdf", 0)
            base = render_page(root / "source.pdf", 0, 600, 600)
            qimage = QImage(base.tobytes(), base.width, base.height,
                           base.width*3, QImage.Format.Format_RGB888).copy()
            expected = composite_image(qimage, geometry, doc.pages[0].annotations)
            expected = expected.convertToFormat(QImage.Format.Format_RGB888)
            expected_pil = Image.frombytes("RGB", (expected.width(), expected.height()),
                                          bytes(expected.bits()), "raw", "RGB", expected.bytesPerLine())
            actual = render_page(output, 0, 600, 600)
            self.assertLess(max(ImageStat.Stat(ImageChops.difference(expected_pil, actual)).mean), 1.5)
            base.close()
            actual.close()

    def test_canvas_insert_move_resize_edit_and_delete_events(self):
        canvas = PageCanvas()
        geometry = PageGeometry(20, 40, 320, 340, 90)
        doc = Document().add_source(SourceReference("a.pdf", "a.pdf"), 1)
        annotation = text(x=80, y=250)
        doc = add_annotation(doc, doc.pages[0].id, annotation)
        image = QImage(600, 600, QImage.Format.Format_RGB888)
        image.fill(Qt.GlobalColor.white)
        canvas.set_page(image, geometry, doc.pages[0])
        canvas.show()
        self.app.processEvents()
        inserts, changes, deletes = [], [], []
        canvas.insert_requested.connect(lambda *args: inserts.append(args))
        canvas.changed.connect(lambda *args: changes.append(args))
        canvas.delete_requested.connect(lambda *args: deletes.append(args))
        canvas.mode = "text"
        point = canvas.mapFromScene(50, 70)
        QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(inserts[0][0], doc.pages[0].id)
        self.assertEqual(inserts[0][1:], geometry.to_pdf(50, 70))
        canvas.mode = "select"
        item = canvas.elements[annotation.id]
        point = canvas.mapFromScene(item.mapToScene(15, 15))
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseMove(canvas.viewport(), point + QPoint(30, 20), delay=20)
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=point + QPoint(30, 20))
        self.app.processEvents()
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0][:2], (doc.pages[0].id, annotation.id))
        self.assertNotEqual(changes[0][2]["x"], element_data(annotation)["x"])
        item.setSelected(True)
        before_width = item.data["width"]
        handle = item.handle_rect().center()
        point = canvas.mapFromScene(item.mapToScene(handle))
        target = canvas.mapFromScene(item.mapToScene(handle.x()+30, handle.y()+15))
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseMove(canvas.viewport(), target, delay=20)
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=target)
        self.app.processEvents()
        self.assertGreater(item.data["width"], before_width)
        self.assertEqual(len(changes), 2)
        with patch("lmmt.ui.canvas.TextDialog") as dialog:
            dialog.return_value.exec.return_value = QDialog.DialogCode.Accepted
            dialog.return_value.properties.return_value = {"text": "Updated"}
            canvas.edit_text(doc.pages[0].id, annotation.id, item.data)
        self.assertEqual(changes[-1][2], {"text": "Updated"})
        # Replacing the base bitmap for a zoom change preserves selected overlay identity.
        canvas.set_page(image, geometry, doc.pages[0])
        self.assertEqual(canvas.selected_element_id(), annotation.id)
        QTest.keyClick(canvas, Qt.Key.Key_Delete)
        self.assertEqual(deletes, [(doc.pages[0].id, annotation.id)])
        canvas.close()

    def test_text_properties_dialog_and_proportional_image_resize(self):
        data = element_data(text())
        dialog = TextDialog(data)
        dialog.text.setPlainText("Edited text")
        dialog.size_box.setValue(19.5)
        dialog.alignment.setCurrentText("right")
        dialog.color = "#123456"
        props = dialog.properties()
        self.assertEqual((props["text"], props["size"], props["align"], props["color"]),
                         ("Edited text", 19.5, "right", "#123456"))
        dialog.close()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.png"
            Image.new("RGBA", (60, 20), (10, 20, 30, 128)).save(path)
            encoded, _ = image_snapshot(path)
        doc = Document().add_source(SourceReference("a.pdf", "a.pdf"), 1)
        element = make_element("image", 50, 250, 90, 30, image_base64=encoded)
        doc = add_annotation(doc, doc.pages[0].id, element)
        canvas = PageCanvas()
        bitmap = QImage(600, 600, QImage.Format.Format_RGB888)
        bitmap.fill(Qt.GlobalColor.white)
        canvas.set_page(bitmap, PageGeometry(0, 0, 300, 300), doc.pages[0])
        canvas.show()
        self.app.processEvents()
        item = canvas.elements[element.id]
        item.setSelected(True)
        point = canvas.mapFromScene(item.mapToScene(item.handle_rect().center()))
        target = point + QPoint(40, 50)
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseMove(canvas.viewport(), target, delay=20)
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=target)
        self.app.processEvents()
        self.assertGreater(item.data["width"], 90)
        self.assertAlmostEqual(item.data["width"]/item.data["height"], 3)
        canvas.close()


if __name__ == "__main__":
    unittest.main()
