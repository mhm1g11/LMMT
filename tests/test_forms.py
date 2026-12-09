import tempfile
import unittest
from pathlib import Path

from form_fixtures import write_form_pdf
from lmmt.document import Document, FormValue, SourceReference
from lmmt.rendering.forms import form_fields


class FormModelTests(unittest.TestCase):
    def test_values_are_immutable_snapshots_and_round_trip(self):
        source = SourceReference("/tmp/a.pdf", "/tmp/a.pdf")
        doc = Document().add_source(source, 1)
        filled = doc.set_form_value(source.id, "name", "Mats")
        self.assertEqual(doc.form_values, ())
        self.assertEqual(filled.form_values_for(source.id), {"name": "Mats"})
        again = filled.set_form_value(source.id, "name", "Anna")
        self.assertEqual(again.form_values_for(source.id), {"name": "Anna"})
        self.assertEqual(Document.from_dict(again.to_dict()), again)
        with self.assertRaises(KeyError):
            doc.set_form_value("missing", "name", "x")
        # Older saved documents without form values still load.
        data = doc.to_dict()
        del data["form_values"]
        self.assertEqual(Document.from_dict(data), doc)


class FormReadWriteTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.pdf = write_form_pdf(self.root / "form.pdf")

    def tearDown(self):
        self.folder.cleanup()

    def test_fields_are_read_with_kinds_values_and_states(self):
        fields = {f["name"]: f for f in form_fields(self.pdf, 0)}
        self.assertEqual(fields["name"]["kind"], "text")
        self.assertEqual(fields["name"]["value"], "Old")
        self.assertTrue(fields["notes"]["multiline"])
        self.assertEqual((fields["agree"]["kind"], fields["agree"]["on"]), ("check", "/Yes"))
        self.assertEqual(fields["colour"]["options"], (("Red", "Red"), ("Green", "Green")))
        radios = [f for f in form_fields(self.pdf, 0) if f["name"] == "size"]
        self.assertEqual([r["on"] for r in radios], ["/S", "/L"])
        self.assertEqual(fields["name"]["rect"], (72, 700, 300, 720))
        self.assertEqual(form_fields(self.pdf, 5), ())
        self.assertEqual(form_fields(self.root / "missing.pdf", 0), ())

    def test_export_keeps_the_form_fillable_and_writes_values(self):
        from pypdf import PdfReader
        from lmmt.export.pdf import export_pdf
        source = SourceReference(self.pdf, self.pdf)
        doc = Document().add_source(source, 1)
        for name, value in (("name", "Mats Marquardt"), ("agree", "/Yes"),
                            ("colour", "Green"), ("size", "/L"), ("notes", "Line one")):
            doc = doc.set_form_value(source.id, name, value)
        out = self.root / "filled.pdf"
        export_pdf(doc, out)
        reader = PdfReader(out)
        values = {k: v.get("/V") for k, v in reader.get_fields().items()}
        self.assertEqual(values["name"], "Mats Marquardt")
        self.assertEqual(values["agree"], "/Yes")
        self.assertEqual(values["colour"], "Green")
        self.assertEqual(values["size"], "/L")
        states = {}
        for ref in reader.pages[0]["/Annots"]:
            w = ref.get_object()
            states[(str(w.get("/T") or w["/Parent"].get_object()["/T"]), str(w["/Rect"][0]))] = w.get("/AS")
        self.assertEqual(states[("agree", "72")], "/Yes")
        self.assertEqual(states[("size", "72")], "/Off")
        self.assertEqual(states[("size", "102")], "/L")
        # The filled copy still has fillable fields; the source is untouched.
        self.assertEqual({f["name"] for f in form_fields(out, 0)} >= {"name", "agree"}, True)
        self.assertEqual(PdfReader(self.pdf).get_fields()["name"]["/V"], "Old")
        # The written text is visible in the new appearance.
        name = next(r.get_object() for r in reader.pages[0]["/Annots"]
                    if r.get_object().get("/T") == "name")
        self.assertIn(b"Mats Marquardt", name["/AP"]["/N"].get_object().get_data())

    def test_annotations_by_reference_and_shared_pictures(self):
        from pypdf import PdfReader
        from lmmt.export.pdf import export_pdf
        pdf = write_form_pdf(self.root / "word.pdf", indirect=True)
        self.assertEqual(len(form_fields(pdf, 0)), 6)
        source = SourceReference(pdf, pdf)
        doc = Document().add_source(source, 1)
        doc = doc.set_form_value(source.id, "name", "First").set_form_value(source.id, "notes", "Second")
        out = self.root / "out.pdf"
        export_pdf(doc, out)
        pictures = {}
        for ref in PdfReader(out).pages[0]["/Annots"]:
            widget = ref.get_object()
            if widget.get("/T") in ("name", "notes"):
                pictures[widget["/T"]] = widget["/AP"]["/N"].get_object().get_data()
        self.assertIn(b"First", pictures["name"])
        self.assertNotIn(b"Second", pictures["name"])
        self.assertIn(b"Second", pictures["notes"])

    def test_export_without_forms_adds_no_acroform(self):
        from pypdf import PdfReader, PdfWriter
        from lmmt.export.pdf import export_pdf
        plain = self.root / "plain.pdf"
        writer = PdfWriter(); writer.add_blank_page(100, 100); writer.write(plain)
        source = SourceReference(plain, plain)
        out = self.root / "out.pdf"
        export_pdf(Document().add_source(source, 1), out)
        self.assertNotIn("/AcroForm", PdfReader(out).trailer["/Root"])


if __name__ == "__main__":
    unittest.main()
