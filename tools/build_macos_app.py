"""Build dist/LMPT!.app and a drag-to-Applications disk image on macOS.

python tools/build_macos_app.py [--dist DIR] [--work DIR] [--no-dmg]

Writes <dist>/LMPT!.app and <dist>/LMPT-<version>-macOS-<arch>.dmg. Set
LMPT_CODESIGN_IDENTITY to sign with a Developer ID; see docs/macos.md for
signing and notarization. Keep --dist/--work outside iCloud Drive: iCloud marks
synced files hidden, which breaks the bundled Qt plugins.
"""
import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def project_version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return re.search(r'^version\s*=\s*"([^"]+)"', text, re.M).group(1)


def dmg_name(version, arch=None):
    return f"LMPT-{version}-macOS-{arch or platform.machine()}.dmg"


def make_dmg(app, output):
    """Compressed read-only image with the app and an Applications shortcut."""
    with tempfile.TemporaryDirectory(prefix="lmpt-dmg-") as staging:
        shutil.copytree(app, Path(staging) / app.name, symlinks=True)
        os.symlink("/Applications", Path(staging) / "Applications")
        output.unlink(missing_ok=True)
        subprocess.run(["hdiutil", "create", "-volname", "LMPT!", "-srcfolder", staging,
                        "-ov", "-format", "UDZO", str(output)], check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--work", type=Path, default=ROOT / "build" / "macos")
    parser.add_argument("--no-dmg", action="store_true")
    args = parser.parse_args(argv)
    if sys.platform != "darwin":
        raise SystemExit("Build the macOS app on a Mac")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(args.dist),
                    "--workpath", str(args.work), str(ROOT / "LMPT-macOS.spec")], check=True)
    app = args.dist / "LMPT!.app"
    if not (app / "Contents" / "MacOS" / "LMPT").is_file():
        raise SystemExit(f"Bundle was not written: {app}")
    print(f"App: {app}")
    if not args.no_dmg:
        output = args.dist / dmg_name(project_version())
        make_dmg(app, output)
        print(f"Disk image: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
