import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject, RectangleObject
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lmmt.document import Document, SourceReference
from lmmt.document.organisation import duplicate_pages, move_pages, rotate_pages
from lmmt.editing import add_annotation
from lmmt.editing.elements import element_data, update_element
from lmmt.editing.markup import (
    highlight_from_quads, selected_text_quads, ink_from_points,
    local_to_pdf, simplify_points, smooth_commands,
)
from lmmt.editing.composite import composite_image
from lmmt.history import History
from lmmt.export.pdf import export_pdf
from lmmt.rendering.pdfium import source_text, render_page, page_geometry
from lmmt.ui.window import MainWindow


def source_fixture(path, rotation=0):
    writer = PdfWriter()
    page = writer.add_blank_page(width=400, height=500)
    page.cropbox = RectangleObject((30,40,370,460))
    page.rotate(rotation)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }))})})
    stream = DecodedStreamObject()
    stream.set_data(b"0.2 0.3 0.7 rg 50 150 180 100 re f\n"
                    b"0 0 0 rg BT /F1 16 Tf 50 400 Td (Alpha bravo charlie) Tj "
                    b"0 -26 Td (Second text line) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)
    writer.close()
    return Document().add_source(SourceReference(path,path),1)


def center(character):
    l,b,r,t = character[2]
    return (l+r)/2, (b+t)/2


class MarkupModelTests(unittest.TestCase):
    def test_selects_actual_character_range_and_multiple_lines_in_both_directions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"source.pdf"
            source_fixture(path)
            characters = source_text(path,0)
            first = next(i for i,c in enumerate(characters) if c[1] == "A")
            quads, text = selected_text_quads(characters, center(characters[first]),
                                             center(characters[first+4]))
            self.assertEqual(text,"Alpha")
            self.assertEqual(len(quads),1)
            q2,t2 = selected_text_quads(characters,center(characters[first+4]), center(characters[first]))
            self.assertEqual((q2,t2),(quads,text))
            quads,text = selected_text_quads(characters,center(characters[0]),center(characters[-1]))
            self.assertEqual(len(quads),2)
            self.assertIn("Second text line",text)
            self.assertEqual(selected_text_quads(characters,(330,80),(350,100)),([], ""))
            self.assertIs(source_text(path,0),characters)

    def test_stroke_simplification_smoothing_and_annotation_roundtrip(self):
        points = [(0,0),(.1,.05),(10,10),(20,0),(30,12)]
        simplified = simplify_points(points)
        self.assertEqual(simplified[0],points[0])
        self.assertEqual(simplified[-1],points[-1])
        self.assertLess(len(simplified),len(points))
        commands = smooth_commands(simplified)
        self.assertTrue(any(c[0] == "C" for c in commands))
        self.assertEqual(commands[-1][-2:], simplified[-1])
        ink = ink_from_points(points,stroke_width=3,opacity=.6)
        data = element_data(ink)
        for actual, expected in zip(data["points"],simplified):
            self.assertAlmostEqual(local_to_pdf(data,*actual)[0],expected[0])
            self.assertAlmostEqual(local_to_pdf(data,*actual)[1],expected[1])
        highlight = highlight_from_quads([[10,80,40,80,10,60,40,60]],mode="text",text="word")
        doc = Document().add_source(SourceReference("a.pdf","a.pdf"),2)
        page_id = doc.pages[0].id
        history = History(doc)
        for element in (ink,highlight):
            doc = add_annotation(doc,page_id,element)
            history.apply(doc)
        changed = rotate_pages(move_pages(doc,[page_id],2),[page_id],90)
        history.apply(changed)
        restored = Document.from_dict(json.loads(json.dumps(changed.to_dict())))
        self.assertEqual(restored.pages[-1].id,page_id)
        self.assertEqual(restored.pages[-1].annotations,(ink,highlight))
        self.assertEqual(history.undo(),doc)
        self.assertEqual(history.undo().pages[0].annotations,(ink,))
        self.assertEqual(history.redo(),doc)

    def test_text_order_and_boxes_are_independent_of_source_rotation(self):
        with tempfile.TemporaryDirectory() as directory:
            reference=None
            for rotation in (0,90,180,270):
                path=Path(directory)/f"{rotation}.pdf"
                source_fixture(path,rotation)
                before=path.read_bytes()
                chars=source_text(path,0)
                self.assertTrue("".join(c[1] for c in chars).startswith("Alpha bravo charlie"))
                if reference is None:
                    reference=chars
                self.assertEqual(chars,reference)
                self.assertEqual(path.read_bytes(),before)

    def test_width_change_retains_absolute_points_and_expands_stroke_bounds(self):
        ink=ink_from_points([(50,70),(80,120),(110,60)],stroke_width=2)
        doc=Document().add_source(SourceReference("a.pdf","a.pdf"),1)
        doc=add_annotation(doc,doc.pages[0].id,ink)
        original=element_data(ink)
        absolute=[local_to_pdf(original,*p) for p in original["points"]]
        changed=update_element(doc,doc.pages[0].id,ink.id,stroke_width=20)
        data=element_data(changed.pages[0].annotations[0])
        self.assertEqual([local_to_pdf(data,*p) for p in data["points"]],absolute)
        self.assertAlmostEqual(data["width"]-original["width"],18)
        self.assertAlmostEqual(data["height"]-original["height"],18)

    def test_invalid_markup_is_rejected(self):
        from dataclasses import replace
        for element, changes in (
            (ink_from_points([(1,2),(4,5)]),dict(stroke_width=0)),
            (ink_from_points([(1,2),(4,5)]),dict(points=[[float("nan"),3],[2,4]])),
            (highlight_from_quads([[1,4,3,4,1,2,3,2]]),dict(quads=[[1,2]])),
        ):
            data=element_data(element)
            data.update(changes)
            with self.assertRaises(ValueError):
                element_data(replace(element,payload_json=json.dumps(data)))


class MarkupExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_native_annotations_match_preview_on_cropped_rotated_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for intrinsic in (0,90,180,270):
                for extra in (0,90):
                    path=root/f"{intrinsic}-{extra}.pdf"
                    doc=source_fixture(path,intrinsic)
                    before=path.read_bytes()
                    chars=source_text(path,0)
                    quads,text=selected_text_quads(chars,center(chars[0]),center(chars[10]))
                    elements = (
                        highlight_from_quads(quads,text=text),
                        highlight_from_quads([[70,230,200,230,70,170,200,170]],
                                             color="#33ff66",opacity=.45,mode="rectangle"),
                        ink_from_points([(70,100),(95,135),(120,80),(180,140)],
                                        color="#2244cc",stroke_width=6,opacity=.6),
                    )
                    for annotation in elements:
                        doc=add_annotation(doc,doc.pages[0].id,annotation)
                    doc=rotate_pages(doc,[doc.pages[0].id],extra)
                    output=root/"out.pdf"
                    export_pdf(doc,output)
                    reader=PdfReader(output)
                    self.assertGreaterEqual(reader.pdf_header, "%PDF-1.4")
                    native=[a.get_object() for a in reader.pages[0]["/Annots"]]
                    self.assertEqual([a["/Subtype"] for a in native],["/Highlight","/Highlight","/Ink"])
                    self.assertEqual([a["/NM"] for a in native],[a.id for a in elements])
                    self.assertIn(b" c", native[2]["/AP"]["/N"].get_data())
                    self.assertNotIn("/XObject",native[2]["/AP"]["/N"]["/Resources"])
                    self.assertIn("Alpha bravo charlie",reader.pages[0].extract_text())
                    geometry=page_geometry(path,0,extra)
                    base=render_page(path,0,680,840,extra)
                    image=QImage(base.tobytes(),base.width,base.height,base.width*3,QImage.Format.Format_RGB888).copy()
                    expected=composite_image(image,geometry,doc.pages[0].annotations)
                    expected=expected.convertToFormat(QImage.Format.Format_RGB888)
                    expected_pil=Image.frombytes("RGB",(expected.width(),expected.height()),
                                                bytes(expected.bits()),"raw","RGB",expected.bytesPerLine())
                    actual=render_page(output,0,680,840)
                    difference=ImageStat.Stat(ImageChops.difference(expected_pil,actual)).mean
                    self.assertLess(max(difference),1.2,(intrinsic,extra,difference))
                    px,py=geometry.to_view(120,200)
                    pixel=(round(px*actual.width/geometry.size[0]),round(py*actual.height/geometry.size[1]))
                    error=max(abs(a-b) for a,b in zip(actual.getpixel(pixel),expected_pil.getpixel(pixel)))
                    self.assertLessEqual(error,3,(intrinsic,extra,actual.getpixel(pixel),expected_pil.getpixel(pixel)))
                    self.assertEqual(path.read_bytes(),before)
                    base.close()
                    actual.close()

    def test_duplicates_have_independent_native_annotation_arrays(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            doc=source_fixture(root/"source.pdf")
            element=ink_from_points([(60,300),(100,330),(180,310)],opacity=.8)
            doc=add_annotation(doc,doc.pages[0].id,element)
            doc=duplicate_pages(doc,[doc.pages[0].id])
            doc=update_element(doc,doc.pages[1].id,element.id,color="#ff0000")
            export_pdf(doc,root/"out.pdf")
            pages=PdfReader(root/"out.pdf").pages
            self.assertEqual([len(p["/Annots"]) for p in pages],[1,1])
            self.assertNotEqual(pages[0]["/Annots"][0].get_object()["/C"],
                                pages[1]["/Annots"][0].get_object()["/C"])


class MarkupInterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def wait(self,condition):
        deadline=time.monotonic()+10
        while not condition():
            self.app.processEvents()
            if time.monotonic()>deadline:
                self.fail("Background work did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"source.pdf"
        source_fixture(self.path,90)
        self.w=MainWindow()
        self.w.show()
        self.w.import_files([str(self.path)])
        self.wait(lambda:self.w.preview_key is not None and self.w.preview.isEnabled())

    def tearDown(self):
        self.w.close()
        self.wait(lambda:self.w.cleaned)
        self.temp.cleanup()

    def viewport_point(self,pdf_point):
        return self.w.preview.mapFromScene(*self.w.preview.geometry.to_view(*pdf_point))

    def drag(self,points):
        canvas=self.w.preview
        mapped=[self.viewport_point(p) for p in points]
        QTest.mousePress(canvas.viewport(),Qt.MouseButton.LeftButton,pos=mapped[0])
        for point in mapped[1:]:
            QTest.mouseMove(canvas.viewport(),point,delay=5)
        QTest.mouseRelease(canvas.viewport(),Qt.MouseButton.LeftButton,pos=mapped[-1])
        self.app.processEvents()

    def test_text_highlight_settings_one_history_entry_selection_and_delete(self):
        w=self.w
        chars=w.preview.text_map
        self.assertTrue(chars)
        alpha = next(i for i,c in enumerate(chars) if c[1] == "A")
        chars = chars[alpha:]
        w.set_edit_mode("highlight")
        self.assertTrue(w.context.highlight_group.isVisible())
        settings=w.context.markup_controls["highlight"]
        settings["opacity"].setValue(55)
        with patch("lmmt.ui.context.QColorDialog.getColor",return_value=QColor("#ffcc22")):
            settings["colour"].click()
        undo_count=len(w.history._undo)
        self.drag([center(chars[0]),center(chars[4]),center(chars[10])])
        self.assertEqual(len(w.history._undo),undo_count+1)
        highlight=w.document.pages[0].annotations[0]
        self.assertEqual(highlight.kind,"highlight")
        self.assertEqual(element_data(highlight)["opacity"],.55)
        self.assertIn("Alpha",element_data(highlight)["text"])
        self.assertEqual(w.edit_mode,"highlight")
        QTest.keyClick(w.preview,Qt.Key.Key_Escape)
        self.assertEqual(w.edit_mode,"select")
        QTest.mouseClick(w.preview.viewport(),Qt.MouseButton.LeftButton,
                         pos=self.viewport_point(center(chars[2])))
        self.assertEqual(w.preview.selected_element_id(),highlight.id)
        self.assertTrue(w.context.highlight_group.isVisible())
        settings["opacity"].setValue(30)
        self.assertEqual(element_data(w.document.pages[0].annotations[0])["opacity"],.3)
        w.preview.setFocus()
        QTest.keyClick(w.preview,Qt.Key.Key_Delete)
        self.assertFalse(w.document.pages[0].annotations)
        w.undo()
        self.assertEqual(w.document.pages[0].annotations[0].id,highlight.id)

    def test_ink_gesture_is_smooth_cancelable_and_stays_attached_after_rotation(self):
        w=self.w
        w.set_edit_mode("draw")
        self.assertTrue(w.context.drawing_group.isVisible())
        controls=w.context.markup_controls["draw"]
        controls["width"].setValue(4.5)
        controls["opacity"].setValue(65)
        before=len(w.history._undo)
        self.drag([(70,250),(80,260),(100,240),(130,270),(160,250)])
        self.assertEqual(len(w.history._undo),before+1)
        ink=w.document.pages[0].annotations[0]
        self.assertEqual(element_data(ink)["stroke_width"],4.5)
        self.assertTrue(any(c[0]=="C" for c in smooth_commands(element_data(ink)["points"])))
        w.undo()
        self.assertFalse(w.document.pages[0].annotations)
        w.redo()
        self.assertEqual(w.document.pages[0].annotations,(ink,))
        # Escape cancels a partial gesture without creating a history entry.
        point=self.viewport_point((100,200))
        QTest.mousePress(w.preview.viewport(),Qt.MouseButton.LeftButton,pos=point)
        QTest.mouseMove(w.preview.viewport(),point+QPoint(10,10))
        QTest.keyClick(w.preview,Qt.Key.Key_Escape)
        QTest.mouseRelease(w.preview.viewport(),Qt.MouseButton.LeftButton,pos=point+QPoint(10,10))
        self.assertEqual(w.document.pages[0].annotations,(ink,))
        w.rotate_selected_pages()
        self.assertEqual(w.document.pages[0].annotations,(ink,))

    def test_scanned_page_requires_explicit_rectangular_highlight(self):
        path=Path(self.temp.name)/"scan.pdf"
        Image.new("RGB",(120,160),"white").save(path,"PDF")
        self.w.import_files([str(path)])
        self.wait(lambda:self.w.completed==2)
        self.w.thumbnails.setCurrentRow(1)
        self.wait(lambda:self.w.preview.page_id==self.w.document.pages[1].id and self.w.preview.isEnabled())
        self.assertFalse(self.w.preview.text_map)
        self.w.set_edit_mode("highlight")
        before=len(self.w.history._undo)
        self.drag([(10,60),(30,30)])
        self.assertFalse(self.w.document.pages[1].annotations)
        self.assertEqual(len(self.w.history._undo),before)
        mode=self.w.context.markup_controls["highlight"]["mode"]
        mode.setCurrentIndex(mode.findData("rectangle"))
        self.drag([(10,60),(30,30)])
        annotation=self.w.document.pages[1].annotations[0]
        self.assertEqual(element_data(annotation)["mode"],"rectangle")
        self.assertEqual(len(element_data(annotation)["quads"]),1)


if __name__=="__main__":
    unittest.main()
