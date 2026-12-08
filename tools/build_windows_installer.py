"""Build the Windows installer from the PyInstaller folder build.

python tools/build_windows_installer.py [--iscc PATH]

Requires Inno Setup 6 (https://jrsoftware.org/isinfo.php) and an existing
dist/LMPT/LMPT!.exe from: python -m PyInstaller --noconfirm "LMPT!.spec".
Writes dist/installer/LMPT-Setup-<version>.exe.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packaging" / "windows" / "LMPT.iss"


def project_version(pyproject=ROOT / "pyproject.toml"):
    match = re.search(r'^version\s*=\s*"([^"]+)"', Path(pyproject).read_text(encoding="utf-8"), re.M)
    if not match:
        raise SystemExit("No version in pyproject.toml")
    return match.group(1)


def numeric_version(version):
    """Windows file versions need four integers: 2.0.0.dev0 -> 2.0.0.0."""
    numbers = [int(part) for part in re.findall(r"\d+", version.split("+")[0])[:3]]
    return ".".join(map(str, numbers + [0]*(4-len(numbers))))


def find_iscc(explicit=None):
    candidates = [explicit, shutil.which("iscc"), shutil.which("ISCC")]
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.environ.get("LOCALAPPDATA") and str(Path(os.environ["LOCALAPPDATA"]) / "Programs")):
        if base:
            candidates.append(str(Path(base) / "Inno Setup 6" / "ISCC.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise SystemExit("Inno Setup 6 not found; install it or pass --iscc PATH")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iscc", help="Path to ISCC.exe")
    args = parser.parse_args(argv)
    if not (ROOT / "dist" / "LMPT" / "LMPT!.exe").is_file():
        raise SystemExit('Build the folder app first: python -m PyInstaller --noconfirm "LMPT!.spec"')
    version = project_version()
    command = [find_iscc(args.iscc), f"/DAppVersion={version}",
               f"/DNumericVersion={numeric_version(version)}", str(SCRIPT)]
    print(" ".join(command), flush=True)
    subprocess.run(command, check=True)
    output = ROOT / "dist" / "installer" / f"LMPT-Setup-{version}.exe"
    if not output.is_file():
        raise SystemExit(f"Installer was not written: {output}")
    print(f"Installer: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
