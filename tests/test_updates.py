import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import json
import unittest
from unittest.mock import patch

from lmmt.updates import version_key, newer_release, RELEASES_URL


def release(tag, **extra):
    return json.dumps(dict(tag_name=tag, html_url=f"{RELEASES_URL}/tag/{tag}", **extra))


class VersionTests(unittest.TestCase):
    def test_ordering(self):
        ordered = ["1.0.0", "2.0.0.dev0", "2.0.0a1", "2.0.0-beta.2", "v2.0.0-rc1", "v2.0.0",
                   "2.0.1", "2.1", "10.0"]
        keys = [version_key(v) for v in ordered]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))
        self.assertIsNone(version_key("nightly"))
        self.assertIsNone(version_key(None))

    def test_only_newer_published_releases_are_offered(self):
        self.assertEqual(newer_release(release("v2.0.0"), "2.0.0.dev0"),
                         ("2.0.0", f"{RELEASES_URL}/tag/v2.0.0"))
        self.assertIsNone(newer_release(release("v1.0.0"), "2.0.0.dev0"))
        self.assertIsNone(newer_release(release("v2.0.0"), "2.0.0"))
        self.assertIsNone(newer_release(release("v3.0.0", prerelease=True), "2.0.0"))
        self.assertIsNone(newer_release(release("v3.0.0", draft=True), "2.0.0"))

    def test_foreign_links_are_replaced_and_bad_replies_rejected(self):
        payload = json.dumps(dict(tag_name="v9.0", html_url="https://example.com/evil"))
        self.assertEqual(newer_release(payload, "2.0.0"), ("9.0", RELEASES_URL))
        for bad in ("[]", "{}", "not json", json.dumps({"message": "Not Found"})):
            with self.assertRaises(ValueError):
                newer_release(bad, "2.0.0")


class AboutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_about_shows_version_links_and_results_without_network(self):
        from PySide6.QtCore import QObject, Signal
        from lmmt.branding import APP_VERSION
        from lmmt.ui.about import AboutDialog

        class Checker(QObject):
            finished = Signal(object, str)
            calls = 0

            def check(self):
                self.calls += 1

        saved = []
        with patch("lmmt.ui.about.check_at_start", return_value=True), \
                patch("lmmt.ui.about.set_check_at_start", saved.append), \
                patch("lmmt.ui.about.offer_download") as offer:
            checker = Checker()
            dialog = AboutDialog(checker=checker)
            self.assertIn("/issues", dialog.links.text())
            self.assertNotIn("coffee", dialog.links.text().lower())
            self.assertTrue(any(APP_VERSION in label.text()
                                for label in dialog.findChildren(type(dialog.status))))
            dialog.check()
            self.assertEqual((checker.calls, dialog.check_button.isEnabled()), (1, False))
            checker.finished.emit(None, "")
            self.assertEqual(dialog.status.text(), "You have the latest version.")
            checker.finished.emit(None, "offline")
            self.assertIn("offline", dialog.status.text())
            offer.assert_not_called()
            checker.finished.emit(("2.1", RELEASES_URL), "")
            offer.assert_called_once()
            dialog.at_start.setChecked(False)
            self.assertEqual(saved, [False])

    def test_disabled_startup_check_makes_no_request_and_menu_exists(self):
        from lmmt.ui.window import MainWindow
        w = MainWindow()
        try:
            self.assertEqual(w.about_action.text(), "About LMPT!")
            with patch("lmmt.ui.updates.check_at_start", return_value=False), \
                    patch("lmmt.ui.updates.UpdateChecker.check") as check:
                w.check_for_updates_quietly()
                check.assert_not_called()
        finally:
            w.close()
            while not w.cleaned:
                w._tick()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
