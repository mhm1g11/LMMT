import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from unittest.mock import patch

from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from lmmt.ui import theme
from lmmt.ui.chrome import STYLE, window_style


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        theme.apply_mode(self.app, "light")

    def test_dark_style_palette_and_back(self):
        theme.apply_mode(self.app, "dark")
        style = window_style()
        self.assertNotIn("#fafafa;", style.split("QToolTip")[0])
        self.assertIn("chevron-down-dark.svg", style)
        self.assertLess(self.app.palette().color(QPalette.ColorRole.Window).lightness(), 80)
        theme.apply_mode(self.app, "light")
        self.assertEqual(window_style(), STYLE)
        self.assertGreater(self.app.palette().color(QPalette.ColorRole.Window).lightness(), 200)

    def test_every_style_colour_has_a_dark_counterpart(self):
        import re
        used = {value.lower() for value in re.findall(r"#[0-9a-fA-F]{6}\b", STYLE)}
        self.assertEqual(used - set(theme.DARK), set())

    def test_window_menu_saves_choice_and_leaves_pages_alone(self):
        from lmmt.ui.window import MainWindow
        w = MainWindow()
        saved = []
        try:
            with patch("lmmt.ui.theme.save_mode", saved.append):
                w.appearance_actions["dark"].trigger()
            self.assertEqual(saved, ["dark"])
            self.assertTrue(theme.is_dark())
            self.assertIn(theme.DARK["#f5f5f5"], w.styleSheet())
            self.assertEqual(w.tool_settings["draw"]["color"], "#30343a")
            w.set_appearance("light")
            self.assertEqual(w.styleSheet(), STYLE)
        finally:
            w.close()
            while not w.cleaned:
                w._tick()
                self.app.processEvents()

    def test_unknown_mode_is_not_saved(self):
        with self.assertRaises(ValueError):
            theme.save_mode("sepia")


if __name__ == "__main__":
    unittest.main()
