"""Fetch the free Office converter (LibreOffice) into LMPT!'s own folder, once.

Only on a Mac, and only after the user agrees. The disk image comes from The Document
Foundation, is checked against its published SHA-256 and the app's Developer ID
signature, and is copied to ~/Library/Application Support/LMPT/LibreOffice.app. Nothing
is installed system-wide and no administrator password is needed."""
import hashlib
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE = "https://download.documentfoundation.org/libreoffice/stable/"
TEAM = "The Document Foundation"
APPROXIMATE_MB = 300


class Cancelled(Exception):
    pass


def install_path():
    from lmmt.editing.assets import user_data_dir
    return user_data_dir() / "LibreOffice.app"


def installed_soffice():
    soffice = install_path() / "Contents" / "MacOS" / "soffice"
    return soffice if soffice.is_file() else None


CURL = "/usr/bin/curl"  # The Mac's own curl trusts the system certificates; Python may not.


def _read(url, timeout=30):
    result = subprocess.run([CURL, "-fsSL", "--max-time", str(timeout), "-A", "LMPT", url],
                            capture_output=True)
    if result.returncode:
        raise RuntimeError("Could not reach the converter download site. "
                           "Check the internet connection and try again.")
    return result.stdout


def latest_version():
    page = _read(BASE).decode("utf-8", "replace")
    versions = set(re.findall(r'href="(\d+(?:\.\d+)+)/"', page))
    if not versions:
        raise RuntimeError("Could not find a LibreOffice version to download.")
    return max(versions, key=lambda v: tuple(int(p) for p in v.split(".")))


def download_url(version, machine=None):
    machine = machine or platform.machine()
    folder, label = ("aarch64", "aarch64") if machine == "arm64" else ("x86_64", "x86-64")
    return f"{BASE}{version}/mac/{folder}/LibreOffice_{version}_MacOS_{label}.dmg"


def _size(url):
    head = _read_headers(url)
    sizes = re.findall(rb"(?im)^content-length:\s*(\d+)", head)
    return int(sizes[-1]) if sizes else 0


def _read_headers(url):
    result = subprocess.run([CURL, "-sIL", "--max-time", "30", "-A", "LMPT", url],
                            capture_output=True)
    return result.stdout


def _download(url, target, progress, cancelled):
    import time
    total = _size(url)
    process = subprocess.Popen([CURL, "-fsSL", "--retry", "3", "-A", "LMPT", "-o", str(target), url])
    try:
        while process.poll() is None:
            if cancelled():
                process.terminate()
                process.wait()
                raise Cancelled()
            progress(target.stat().st_size if target.exists() else 0, total)
            time.sleep(.2)
    finally:
        if process.poll() is None:
            process.kill()
    if process.returncode:
        raise RuntimeError("The converter download did not finish. "
                           "Check the internet connection and try again.")
    progress(target.stat().st_size, total or target.stat().st_size)
    digest = hashlib.sha256()
    with open(target, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _signed_by_tdf(app):
    check = subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)],
                           capture_output=True, text=True)
    if check.returncode:
        return False
    details = subprocess.run(["/usr/bin/codesign", "-dv", "--verbose=2", str(app)],
                             capture_output=True, text=True)
    return f"Developer ID Application: {TEAM}" in details.stderr


def install(progress=lambda done, total: None, cancelled=lambda: False):
    """Download, check and install. Returns the soffice path."""
    target = install_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    version = latest_version()
    url = download_url(version)
    expected = _read(url + ".sha256").decode("ascii", "replace").split()[0].lower()
    with tempfile.TemporaryDirectory(prefix="lmpt-converter-", dir=target.parent) as folder:
        folder = Path(folder)
        image, mount = folder / "LibreOffice.dmg", folder / "mount"
        if _download(url, image, progress, cancelled) != expected:
            raise RuntimeError("The downloaded converter was damaged. Please try again.")
        mount.mkdir()
        subprocess.run(["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen",
                        "-mountpoint", str(mount), str(image)], check=True, capture_output=True)
        try:
            source = mount / "LibreOffice.app"
            staged = folder / "LibreOffice.app"
            subprocess.run(["/usr/bin/ditto", str(source), str(staged)], check=True,
                           capture_output=True)
        finally:
            subprocess.run(["/usr/bin/hdiutil", "detach", "-quiet", str(mount)],
                           capture_output=True)
        if not _signed_by_tdf(staged):
            raise RuntimeError("The downloaded converter is not signed by "
                               "The Document Foundation, so it was not installed.")
        if target.exists():
            shutil.rmtree(target)
        staged.rename(target)
    soffice = installed_soffice()
    if soffice is None:
        raise RuntimeError("The converter was downloaded but could not be found.")
    return soffice
