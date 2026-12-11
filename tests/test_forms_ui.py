import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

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
        from lmmt.ui.forms import ChoiceItem
        colour = self.widget("colour")
        self.assertIsInstance(colour, ChoiceItem)
        self.assertEqual(colour.label(), "Red")
        colour.choose("Green")
        self.wait(lambda: self.values().get("colour") == "Green")
        self.assertEqual(colour.label(), "Green")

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


class EditFieldsTests(FormFillingTests):
    """One switch moves every field between editing its layout and filling it in."""

    def test_pdf_fields_can_be_moved_renamed_deleted_and_filled_again(self):
        from lmmt.editing.elements import element_data
        from lmmt.editing.fields import field_element_id
        from lmmt.export.pdf import export_pdf
        from lmmt.rendering.forms import form_fields
        w, canvas = self.w, self.w.preview
        page_id = w.document.pages[0].id
        self.assertTrue(w.context.fields_toggle.isVisibleTo(w.context))
        self.assertFalse(w.context.fields_toggle.isChecked())
        w.context.fields_toggle.click()
        self.wait(lambda: w.fields_editable and canvas.virtual_fields)
        # Text, tick box and drop-down become boxes; the radio group stays fillable only.
        names = {f["name"] for f in canvas.virtual_fields.values()}
        self.assertEqual(names, {"name", "notes", "agree", "colour"})
        self.assertEqual([f["name"] for f, _ in canvas.form_layer.items], ["size", "size"])
        name_id = field_element_id(page_id, "name")
        canvas.elements[name_id].setSelected(True)
        self.wait(lambda: w.context.field_group.isVisibleTo(w.context))
        self.assertEqual(w.context.field_name.text(), "name")
        # Moving it takes it over as one undoable step, keeping its answer.
        canvas.nudge_selected(10, 0, 1)
        self.wait(lambda: name_id in {a.id for a in w.document.pages[0].annotations})
        element = next(a for a in w.document.pages[0].annotations if a.id == name_id)
        self.assertEqual(element_data(element)["value"], "Old")
        self.assertEqual(w.document.pages[0].hidden_fields, ("name",))
        self.assertTrue(canvas.elements[name_id].isSelected())
        w.context.field_name.setText("Full name")
        w.context.field_name.editingFinished.emit()
        self.wait(lambda: element_data(next(a for a in w.document.pages[0].annotations
                                            if a.id == name_id))["name"] == "Full name")
        # Delete removes a PDF field.
        agree_id = field_element_id(page_id, "agree")
        canvas.scene().clearSelection()
        canvas.elements[agree_id].setSelected(True)
        canvas.delete_selected()
        self.wait(lambda: "agree" in w.document.pages[0].hidden_fields)
        # Back to filling: the moved field is typed into like any other.
        w.context.fields_toggle.click()
        self.wait(lambda: not w.fields_editable and canvas.form_layer is not None)
        self.assertEqual(canvas.virtual_fields, {})
        self.assertNotIn(name_id, canvas.elements)
        moved = self.widget("element:" + name_id)
        self.assertEqual(moved.text(), "Old")
        moved.setText("Mats")
        moved.editingFinished.emit()
        self.wait(lambda: element_data(next(a for a in w.document.pages[0].annotations
                                            if a.id == name_id))["value"] == "Mats")
        out = Path(self.temp.name) / "edited.pdf"
        export_pdf(w.document, out)
        saved = {f["name"]: f for f in form_fields(out, 0)}
        self.assertNotIn("agree", saved)
        self.assertNotIn("name", saved)
        self.assertEqual(saved["Full name"]["value"], "Mats")
        self.assertAlmostEqual(saved["Full name"]["rect"][0],
                               next(f for f in form_fields(self.pdf, 0)
                                    if f["name"] == "name")["rect"][0]+10, places=3)
        self.assertEqual({"notes", "colour", "size"} <= set(saved), True)
        # Undo walks back the fill, the delete, the rename and the take-over.
        for _ in range(4):
            w.undo()
        self.wait(lambda: w.document.pages[0].hidden_fields == ()
                  and not w.document.pages[0].annotations)

    def test_done_editing_saves_choices_typed_without_enter(self):
        from lmmt.editing.elements import element_data
        w = self.w
        w.set_edit_mode("field")
        w.context.field_type.setCurrentIndex(w.context.field_type.findData("choice"))
        w.context.field_options.setText("Red, Green")  # No Enter, no focus change.
        w.context.fields_toggle.click()
        self.wait(lambda: not w.fields_editable)
        self.assertEqual(element_data(w.document.pages[0].annotations[-1])["options"],
                         ["Red", "Green"])

    def test_a_new_field_turns_editing_on_and_can_be_filled_before_saving(self):
        from lmmt.editing.elements import element_data
        w = self.w
        w.set_edit_mode("field")
        self.assertTrue(w.fields_editable)
        self.assertTrue(w.context.fields_toggle.isChecked())
        element = w.document.pages[0].annotations[-1]
        w.set_fields_editable(False)
        self.wait(lambda: w.preview.form_layer is not None
                  and any(f["name"] == "element:" + element.id for f, _ in w.preview.form_layer.items))
        box = self.widget("element:" + element.id)
        box.setText("Typed before saving")
        box.editingFinished.emit()
        self.wait(lambda: element_data(w.document.pages[0].annotations[-1]).get("value")
                  == "Typed before saving")


class AddFieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    wait = FormFillingTests.wait

    def setUp(self):
        from test_navigation_notes import write_text_pdf
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.pdf = self.root / "plain.pdf"
        write_text_pdf(self.pdf)
        self.w = MainWindow()
        self.w.resize(1100, 900)
        self.w.show()
        self.w.import_files([str(self.pdf)])
        self.wait(lambda: self.w.preview_key is not None and self.w.preview.isEnabled())

    def tearDown(self):
        self.w.close()
        self.wait(lambda: self.w.cleaned)
        self.temp.cleanup()

    def test_added_fields_become_real_fillable_fields_and_stay_editable(self):
        from pypdf import PdfReader
        from lmmt.editing.elements import element_data
        from lmmt.export.pdf import export_pdf
        from lmmt.rendering.forms import form_fields
        from lmmt.conversion.workspace import Workspace
        from lmmt.document import Document, restore_edits
        w = self.w
        w.set_edit_mode("field")
        w.set_edit_mode("field")
        fields = [a for a in w.document.pages[0].annotations if a.kind == "field"]
        self.assertEqual([element_data(a)["name"] for a in fields], ["Field 1", "Field 2"])
        self.assertTrue(w.context.field_group.isVisibleTo(w.context))
        # Make the second one a drop-down through the toolbar.
        w.context.field_type.setCurrentIndex(w.context.field_type.findData("choice"))
        w.context.field_options.setText("Yes, No, Maybe")
        w.context.field_options.editingFinished.emit()
        self.wait(lambda: element_data(w.document.pages[0].annotations[-1]).get("options")
                  == ["Yes", "No", "Maybe"])
        out = self.root / "with-fields.pdf"
        export_pdf(w.document, out)
        found = {f["name"]: f for f in form_fields(out, 0)}
        self.assertEqual(found["Field 1"]["kind"], "text")
        self.assertEqual(found["Field 2"]["kind"], "choice")
        self.assertEqual([o[0] for o in found["Field 2"]["options"]], ["Yes", "No", "Maybe"])
        self.assertIn("/Helv", PdfReader(out).trailer["/Root"]["/AcroForm"]["/DR"]["/Font"])
        # Reopened in LMPT!, empty added fields come back as movable elements.
        workspace = Workspace()
        try:
            source, count, sizes, edits = workspace.import_file(out, with_sizes=True)
            reopened = restore_edits(Document().add_source(source, count), source, edits)
            self.assertEqual(sorted(element_data(a)["name"] for a in reopened.pages[0].annotations),
                             ["Field 1", "Field 2"])
            self.assertEqual(form_fields(source.pdf_path, 0), ())
            # Not doubled when saved again.
            again = self.root / "again.pdf"
            export_pdf(reopened, again)
            self.assertEqual(len(form_fields(again, 0)), 2)
            self.assertEqual(len(PdfReader(again).trailer["/Root"]["/AcroForm"]["/Fields"]), 2)
            # Someone fills Field 1 in another app: it comes back as an element with the answer.
            from pypdf import PdfWriter
            from pypdf.generic import NameObject, TextStringObject
            filled = PdfWriter(clone_from=out)
            for ref in filled.pages[0]["/Annots"]:
                widget = ref.get_object()
                if widget.get("/T") == "Field 1":
                    widget[NameObject("/V")] = TextStringObject("Answer")
            answered = self.root / "answered.pdf"
            filled.write(answered)
            source, count, sizes, edits = workspace.import_file(answered, with_sizes=True)
            back = restore_edits(Document().add_source(source, count), source, edits)
            self.assertEqual({element_data(a)["name"]: element_data(a)["value"]
                              for a in back.pages[0].annotations},
                             {"Field 1": "Answer", "Field 2": ""})
            self.assertEqual(form_fields(source.pdf_path, 0), ())
            saved = self.root / "answered-again.pdf"
            export_pdf(back, saved)
            self.assertEqual({f["name"]: f["value"] for f in form_fields(saved, 0)}["Field 1"],
                             "Answer")
        finally:
            workspace.close()
