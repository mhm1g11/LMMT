"""Packaging metadata stays consistent; no build tools or Windows needed."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WindowsInstallerTests(unittest.TestCase):
    def setUp(self):
        self.tool = load_tool("build_windows_installer")
        self.script = (ROOT / "packaging" / "windows" / "LMPT.iss").read_text(encoding="utf-8")

    def test_versions(self):
        from lmmt.branding import APP_VERSION
        self.assertEqual(self.tool.project_version(), APP_VERSION)
        self.assertEqual(self.tool.numeric_version("2.0.0.dev0"), "2.0.0.0")
        self.assertEqual(self.tool.numeric_version("2.1"), "2.1.0.0")
        self.assertEqual(self.tool.numeric_version("3.4.5+local7"), "3.4.5.0")

    def test_script_installs_the_folder_build_per_user(self):
        from lmmt.branding import WINDOWS_APP_ID
        self.assertIn(r'Source: "..\..\dist\LMPT\*"', self.script)
        self.assertIn("PrivilegesRequired=lowest", self.script)
        self.assertIn(f'#define AppUserModelID "{WINDOWS_APP_ID}"', self.script)
        self.assertRegex(self.script, r"AppId=\{\{[0-9A-F-]{36}\}")
        self.assertTrue((ROOT / "src/lmmt/ui/assets/app.ico").is_file())

    def test_spec_defaults_to_folder_build(self):
        spec = (ROOT / "LMPT!.spec").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("LMPT_BUILD_MODE","folder")', spec)
        self.assertIn('name="LMPT"', spec)
        self.assertTrue(re.search(r'if mode == "onefile":', spec))


if __name__ == "__main__":
    unittest.main()
