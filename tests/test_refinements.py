import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import json,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pypdf import PdfWriter
from PySide6.QtCore import QRectF,Qt
from PySide6.QtGui import QFontDatabase,QColor
from PySide6.QtWidgets import QApplication,QDialog,QDoubleSpinBox,QFontComboBox
from lmmt.branding import ACCENT
from lmmt.conversion.workspace import Workspace
from lmmt.conversion.errors import UnsupportedFormatError,ConversionError
from lmmt.editing.geometry import insertion_size
from lmmt.editing.elements import element_data
from lmmt.ui.window import MainWindow
from lmmt.ui.canvas import TextDialog
from lmmt.ui.values import ValueSlider


class RefinementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        font=Path("C:/Windows/Fonts/arial.ttf")
        if font.exists():QFontDatabase.addApplicationFont(str(font))

    def wait(self,condition):
        deadline=time.monotonic()+15
        while not condition():
            self.app.processEvents()
            if time.monotonic()>deadline:self.fail("Background task timed out")
            time.sleep(.01)
        self.app.processEvents()

    def test_insertion_dimensions_remain_positive_for_empty_and_sliver_views(self):
        for available in ((0,0),(-1,20),(200,0),(1e-10,1e-10),(300,400)):
            width,height=insertion_size(180,60,*available)
            self.assertGreaterEqual(min(width,height),1)
            self.assertAlmostEqual(width/height,3)
        with self.assertRaises(ValueError):insertion_size(0,20,200,200)
        with self.assertRaises(ValueError):insertion_size(180,60,float("nan"),20)

    def test_modal_text_insertion_and_empty_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"source.pdf"
            writer=PdfWriter();writer.add_blank_page(400,600);writer.write(path);writer.close()
            w=MainWindow();w.show()
            try:
                self.assertTrue(w.scroll.empty_logo.isVisible())
                self.assertEqual(w.scroll.empty_logo.geometry(),w.scroll.viewport().rect())
                self.assertFalse(w.context._text_built)
                self.assertFalse(w.findChildren(QFontComboBox))
                self.assertFalse(w.statusBar().currentMessage())
                w.import_files([str(path)])
                self.wait(lambda:w.preview_key is not None)
                self.assertFalse(w.scroll.empty_logo.isVisible())
                original_rect=w._visible_page_rect()
                values=dict(text="Black text",font="Arial",size=12,color="#000000",align="left",bold=False,italic=False)
                # Reproduce the modal-dialog race: visible geometry disappears at confirmation.
                def confirm(dialog):
                    w._visible_page_rect=lambda:QRectF()
                    return QDialog.DialogCode.Accepted
                with patch("lmmt.ui.window.TextDialog.exec",confirm),patch("lmmt.ui.window.TextDialog.properties",return_value=values):
                    w.set_edit_mode("text")
                data=element_data(w.document.pages[0].annotations[0])
                self.assertGreater(data["width"],0)
                self.assertGreater(data["height"],0)
                self.assertEqual(data["color"],"#000000")
                self.assertEqual(w.preview.selected_element_id(),w.document.pages[0].annotations[0].id)
                self.assertTrue(w.context._text_built)
                self.assertIsInstance(w.context.size,ValueSlider)
                self.assertFalse(w.context.size.findChildren(QDoubleSpinBox))
                w.context.size.setValue(18)
                self.assertEqual(element_data(w.document.pages[0].annotations[0])["size"],18)
                self.assertGreaterEqual(w.zoom.width(),120)
                dialog=TextDialog(values,w)
                self.assertEqual(dialog.properties()["color"],"#000000")
                self.assertEqual(dialog.text.textColor().name(),"#000000")
                dialog.close()
                w._visible_page_rect=lambda:original_rect
                w.delete_selected_pages()
                self.wait(lambda:w.scroll.empty_logo.isVisible())
            finally:
                w.close();self.wait(lambda:w.cleaned)

    def test_slider_has_single_display_and_commits_on_release(self):
        slider=ValueSlider(0,100,40,"%",tooltip="Opacity")
        changes=[];slider.valueChanged.connect(changes.append)
        slider.slider.setSliderDown(True)
        slider.slider.setSliderPosition(700)
        slider.slider.setSliderPosition(800)
        self.assertEqual(changes,[])
        slider.slider.setSliderDown(False)
        self.assertEqual(changes,[80])
        self.assertEqual(slider.display.text(),"80%")
        slider.close()

    def test_size_slider_has_an_everyday_range_without_clamping(self):
        slider=ValueSlider(6,72,12," pt",tooltip="Font size")
        slider.slider.setSliderDown(True)
        slider.slider.setSliderPosition(234)
        slider.slider.setSliderDown(False)
        self.assertEqual(slider.value(),23)
        slider.setValue(200)
        self.assertEqual((slider.value(),slider.slider.maximum()),(200,2000))
        slider.setValue(12.5)
        self.assertEqual((slider.value(),slider.slider.maximum()),(12.5,720))
        slider.close()

    def test_accent_is_sampled_from_logo(self):
        with Image.open(Path(__file__).parents[1]/"src/lmmt/ui/assets/logo-master.png") as image:
            rgb=image.getpixel((round(image.width*.12),image.height//2))[:3]
        self.assertEqual(QColor(*rgb).name(),ACCENT)

    def test_import_error_categories_and_partial_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);unknown=root/"archive.xyz";unknown.write_bytes(b"data")
            office=root/"bad.docx";office.write_bytes(b"bad")
            workspace=Workspace()
            try:
                with self.assertRaisesRegex(UnsupportedFormatError,"Unsupported format: .xyz"):
                    workspace.import_file(unknown)
                def fail(source,target):
                    target.write_bytes(b"partial")
                    raise RuntimeError("Microsoft Office: access denied; LibreOffice: unavailable")
                with patch("lmmt.conversion.workspace.convert_to_pdf",side_effect=fail):
                    with self.assertRaisesRegex(ConversionError,"access denied"):
                        workspace.import_file(office)
                self.assertEqual(list(workspace.path.iterdir()),[])
                self.assertEqual(office.read_bytes(),b"bad")
            finally:workspace.close()

    def test_failed_rows_distinguish_unsupported_and_show_backend_details(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            unknown=root/"sample.xyz";unknown.write_bytes(b"data")
            office=root/"sample.docx";office.write_bytes(b"bad")
            w=MainWindow();w.show()
            try:
                with patch("lmmt.conversion.workspace.convert_to_pdf",side_effect=RuntimeError("Microsoft Office: denied; LibreOffice: missing")):
                    w.import_files([str(unknown),str(office)])
                    self.wait(lambda:w.completed==2)
                self.assertIn("Unsupported format",w.sources.item(0).text())
                self.assertIn("Failed",w.sources.item(1).text())
                self.assertEqual(w.failed,2)
                self.assertTrue(w.scroll.empty_logo.isVisible())
                detail=[]
                def inspect(dialog):
                    detail.append(dialog.detailedText())
                    return 0
                with patch("lmmt.ui.window.QMessageBox.exec",inspect):
                    w._show_import_error(w.sources.item(1))
                self.assertIn("Microsoft Office: denied",detail[0])
                self.assertIn("LibreOffice: missing",detail[0])
            finally:
                w.close();self.wait(lambda:w.cleaned)

    def test_excel_virtual_printer_keeps_localised_connector_and_port(self):
        from lmmt.conversion.legacy import _excel_printer_candidates
        devices={"Physical":"Ne01:","Microsoft Print to PDF":"Ne04:","Microsoft XPS Document Writer":"Ne03:"}
        self.assertEqual(_excel_printer_candidates(devices,"Physical auf Ne01:"),
                         ["Microsoft Print to PDF auf Ne04:","Microsoft XPS Document Writer auf Ne03:"])
        self.assertEqual(_excel_printer_candidates({},""),[])

    def test_startup_defers_document_engines(self):
        code="""import sys,json
from PySide6.QtWidgets import QApplication
from lmmt.ui.window import MainWindow
app=QApplication([]);w=MainWindow();w.show();app.processEvents()
print(json.dumps([name for name in ('pypdf','pypdfium2','PIL.Image','pythoncom') if name in sys.modules]))
assert not w.context._text_built
w.workspace.close();w.cleaned=True;w.close()
"""
        result=subprocess.run([sys.executable,"-c",code],env=dict(os.environ,QT_QPA_PLATFORM="offscreen"),capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout),[])
