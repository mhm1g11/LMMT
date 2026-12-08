"""macOS packaging inputs stay consistent; runs on any OS without building."""
import importlib.util
import plistlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class MacPackagingTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("build_macos_app", ROOT / "tools/build_macos_app.py")
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def test_icns_holds_retina_sizes(self):
        from PIL import Image
        with Image.open(ROOT / "src/lmmt/ui/assets/app.icns") as icon:
            self.assertEqual(icon.format, "ICNS")
            self.assertIn((512, 512, 2), icon.info["sizes"])

    def test_spec_names_bundle_and_entitlements(self):
        text = (ROOT / "LMPT-macOS.spec").read_text(encoding="utf-8")
        self.assertIn('name="LMPT!.app"', text)
        self.assertIn('bundle_identifier="io.github.mhm1g11.lmpt"', text)
        with open(ROOT / "packaging/macos/entitlements.plist", "rb") as stream:
            entitlements = plistlib.load(stream)
        self.assertTrue(entitlements["com.apple.security.cs.allow-unsigned-executable-memory"])

    def test_versions_and_disk_image_name(self):
        from lmmt.branding import APP_VERSION
        self.assertEqual(self.tool.project_version(), APP_VERSION)
        self.assertEqual(self.tool.dmg_name("2.0.0.dev0", "arm64"), "LMPT-2.0.0.dev0-macOS-arm64.dmg")


if __name__ == "__main__":
    unittest.main()
