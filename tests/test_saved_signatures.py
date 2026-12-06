import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pypdf import PdfWriter
from PySide6.QtCore import QPointF, Qt, QEvent
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from lmmt.editing.assets import SignatureStore, data_location, INDEX_NAME
from lmmt.ui.signatures import SignatureDialog, SignaturePad


def png_bytes(size=(40, 20), colour=(10, 20, 30, 200)):
    output = io.BytesIO()
    Image.new("RGBA", size, colour).save(output, "PNG")
    return output.getvalue()


class SignatureStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = SignatureStore(self.root / "library")

    def test_default_location_uses_qt_generic_data_location(self):
        from PySide6.QtCore import QStandardPaths
        expected = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
        self.assertEqual(data_location(), Path(expected))
        with patch("lmmt.editing.assets.data_location", return_value=self.root / "data"), \
                patch.dict(os.environ, {"LOCALAPPDATA": str(self.root / "old"), "HOME": str(self.root / "home"),
                                        "USERPROFILE": str(self.root / "home")}):
            store = SignatureStore()
        self.assertEqual(store.root, self.root / "data" / "LMPT" / "signatures")
        self.assertIn(self.root / "old" / "LMPT" / "signatures", store.legacy_roots)
        self.assertIn(self.root / "data" / "LMMT" / "signatures", store.legacy_roots)
        self.assertIn(self.root / "home" / "LMPT" / "signatures", store.legacy_roots)
        self.assertNotIn(store.root, store.legacy_roots)

    def test_named_entries_persist_across_instances(self):
        first = self.store.add_png(png_bytes(), "Mats full")
        image = self.root / "initials.jpg"
        Image.new("RGB", (30, 30), (0, 0, 120)).save(image)
        second = self.store.add(image, "  Initials  ")
        reopened = SignatureStore(self.root / "library")
        entries = reopened.entries()
        self.assertEqual([e.name for e in entries], ["Initials", "Mats full"])
        self.assertEqual({e.path for e in entries}, {first, second})
        self.assertFalse(any(e.legacy for e in entries))
        with Image.open(second) as stored:
            self.assertEqual((stored.mode, stored.size), ("RGBA", (30, 30)))
        image.unlink()
        self.assertTrue(second.exists())  # stored copy is independent of the source file

    def test_default_names_duplicates_and_validation(self):
        self.assertEqual(self.store.default_name(), "Signature 1")
        a = self.store.add_png(png_bytes(colour=(1, 1, 1, 255)))
        self.assertEqual(self.store.get(a.name).name, "Signature 1")
        self.assertEqual(self.store.default_name(), "Signature 2")
        # Identical images are stored once and keep their name unless a new one is given.
        self.assertEqual(self.store.add_png(png_bytes(colour=(1, 1, 1, 255))), a)
        self.assertEqual(len(self.store.entries()), 1)
        self.assertEqual(self.store.get(a.name).name, "Signature 1")
        for bad in ("", "   ", "x" * 81):
            with self.assertRaises(ValueError):
                self.store.add_png(png_bytes(colour=(2, 2, 2, 255)), bad)
        with self.assertRaises(ValueError):
            self.store.add_png(png_bytes(colour=(2, 2, 2, 255)), "signature 1")  # case-insensitive
        with self.assertRaises(ValueError):
            self.store.add_png(b"not an image", "Broken")
        with self.assertRaises(ValueError):
            self.store.add(self.root / "file.gif", "Gif")
        self.assertEqual(len(self.store.entries()), 1)

    def test_rename_and_delete(self):
        a = self.store.add_png(png_bytes(colour=(1, 1, 1, 255)), "First")
        b = self.store.add_png(png_bytes(colour=(2, 2, 2, 255)), "Second")
        self.store.rename(a.name, "Formal")
        self.assertEqual(SignatureStore(self.store.root).get(a.name).name, "Formal")
        with self.assertRaises(ValueError):
            self.store.rename(a.name, "SECOND")
        self.store.rename(a.name, "formal")  # changing only the case of its own name is allowed
        with self.assertRaises(KeyError):
            self.store.rename("missing.png", "x")
        self.store.delete(b.name)
        self.assertFalse(b.exists())
        self.assertEqual([e.name for e in self.store.entries()], ["formal"])
        index = json.loads((self.store.root / INDEX_NAME).read_text("utf-8"))
        self.assertNotIn(b.name, index["names"])
        self.assertEqual([p.name for p in self.store.root.iterdir() if p.name.startswith(".tmp")], [])

    def test_corrupt_index_falls_back_to_default_names(self):
        a = self.store.add_png(png_bytes(), "Kept")
        (self.store.root / INDEX_NAME).write_text("{not json", "utf-8")
        self.assertEqual([(e.id, e.name) for e in self.store.entries()], [(a.name, "Signature 1")])
        self.store.rename(a.name, "Again")
        self.assertEqual(self.store.get(a.name).name, "Again")

    def test_legacy_libraries_are_read_only(self):
        old_root = self.root / "LMMT" / "signatures"
        old_root.mkdir(parents=True)
        old = old_root / "0123456789abcdef0123.png"
        old.write_bytes(png_bytes(colour=(5, 5, 5, 255)))
        before = old.read_bytes()
        store = SignatureStore(self.root / "new")
        store.legacy_roots = (old_root,)
        [entry] = store.entries()
        self.assertTrue(entry.legacy)
        self.assertEqual(entry.path, old)
        renamed = store.rename(entry.id, "From LMMT")
        self.assertFalse(renamed.legacy)
        self.assertEqual(renamed.path, store.root / old.name)
        self.assertEqual([e.name for e in store.entries()], ["From LMMT"])
        store.delete(entry.id)
        self.assertEqual(store.entries(), [])
        self.assertTrue(old.exists())
        self.assertEqual(old.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in old_root.iterdir()), [old.name])
        # Saving the same image again un-hides it.
        store.add_png(old.read_bytes(), "Back")
        self.assertEqual([e.name for e in store.entries()], ["Back"])


class SignatureUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = SignatureStore(self.root / "library")

    def drawn_pad(self):
        pad = SignaturePad()
        pad.add_stroke([QPointF(10, 40), QPointF(60, 10), QPointF(120, 50)])
        pad.add_stroke([QPointF(140, 30)])
        return pad

    def test_pad_mouse_strokes_export_transparent_cropped_png(self):
        pad = SignaturePad()
        pad.resize(420, 160)
        self.assertTrue(pad.is_empty())
        with self.assertRaises(ValueError):
            pad.png_bytes()
        for kind, x, buttons in ((QEvent.Type.MouseButtonPress, 20, Qt.MouseButton.LeftButton),
                                 (QEvent.Type.MouseMove, 120, Qt.MouseButton.LeftButton),
                                 (QEvent.Type.MouseButtonRelease, 120, Qt.MouseButton.NoButton)):
            event = QMouseEvent(kind, QPointF(x, 50), QPointF(x, 50), Qt.MouseButton.LeftButton,
                                buttons, Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(pad, event)
        self.assertFalse(pad.is_empty())
        with Image.open(io.BytesIO(pad.png_bytes())) as image:
            self.assertEqual(image.mode, "RGBA")
            self.assertEqual(image.getpixel((0, 0))[3], 0)
            # Cropped to the 100 px stroke plus pen margin, rendered at 3x.
            self.assertLess(abs(image.width - 106 * 3), 6)
            self.assertLess(image.height, 10 * 3)
            self.assertGreater(image.getextrema()[3][1], 200)
        pad.clear()
        self.assertTrue(pad.is_empty())

    def test_draw_saves_named_signature_and_selects_it(self):
        pad = self.drawn_pad()

        class FakePad:
            def __init__(self, parent=None):
                self.pad = pad

            def exec(self):
                return QDialog.DialogCode.Accepted

        dialog = SignatureDialog(self.store)
        self.assertTrue(dialog.empty_label.isVisibleTo(dialog))
        self.assertFalse(dialog.rename_button.isEnabled())
        with patch("lmmt.ui.signatures.SignaturePadDialog", FakePad), \
                patch("lmmt.ui.signatures.QInputDialog.getText", side_effect=[("", True), ("Mats", True)]), \
                patch("lmmt.ui.signatures.QMessageBox.warning") as warning:
            dialog.draw_signature()
        warning.assert_called_once()  # empty name rejected, user asked again
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        [entry] = self.store.entries()
        self.assertEqual(entry.name, "Mats")
        self.assertEqual(Path(dialog.path), entry.path)
        self.assertIsNone(dialog.original_path)

    def test_cancelled_name_saves_nothing(self):
        dialog = SignatureDialog(self.store)
        image = self.root / "sig.png"
        Image.new("RGBA", (40, 20), (1, 2, 3, 255)).save(image)
        with patch("lmmt.ui.signatures.QFileDialog.getOpenFileName", return_value=(str(image), "")), \
                patch("lmmt.ui.signatures.QInputDialog.getText", return_value=("x", False)):
            dialog.import_signature()
        self.assertEqual(self.store.entries(), [])
        self.assertIsNone(dialog.path)
        with patch("lmmt.ui.signatures.QFileDialog.getOpenFileName", return_value=(str(image), "")), \
                patch("lmmt.ui.signatures.QInputDialog.getText", return_value=("Scan", True)):
            dialog.import_signature()
        self.assertEqual([e.name for e in self.store.entries()], ["Scan"])
        self.assertEqual(dialog.original_path, str(image))

    def test_list_rename_delete_and_use(self):
        self.store.add_png(png_bytes(colour=(1, 1, 1, 255)), "Beta")
        alpha = self.store.add_png(png_bytes(colour=(2, 2, 2, 255)), "Alpha")
        dialog = SignatureDialog(self.store)
        names = [dialog.list_widget.item(i).text() for i in range(dialog.list_widget.count())]
        self.assertEqual(names, ["Alpha", "Beta"])
        self.assertFalse(dialog.empty_label.isVisibleTo(dialog))
        self.assertTrue(dialog.rename_button.isEnabled())
        dialog.list_widget.setCurrentRow(0)
        with patch("lmmt.ui.signatures.QInputDialog.getText", side_effect=[("beta", True), ("Zeta", True)]), \
                patch("lmmt.ui.signatures.QMessageBox.warning") as warning:
            dialog.rename_selected()
        warning.assert_called_once()  # duplicate name refused
        self.assertEqual(dialog.list_widget.currentItem().text(), "Zeta")
        self.assertEqual(self.store.get(alpha.name).name, "Zeta")
        with patch("lmmt.ui.signatures.QMessageBox.question", return_value=QMessageBox.StandardButton.No):
            dialog.delete_selected()
        self.assertEqual(len(self.store.entries()), 2)
        with patch("lmmt.ui.signatures.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            dialog.delete_selected()
        self.assertEqual([e.name for e in self.store.entries()], ["Beta"])
        self.assertEqual(dialog.list_widget.count(), 1)
        self.assertEqual(dialog.list_widget.currentItem().text(), "Beta")
        dialog.use_selected()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(Path(dialog.path), self.store.entries()[0].path)

    def test_window_inserts_a_saved_signature(self):
        from lmmt.ui.window import MainWindow
        pdf = self.root / "doc.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=400, height=600)
        writer.write(pdf)
        writer.close()
        saved = self.store.add_png(png_bytes((90, 30)), "Mine")
        w = MainWindow()
        w.signature_store = self.store

        def wait(condition, message):
            deadline = time.monotonic() + 10
            while not condition():
                self.app.processEvents()
                if time.monotonic() > deadline:
                    self.fail(message)
                time.sleep(.01)
            self.app.processEvents()

        def close():
            w.close()
            wait(lambda: w.cleaned, "Window did not clean up")
        self.addCleanup(close)
        w.show()
        w.import_files([str(pdf)])
        wait(lambda: w.preview_key is not None and w.preview.isEnabled(), "Import did not finish")

        class PickFirst(SignatureDialog):
            def exec(self):
                self.use_selected()
                return QDialog.DialogCode.Accepted if self.path else QDialog.DialogCode.Rejected

        with patch("lmmt.ui.window.SignatureDialog", PickFirst):
            w.set_edit_mode("signature")
        [annotation] = w.document.pages[0].annotations
        self.assertEqual(annotation.kind, "signature")
        self.assertIn(saved.resolve(), w.workspace.protected_paths)
        self.assertEqual(w.edit_mode, "select")


if __name__ == "__main__":
    unittest.main()
