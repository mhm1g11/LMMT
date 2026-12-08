import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lmmt.conversion import legacy, macoffice


class MacOfficeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "report.docx"
        self.source.write_bytes(b"original")
        self.target = self.root / "out.pdf"
        self.staging = self.root / "staging"
        patcher = patch.object(macoffice, "STAGING_ROOT", self.staging)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_converts_a_private_copy_and_cleans_up(self):
        seen = []

        def run(script, arguments, app):
            copy, produced, name = arguments
            seen.append((Path(copy).read_bytes(), Path(copy).name == name, app))
            self.assertNotIn(str(self.source), arguments)
            Path(produced).write_bytes(b"%PDF")

        with patch.object(macoffice, "run_script", run):
            macoffice.convert(self.source, self.target, "Microsoft Word")
        self.assertEqual(seen, [(b"original", True, "Microsoft Word")])
        self.assertEqual(self.target.read_bytes(), b"%PDF")
        self.assertEqual(self.source.read_bytes(), b"original")
        self.assertEqual(list(self.staging.iterdir()), [])

    def test_failure_leaves_no_copy(self):
        with patch.object(macoffice, "run_script", side_effect=RuntimeError("denied")):
            with self.assertRaisesRegex(RuntimeError, "denied"):
                macoffice.convert(self.source, self.target, "Microsoft Word")
        self.assertEqual(list(self.staging.iterdir()), [])
        self.assertFalse(self.target.exists())

    def test_macro_files_and_slides_are_not_sent_to_office(self):
        (self.root / "Microsoft Word.app").mkdir()
        (self.root / "Microsoft Excel.app").mkdir()
        with patch.object(macoffice, "APPLICATIONS", (self.root,)):
            self.assertEqual(macoffice.office_app_for(".DOCX"), "Microsoft Word")
            self.assertEqual(macoffice.office_app_for(".xlsx"), "Microsoft Excel")
            for extension in macoffice.MACRO_EXTENSIONS + (".pptx",):
                self.assertIsNone(macoffice.office_app_for(extension))

    def test_mac_without_a_converter_says_what_to_install(self):
        slides = self.root / "talk.pptx"
        slides.write_bytes(b"slides")
        with patch.object(sys, "platform", "darwin"), patch.object(legacy.os, "name", "posix"), \
                patch.object(legacy, "find_libreoffice", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "presentations on a Mac needs LibreOffice"):
                legacy.convert_to_pdf(slides, self.target)


if __name__ == "__main__":
    unittest.main()
