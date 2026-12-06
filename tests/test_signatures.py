import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from lmmt.editing.assets import SignatureStore, user_data_dir, image_snapshot


def make_image(path, colour=(10, 20, 30, 200), size=(40, 20)):
    Image.new("RGBA", size, colour).save(path)
    return path


class UserDataDirTests(unittest.TestCase):
    def test_platform_locations(self):
        home = Path("/home/someone")
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("LOCALAPPDATA", "XDG_DATA_HOME", "LMPT_DATA_DIR")}
        with patch.dict(os.environ, clean, clear=True), patch.object(Path, "home", return_value=home):
            with patch.object(sys, "platform", "darwin"):
                self.assertEqual(user_data_dir(), home/"Library"/"Application Support"/"LMPT")
            with patch.object(sys, "platform", "linux"):
                self.assertEqual(user_data_dir(), home/".local"/"share"/"LMPT")
                with patch.dict(os.environ, {"XDG_DATA_HOME": "/xdg"}):
                    self.assertEqual(user_data_dir("LMMT"), Path("/xdg")/"LMMT")
            with patch.dict(os.environ, {"LOCALAPPDATA": "C:/Users/a/AppData/Local"}):
                self.assertEqual(user_data_dir(), Path("C:/Users/a/AppData/Local")/"LMPT")
            with patch.dict(os.environ, {"LMPT_DATA_DIR": "/portable", "LOCALAPPDATA": "/x"}):
                self.assertEqual(user_data_dir(), Path("/portable"))
                self.assertEqual(SignatureStore().legacy_roots, [])


class SignatureStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.store = SignatureStore(self.root/"library")

    def tearDown(self):
        self.directory.cleanup()

    def test_names_persist_rename_and_order(self):
        first = self.store.add(make_image(self.root/"a.png"))
        second = self.store.add(make_image(self.root/"b.png", (90, 0, 0, 255)), name="Initials")
        entries = SignatureStore(self.root/"library").entries()
        self.assertEqual([(e.path, e.name) for e in entries],
                         [(first, "Signature 1"), (second, "Initials")])
        self.store.rename(first.name, "  Full signature ")
        self.assertEqual(SignatureStore(self.root/"library").entries()[0].name, "Full signature")
        with self.assertRaises(ValueError):
            self.store.rename(first.name, "   ")
        with self.assertRaises(KeyError):
            self.store.rename("missing.png", "x")
        # Adding the same image again keeps one entry and its name.
        self.assertEqual(self.store.add(self.root/"a.png"), first)
        self.assertEqual([e.name for e in self.store.entries()], ["Full signature", "Initials"])

    def test_delete_removes_file_and_name(self):
        first = self.store.add(make_image(self.root/"a.png"))
        second = self.store.add(make_image(self.root/"b.png", (0, 90, 0, 255)))
        self.store.delete(first.name)
        self.assertFalse(first.exists())
        self.assertEqual(self.store.list(), [second])
        with self.assertRaises(KeyError):
            self.store.delete(first.name)
        again = self.store.add(self.root/"a.png")
        self.assertEqual(self.store.list(), [second, again])
        self.assertEqual(self.store.entries()[1].name, "Signature 3")

    def test_legacy_signatures_are_hidden_not_changed(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.root)}):
            os.environ.pop("LMPT_DATA_DIR", None)
            old = SignatureStore(self.root/"LMMT"/"signatures").add(make_image(self.root/"a.png"))
            before = old.read_bytes()
            store = SignatureStore()
            self.assertEqual(store.root, self.root/"LMPT"/"signatures")
            self.assertEqual(store.list(), [old])
            store.rename(old.name, "Old one")
            self.assertEqual(store.entries()[0].name, "Old one")
            store.delete(old.name)
            self.assertEqual(store.list(), [])
            self.assertEqual(old.read_bytes(), before)
            # Saving it again brings it back from the new library.
            new = store.add(self.root/"a.png")
            self.assertEqual(store.list(), [new])
            self.assertEqual(new.parent, store.root)

    def test_damaged_index_and_png_validation(self):
        path = self.store.add(make_image(self.root/"a.png"))
        (self.store.root/SignatureStore.INDEX).write_text("{not json", encoding="utf-8")
        self.assertEqual(self.store.list(), [path])
        self.assertEqual(self.store.entries()[0].name, "Signature 1")
        with self.assertRaises(ValueError):
            self.store.add_png_bytes(b"not a png")
        self.assertEqual(list(self.store.root.glob("*.tmp")), [])


class SignatureUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.store = SignatureStore(self.root/"library")

    def tearDown(self):
        self.directory.cleanup()

    def test_strokes_render_to_cropped_transparent_png(self):
        from lmmt.ui.signatures import strokes_to_png
        self.assertIsNone(strokes_to_png([]))
        data = strokes_to_png([[(100, 100), (160, 120)], [(130, 90)]])
        image = Image.open(io.BytesIO(data))
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        self.assertLess(image.width, 300)
        self.assertGreater(image.getchannel("A").getextrema()[1], 200)
        path = self.store.add_png_bytes(data, "Drawn")
        self.assertEqual(image_snapshot(path)[1], image.size)

    def test_dialog_draw_rename_delete_and_pick(self):
        from PySide6.QtWidgets import QDialog, QMessageBox
        from lmmt.ui import signatures
        from lmmt.ui.signatures import SignatureDialog, strokes_to_png
        dialog = SignatureDialog(self.store)
        self.assertTrue(dialog.list_widget.isHidden())
        self.assertFalse(dialog.rename_button.isEnabled())
        with patch.object(signatures, "DrawSignatureDialog") as draw:
            draw.return_value.exec.return_value = QDialog.DialogCode.Accepted
            draw.return_value.png_bytes.return_value = strokes_to_png([[(0, 0), (40, 10)]])
            draw.return_value.name.return_value = "My signature"
            dialog.draw_signature()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(Path(dialog.path).parent, self.store.root)
        self.assertEqual(self.store.entries()[0].name, "My signature")

        self.store.add(make_image(self.root/"b.png"))
        dialog = SignatureDialog(self.store)
        self.assertEqual([dialog.list_widget.item(i).text() for i in range(2)],
                         ["My signature", "Signature 2"])
        dialog.list_widget.setCurrentRow(1)
        with patch.object(signatures.QInputDialog, "getText", return_value=("Initials", True)):
            dialog.rename_selected()
        self.assertEqual(dialog.list_widget.currentItem().text(), "Initials")
        dialog.list_widget.setCurrentRow(0)
        with patch.object(signatures.QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            dialog.delete_selected()
        self.assertEqual(dialog.list_widget.count(), 2)
        with patch.object(signatures.QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dialog.delete_selected()
        self.assertEqual([e.name for e in self.store.entries()], ["Initials"])
        self.assertEqual(dialog.list_widget.currentItem().text(), "Initials")
        dialog.use_selected()
        self.assertEqual(Path(dialog.path), self.store.entries()[0].path)

    def test_draw_dialog_requires_ink(self):
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtTest import QTest
        from lmmt.ui import signatures
        dialog = signatures.DrawSignatureDialog(default_name="Signature 1")
        dialog.show()
        with patch.object(signatures.QMessageBox, "information") as info:
            dialog.save()
            info.assert_called_once()
        pad = dialog.pad
        QTest.mousePress(pad, Qt.MouseButton.LeftButton, pos=pad.rect().center() - pad.rect().topLeft() / 2)
        QTest.mouseMove(pad, pad.rect().center())
        QTest.mouseRelease(pad, Qt.MouseButton.LeftButton, pos=pad.rect().center())
        self.assertFalse(pad.is_empty())
        self.assertTrue(dialog.png_bytes().startswith(b"\x89PNG"))
        self.assertEqual(dialog.name(), "Signature 1")
        pad.clear()
        self.assertTrue(pad.is_empty())
        dialog.close()


if __name__ == "__main__":
    unittest.main()
