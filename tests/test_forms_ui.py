import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit

from form_fixtures import write_form_pdf
from lmmt.ui.forms import TickItem
from lmmt.ui.window import MainWindow


class FormFillingTests(unittest.TestCase):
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
        self.pdf = write_form_pdf(Path(self.temp.name) / "form.pdf")
        self.w = MainWindow()
        self.w.resize(1100, 900)
        self.w.show()
        self.w.import_files([str(self.pdf)])
        self.wait(lambda: self.w.preview_key is not None and self.w.preview.isEnabled()
                  and self.w.preview.form_layer is not None)

    def tearDown(self):
        self.w.close()
        self.wait(lambda: self.w.cleaned)
        self.temp.cleanup()

    def widget(self, name):
        return next(item for field, item in self.w.preview.form_layer.items if field["name"] == name)

    def values(self):
        source = self.w.document.sources[0].id
        return self.w.document.form_values_for(source)

    def click(self, item):
        view = self.w.preview
        point = view.mapFromScene(item.mapToScene(item.boundingRect().center()))
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.app.processEvents()

    def test_fields_show_the_pdf_values_and_typing_is_recorded_with_undo(self):
        name = self.widget("name")
        self.assertIsInstance(name, QLineEdit)
        self.assertEqual(name.text(), "Old")
        proxy = name.graphicsProxyWidget()
        self.click(proxy)
        name.selectAll()
        QTest.keyClicks(self.w.preview.viewport(), "Mats")
        # The window refreshes visible pages many times a second: typing must survive it.
        deadline = time.monotonic()+.5
        while time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertEqual(name.text(), "Mats")
        QTest.keyClick(self.w.preview.viewport(), Qt.Key.Key_Return)
        self.wait(lambda: self.values().get("name") == "Mats")
        self.w.undo()
        self.wait(lambda: name.text() == "Old")
        self.assertEqual(self.values(), {})

    def test_tick_box_radio_and_choice(self):
        agree = self.widget("agree")
        self.assertIsInstance(agree, TickItem)
        self.click(agree)
        self.wait(lambda: self.values().get("agree") == "/Yes")
        self.assertTrue(agree.checked())
        self.click(agree)
        self.wait(lambda: self.values().get("agree") == "/Off")
        radios = [item for field, item in self.w.preview.form_layer.items if field["name"] == "size"]
        self.click(radios[1])
        self.wait(lambda: self.values().get("size") == "/L")
        self.assertEqual([r.checked() for r in radios], [False, True])
        colour = self.widget("colour")
        self.assertIsInstance(colour, QComboBox)
        self.assertEqual(colour.currentText(), "Red")
        colour.activated.emit(1)
        self.wait(lambda: self.values().get("colour") == "Green")

    def test_filled_values_reach_the_saved_pdf(self):
        from pypdf import PdfReader
        from lmmt.export.pdf import export_pdf
        self.click(self.widget("agree"))
        self.wait(lambda: self.values().get("agree") == "/Yes")
        out = Path(self.temp.name) / "out.pdf"
        export_pdf(self.w.document, out)
        self.assertEqual(PdfReader(out).get_fields()["agree"]["/V"], "/Yes")


if __name__ == "__main__":
    unittest.main()
