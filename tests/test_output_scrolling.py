import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject, DecodedStreamObject, NameObject
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest

from lmmt.document import Document, SourceReference
from lmmt.editing import add_annotation
from lmmt.editing.elements import make_element
from lmmt.editing.markup import ink_from_points
from lmmt.export.pdf import export_pdf, copy_pdf
from lmmt.export.compression import compress_pdf, PRESETS
from lmmt.export.printing import print_pdf, print_target, print_indices
from lmmt.rendering.pdfium import render_page
from lmmt.ui.window import MainWindow
from lmmt.ui.output import CompressionDialog


class OutputFixture(unittest.TestCase):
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
                self.fail("Worker did not finish")
            time.sleep(.01)
        self.app.processEvents()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source.pdf"
        # Noisy photo exercises genuine JPEG recompression.
        image = Image.effect_noise((1600,1200), 40).convert("RGB")
        image.save(self.source, "PDF", quality=98)
        image.close()
        writer = PdfWriter(clone_from=str(self.source))
        vector = DecodedStreamObject()
        vector.set_data(b"q 0 0 1 RG 6 w 100 200 m 700 300 l S Q")
        page = writer.pages[0]
        from pypdf.generic import ArrayObject
        page[NameObject("/Contents")] = ArrayObject([page.raw_get("/Contents"), writer._add_object(vector)])
        writer.write(self.source)
        writer.close()
        self.before = self.source.read_bytes()
        self.doc = Document().add_source(SourceReference(self.source,self.source),1)
        self.doc = add_annotation(self.doc, self.doc.pages[0].id,
            make_element("text",100,1000,700,80,0,text="Searchable output",font="Arial",size=28,
                         color="#123456",align="left",bold=True,italic=False))
        self.doc = add_annotation(self.doc, self.doc.pages[0].id,
            ink_from_points([(100,900),(300,800),(500,850)], "#ff0000", 8, .7))
        self.prepared = self.root / "prepared.pdf"
        export_pdf(self.doc,self.prepared)

    def tearDown(self):
        self.assertEqual(self.source.read_bytes(), self.before)
        self.temp.cleanup()

class OutputTests(OutputFixture):
    def test_compression_preserves_text_vectors_annotations_and_lossless_pixels(self):
        with render_page(self.prepared,0,600,600) as original:
            for preset in PRESETS:
                with self.subTest(preset=preset):
                    target = self.root / (preset+".pdf")
                    size = compress_pdf(self.prepared,target,preset)
                    self.assertLessEqual(size,self.prepared.stat().st_size)
                    reader = PdfReader(target)
                    page = reader.pages[0]
                    self.assertIn("Searchable output"," ".join(page.extract_text().split()))
                    self.assertEqual(page.get_contents().get_data(),PdfReader(self.prepared).pages[0].get_contents().get_data())
                    self.assertEqual(page["/Annots"][0].get_object()["/Subtype"],"/Ink")
                    self.assertIn(b" m",page["/Annots"][0].get_object()["/AP"]["/N"].get_data())
                    with render_page(target,0,600,600) as actual:
                        error = max(ImageStat.Stat(ImageChops.difference(original,actual)).mean)
                        self.assertLess(error, .01 if preset == "Lossless" else 8)
                    if preset != "Lossless":
                        self.assertLess(size,self.prepared.stat().st_size*.8)
        self.assertEqual(PdfReader(self.prepared).pages[0]["/Annots"][0].get_object()["/NM"],
                         PdfReader(self.root/"Maximum.pdf").pages[0]["/Annots"][0].get_object()["/NM"])

    def test_transparency_crop_rotation_and_protected_saves(self):
        from lmmt.editing.assets import image_snapshot
        alpha = self.root / "alpha.png"
        Image.new("RGBA",(900,600),(255,0,0,100)).save(alpha)
        encoded,_ = image_snapshot(alpha)
        doc = add_annotation(self.doc,self.doc.pages[0].id,
                             make_element("image",300,700,500,300,0,image_base64=encoded,opacity=.4))
        doc = doc.rotate(doc.pages[0].id,90)
        exported = self.root/"alpha.pdf"
        export_pdf(doc,exported)
        for preset in PRESETS:
            target = self.root/(preset+"-alpha.pdf")
            compress_pdf(exported,target,preset)
            page = PdfReader(target).pages[0]
            self.assertEqual(page.rotation,90)
            self.assertTrue(any(image.indirect_reference.get_object().get("/SMask") for image in page.images))
        with self.assertRaises(ValueError):
            copy_pdf(doc,exported,self.source)
        alias = self.root/"alias.pdf"
        try:
            os.link(self.source,alias)
        except OSError:
            pass
        else:
            with self.assertRaises(ValueError):
                copy_pdf(doc,exported,alias)
            with self.assertRaises(ValueError):
                compress_pdf(self.source,alias)

    def test_print_ranges_scaling_and_edited_output_on_pdf_printer(self):
        self.assertEqual(print_indices(5,2,4,True),[3,2,1])
        rect = QRectF(20,30,600,800)
        fit = print_target((200,300),rect,72)
        self.assertEqual(fit.center(),rect.center())
        self.assertAlmostEqual(fit.height(),800)
        actual = print_target((200,300),rect,144,"Actual size")
        self.assertEqual(actual.width(),400)
        custom = print_target((200,300),rect,144,"Custom",50)
        self.assertEqual(custom.width(),200)
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        output = self.root/"printed.pdf"
        printer.setOutputFileName(str(output))
        printer.setResolution(150)
        printer.setFullPage(True)
        print_pdf(self.prepared,printer)
        self.assertEqual(len(PdfReader(output).pages),1)
        with render_page(output,0,500,700) as bitmap:
            self.assertLess(ImageStat.Stat(bitmap).mean[0],250)
            self.assertTrue(any(r > g*1.3 and r > b*1.3 for r,g,b in (bitmap.getpixel((x,y)) for y in range(bitmap.height) for x in range(bitmap.width))))
        ranged = self.root/"range-source.pdf"
        writer = PdfWriter(clone_from=str(self.prepared))
        writer.add_blank_page(400,600)
        writer.write(ranged)
        writer.close()
        selected = self.root/"range-printed.pdf"
        printer.setOutputFileName(str(selected))
        printer.setFromTo(2,2)
        printer.setPrintRange(QPrinter.PrintRange.PageRange)
        print_pdf(ranged,printer)
        self.assertEqual(len(PdfReader(selected).pages),1)
        with render_page(selected,0,500,700) as bitmap:
            self.assertGreater(min(ImageStat.Stat(bitmap).mean),254)

    def test_compression_review_reports_sizes_and_waits_for_cancel(self):
        dialog = CompressionDialog(self.prepared)
        dialog.show()
        dialog.reject()  # Closing during a job defers cleanup until worker completion.
        self.wait(lambda: dialog.task is None)
        self.assertFalse(dialog.candidate.exists())
        dialog = CompressionDialog(self.prepared)
        dialog.show()
        self.wait(lambda: dialog.task is None)
        self.assertIn("Current PDF:",dialog.summary.text())
        self.assertIn("Reduction:",dialog.summary.text())
        dialog.presets.setCurrentText("Maximum")
        self.wait(lambda: dialog.task is None)
        self.assertTrue(dialog.candidate.exists())
        dialog.reject()
        self.assertFalse(dialog.candidate.exists())


class ScrollingTests(OutputFixture):
    def test_continuous_scroll_selection_lazy_canvas_zoom_and_layout(self):
        path = self.root/"many.pdf"
        writer = PdfWriter()
        for i in range(80):
            page = writer.add_blank_page(400 if i%2 else 600,600)
            if i == 30:
                page.cropbox = RectangleObject((20,30,350,550))
                page.rotate(90)
        writer.write(path)
        writer.close()
        w = MainWindow()
        w.show()
        try:
            w.import_files([str(path)])
            self.assertTrue(w.operation_label.isVisible())
            self.assertIn("Importing",w.operation_label.text())
            self.wait(lambda: w.completed == 1 and w.preview_key is not None)
            self.assertTrue(w.progress.isHidden())
            self.assertTrue(w.operation_label.isHidden())
            w.thumbnails.setCurrentRow(30)
            target = w.document.pages[30].id
            self.wait(lambda: w.preview_key and w.preview_key[0] == target)
            self.assertAlmostEqual(w.preview.width()/w.preview.height(),520/330,delta=.02)
            self.assertEqual(w.scroll.verticalScrollBar().value(),w.scroll.positions[30]-12)
            w.scroll.verticalScrollBar().setValue(w.scroll.positions[45]-12)
            self.wait(lambda: w.thumbnails.currentRow() == 45 and w.preview_key and w.preview_key[0] == w.document.pages[45].id)
            self.assertLess(len(w.scroll.canvases),8)
            self.assertLess(len(w.scroll.keys),8)
            w.zoom.setCurrentText("150%")
            self.wait(lambda: w.preview_key and w.preview_key[1] == "150%")
            self.assertEqual(w.thumbnails.currentRow(),45)
            self.assertEqual(w.preview.geometry.size,(400,600))
            self.assertEqual(w.preview.width(),600)
            # Reclicking the already-current thumbnail must still navigate.
            w.scroll.verticalScrollBar().setValue(w.scroll.positions[45]+100)
            self.app.processEvents()
            self.assertEqual(w.thumbnails.currentRow(),45)
            QTest.mouseClick(w.thumbnails.viewport(),Qt.MouseButton.LeftButton,
                             pos=w.thumbnails.visualItemRect(w.thumbnails.item(45)).center())
            self.assertEqual(w.scroll.verticalScrollBar().value(),w.scroll.positions[45]-12)
            self.assertEqual(w.rail.y(),w.splitter.y())
            self.assertEqual(w.rail.height(),w.splitter.height())
            self.assertGreaterEqual(w.statusBar().y(),w.centralWidget().y()+w.centralWidget().height())
            output = self.root/"saved.pdf"
            w.export_to(output)
            self.assertIn("Exporting",w.operation_label.text())
            self.wait(lambda: w.export_task is None)
            self.assertTrue(w.progress.isHidden())
            # Let deferred deletions run while the model is empty, then restore.
            w.sources.setCurrentRow(0)
            w.remove_source_items()
            self.app.processEvents()
            w._tick()
            self.assertFalse(w.document.pages)
            self.assertIs(w.preview,w.empty_preview)
            w.undo()
            self.wait(lambda:w.preview_key is not None)
        finally:
            w.close()
            self.wait(lambda:w.cleaned)

    def test_two_visible_pages_keep_edits_selection_and_history_independent(self):
        from lmmt.document.organisation import duplicate_pages
        w = MainWindow()
        w.show()
        try:
            w.import_files([str(self.prepared)])
            self.wait(lambda:w.preview_key is not None)
            w.apply_document(duplicate_pages(w.document,[w.document.pages[0].id]))
            w.zoom.setCurrentText("50%")
            # The imported photo is large; fit a small blank pair for simultaneous visibility.
            small = self.root/"small.pdf"
            writer = PdfWriter()
            writer.add_blank_page(200,300)
            writer.add_blank_page(200,300)
            writer.write(small)
            writer.close()
            w.import_files([str(small)])
            self.wait(lambda:w.completed == 2)
            w.thumbnails.setCurrentRow(2)
            self.wait(lambda:all(p.id in w.scroll.keys for p in w.document.pages[2:]))
            second = w.document.pages[3]
            canvas = w.scroll.canvases[second.id]
            canvas.activated.emit()
            self.assertIs(w.preview,canvas)
            self.assertEqual(w.thumbnails.currentRow(),3)
            annotation = ink_from_points([(20,100),(70,140),(100,110)],"#123456",2,.5)
            w.add_markup(second.id,annotation)
            self.assertIn(annotation.id,canvas.elements)
            self.assertFalse(w.document.pages[2].annotations)
            keys = dict(w.scroll.keys)
            w.undo()
            self.assertFalse(w.document.pages[3].annotations)
            w.redo()
            self.assertEqual(w.document.pages[3].annotations,(annotation,))
            self.assertEqual(w.scroll.keys,keys)  # Overlay edits reuse every base raster.
        finally:
            w.close()
            self.wait(lambda:w.cleaned)

    def test_async_compressed_save_reviews_sizes_and_cleans_candidates(self):
        w = MainWindow()
        w.show()
        output = self.root/"reviewed-save.pdf"
        try:
            w.import_files([str(self.prepared)])
            self.wait(lambda:w.preview_key is not None)
            before = set(w.workspace.path.iterdir())
            def review(dialog):
                self.wait(lambda:dialog.task is None)
                self.assertIn("Compressed PDF:",dialog.summary.text())
                dialog.destination = output
                return QDialog.DialogCode.Accepted
            with patch("lmmt.ui.output.CompressionDialog.exec",review):
                w.compress_pdf()
                self.wait(lambda:w.export_task is None and output.exists())
            self.assertEqual(len(PdfReader(output).pages),1)
            self.assertIn("Searchable output"," ".join(PdfReader(output).pages[0].extract_text().split()))
            self.assertEqual(set(w.workspace.path.iterdir()),before)
            self.assertTrue(w.progress.isHidden())
        finally:
            w.close()
            self.wait(lambda:w.cleaned)

    def test_closing_workspace_waits_for_compression_dialog_worker(self):
        w = MainWindow()
        w.show()
        try:
            w.import_files([str(self.prepared)])
            self.wait(lambda:w.preview_key is not None)
            def close_during_review(dialog):
                self.assertIsNotNone(dialog.task)
                w.close()
                self.assertTrue(w.workspace.path.exists())
                self.wait(lambda:dialog.task is None)
                return QDialog.DialogCode.Rejected
            with patch("lmmt.ui.output.CompressionDialog.exec",close_during_review):
                w.compress_pdf()
                self.wait(lambda:w.cleaned)
            self.assertFalse(w.workspace.path.exists())
        finally:
            w.close()
            self.wait(lambda:w.cleaned)

    def test_async_print_prepares_annotations_and_cleans_temporary_pdf(self):
        w = MainWindow()
        w.show()
        try:
            w.import_files([str(self.prepared)])
            self.wait(lambda:w.preview_key is not None)
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(str(self.root/"async-print.pdf"))
            printer.setResolution(150)
            printer.setFullPage(True)
            before = set(w.workspace.path.iterdir())
            w._prepare_output("print",(printer,"Fit page",100))
            self.wait(lambda:w.export_task is None)
            self.assertTrue((self.root/"async-print.pdf").exists())
            self.assertEqual(set(w.workspace.path.iterdir()),before)
            self.assertTrue(w.progress.isHidden())
            self.assertIn("Print job sent",w.statusBar().currentMessage())
        finally:
            w.close()
            self.wait(lambda:w.cleaned)

    def test_native_print_dialog_is_enabled_and_cancel_does_not_export(self):
        w = MainWindow()
        w.show()
        try:
            w.import_files([str(self.source)])
            self.wait(lambda:w.preview_key is not None)
            with patch("lmmt.ui.output.PrintOptions.exec",return_value=QDialog.DialogCode.Accepted), patch("PySide6.QtPrintSupport.QPrintDialog.exec",return_value=QDialog.DialogCode.Rejected) as native:
                w.rail_actions["print"].trigger()
                native.assert_called_once()
                self.assertIsNone(w.export_task)
        finally:
            w.close()
            self.wait(lambda:w.cleaned)
