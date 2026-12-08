import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter

from lmmt.conversion.errors import PasswordRequiredError
from lmmt.conversion.workspace import Workspace
from lmmt.document import Document, SourceReference
from lmmt.export.pdf import export_pdf

SECRET = "correct horse é"


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.plain = self.root / "plain.pdf"
        writer = PdfWriter()
        writer.add_blank_page(300, 400)
        writer.add_blank_page(300, 400)
        writer.write(self.plain)
        writer.close()
        self.locked = self.root / "locked.pdf"
        document = Document().add_source(SourceReference(self.plain, self.plain), 2)
        export_pdf(document, self.locked, password=SECRET)

    def tearDown(self):
        self.temp.cleanup()


class PasswordTests(Fixture):
    def test_saved_file_is_aes_256_and_needs_the_password(self):
        reader = PdfReader(self.locked)
        self.assertTrue(reader.is_encrypted)
        self.assertEqual(int(reader.trailer["/Encrypt"]["/V"]), 5)
        self.assertFalse(reader.decrypt(""))
        self.assertFalse(reader.decrypt("wrong"))
        self.assertTrue(reader.decrypt(SECRET))
        self.assertEqual(len(reader.pages), 2)
        with self.assertRaises(ValueError):
            export_pdf(Document().add_source(SourceReference(self.plain, self.plain), 1),
                       self.root / "x.pdf", password="")

    def test_import_asks_then_keeps_a_decrypted_session_copy(self):
        before = self.locked.read_bytes()
        workspace = Workspace()
        try:
            for password in (None, "wrong"):
                with self.assertRaises(PasswordRequiredError):
                    workspace.import_file(self.locked, password=password)
            self.assertEqual(list(workspace.path.iterdir()), [])
            source, count = workspace.import_file(self.locked, password=SECRET)
            self.assertEqual(count, 2)
            self.assertFalse(PdfReader(source.pdf_path).is_encrypted)
            self.assertEqual([p.resolve() for p in workspace.path.iterdir()], [source.pdf_path])
        finally:
            workspace.close()
        self.assertEqual(self.locked.read_bytes(), before)


class OtherEncryptionTests(Fixture):
    def test_older_ciphers_and_restriction_only_files_open(self):
        workspace = Workspace()
        try:
            for algorithm in ("RC4-128", "AES-128", "AES-256"):
                for user in ("pw", ""):
                    path = self.root / f"{algorithm}-{len(user)}.pdf"
                    writer = PdfWriter(clone_from=str(self.plain))
                    writer.encrypt(user, "owner", algorithm=algorithm)
                    writer.write(path)
                    writer.close()
                    with self.subTest(algorithm=algorithm, user=user):
                        _, count = workspace.import_file(path, password=user or None)
                        self.assertEqual(count, 2)
        finally:
            workspace.close()


class PasswordWindowTests(Fixture):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def wait(self, condition):
        deadline = time.monotonic()+15
        while not condition():
            self.app.processEvents()
            if time.monotonic() > deadline:
                self.fail("Worker did not finish")
            time.sleep(.01)

    def run_import(self, answers):
        from lmmt.ui.window import MainWindow
        w = MainWindow()
        try:
            with patch("lmmt.ui.window.QInputDialog.getText", side_effect=answers) as ask:
                w.import_files([str(self.locked), str(self.plain)])
                self.wait(lambda: w.completed == 2 and w.import_task is None)
            return ask.call_count, w.failed, len(w.document.pages), w.retry_passwords
        finally:
            w.close()
            self.wait(lambda: w.cleaned)

    def test_wrong_then_right_password(self):
        calls = self.run_import([("wrong", True), (SECRET, True)])
        self.assertEqual(calls, (2, 0, 4, {}))

    def test_cancel_marks_only_that_file_failed(self):
        self.assertEqual(self.run_import([("", False)]), (1, 1, 2, {}))

    def test_new_password_must_match(self):
        from PySide6.QtWidgets import QDialogButtonBox
        from lmmt.ui.password import NewPasswordDialog
        dialog = NewPasswordDialog()
        ok = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.assertFalse(ok.isEnabled())
        dialog.first.setText("abc")
        dialog.second.setText("abd")
        self.assertFalse(ok.isEnabled())
        dialog.second.setText("abc")
        self.assertTrue(ok.isEnabled())
        self.assertEqual(dialog.password(), "abc")


if __name__ == "__main__":
    unittest.main()
