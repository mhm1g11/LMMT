from __future__ import annotations
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from lmmt.conversion import macdocs, macoffice

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".doc", ".docx", ".docm", ".rtf", ".odt",
    ".xls", ".xlsx", ".xlsm", ".xlsb", ".ods",
    ".ppt", ".pptx", ".pptm", ".odp",
    ".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff",
}

WORD_EXTENSIONS = {
    ".doc", ".docx", ".docm", ".rtf", ".odt"
}

EXCEL_EXTENSIONS = {
    ".xls", ".xlsx", ".xlsm", ".xlsb", ".ods"
}

POWERPOINT_EXTENSIONS = {
    ".ppt", ".pptx", ".pptm", ".odp"
}

IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"
}


# ============================================================
# PDF CONVERSION
# ============================================================

def unique_pdf_path(output_dir: Path, source: Path, index: int) -> Path:
    """
    Creates a unique temporary PDF filename.
    """

    safe_name = "".join(
        c if c.isalnum() or c in "._-" else "_"
        for c in source.stem
    )

    return output_dir / f"{index:03d}_{safe_name}.pdf"


# ============================================================
# LIBREOFFICE FALLBACK
# ============================================================

def find_libreoffice() -> str | None:
    """
    Try to find LibreOffice on the computer.
    """

    candidates = [
        shutil.which("soffice"),
        shutil.which("libreoffice"),
    ]

    if os.name == "nt":
        candidates += [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ]
    elif sys.platform == "darwin":
        # A Mac app bundle is not on PATH.
        candidates += [str(root / "LibreOffice.app/Contents/MacOS/soffice")
                       for root in macoffice.APPLICATIONS]

    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return str(candidate)

    return None


def convert_with_libreoffice(
    source: Path,
    target_pdf: Path
) -> None:

    soffice = find_libreoffice()

    if not soffice:
        raise RuntimeError(
            "LibreOffice is not installed or could not be found. "
            "Install Microsoft Office or LibreOffice to convert Office documents."
        )

    with tempfile.TemporaryDirectory(
        prefix="docmerge_lo_"
    ) as lo_dir:

        lo_dir_path = Path(lo_dir)

        cmd = [
            soffice,
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(lo_dir_path),
            str(source),
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180,
        )

        produced = lo_dir_path / f"{source.stem}.pdf"

        if result.returncode != 0 or not produced.exists():

            detail = (
                result.stderr
                or result.stdout
                or "Unknown LibreOffice conversion error"
            ).strip()

            raise RuntimeError(
                f"LibreOffice could not convert "
                f"{source.name}: {detail}"
            )

        shutil.move(
            str(produced),
            str(target_pdf),
        )


def _libreoffice_succeeds(source: Path, target_pdf: Path) -> bool:
    if not find_libreoffice():
        return False
    try:
        convert_with_libreoffice(source, target_pdf)
    except Exception:
        return False
    return True


# ============================================================
# MICROSOFT OFFICE CONVERSION
# ============================================================

def _import_win32com():

    try:
        import pythoncom
        import win32com.client

        return pythoncom, win32com.client

    except ImportError as exc:

        raise RuntimeError(
            "Microsoft Office conversion support requires "
            "the 'pywin32' Python package."
        ) from exc


def convert_word_with_office(
    source: Path,
    target_pdf: Path
) -> None:

    pythoncom, win32 = _import_win32com()

    pythoncom.CoInitialize()

    word = None
    doc = None

    try:

        word = win32.DispatchEx(
            "Word.Application"
        )

        word.Visible = False
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3  # Disable macros in imported documents.

        doc = word.Documents.Open(
            str(source.resolve()),
            ReadOnly=True, ConfirmConversions=False, AddToRecentFiles=False,
            PasswordDocument="", WritePasswordDocument="", NoEncodingDialog=True,
        )

        # 17 = Word PDF export format
        doc.ExportAsFixedFormat(
            str(target_pdf.resolve()),
            17,
        )

    finally:

        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass

        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass

        pythoncom.CoUninitialize()


def _excel_printer_candidates(devices, active):
    """Keep Excel's locale-specific connector and registry-mapped NeXX port."""
    connector = " on "
    for name, port in sorted(devices.items(), key=lambda item:len(item[0]), reverse=True):
        if active.startswith(name) and active.endswith(port):
            connector = active[len(name):len(active)-len(port)]
            break
    return [name+connector+devices[name] for name in
            ("Microsoft Print to PDF", "Microsoft XPS Document Writer") if name in devices]


def _select_excel_pdf_printer(excel):
    """Set only this private Excel instance, after opening its workbook.

    Excel PDF export still needs printer metrics. An unavailable physical printer
    can open a blocking Printer Setup dialog even with DisplayAlerts disabled.
    No Windows default-printer setting is changed.
    """
    import winreg
    devices = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows NT\CurrentVersion\Devices") as key:
        for index in range(winreg.QueryInfoKey(key)[1]):
            name, value, _ = winreg.EnumValue(key,index)
            if isinstance(value,str) and "," in value:
                devices[name] = value.split(",",1)[1].strip()
    errors = []
    for candidate in _excel_printer_candidates(devices,str(excel.ActivePrinter)):
        try:
            excel.ActivePrinter = candidate
            return
        except Exception as error:
            errors.append(str(error))
    detail = "\n".join(errors) or "No Microsoft PDF/XPS printer is installed."
    raise RuntimeError("Excel needs a working virtual printer for unattended PDF export. "
                       "Enable Microsoft Print to PDF or use LibreOffice.\n"+detail)


def convert_excel_with_office(
    source: Path,
    target_pdf: Path
) -> None:

    pythoncom, win32 = _import_win32com()

    pythoncom.CoInitialize()

    excel = None
    workbook = None

    try:

        excel = win32.DispatchEx(
            "Excel.Application"
        )

        excel.Visible = False
        excel.DisplayAlerts = False
        excel.AutomationSecurity = 3

        workbook = excel.Workbooks.Open(
            str(source.resolve()),
            ReadOnly=True, UpdateLinks=0, IgnoreReadOnlyRecommended=True,
            AddToMru=False, Password="", WriteResPassword="",
        )

        _select_excel_pdf_printer(excel)

        # 0 = Excel PDF export format
        workbook.ExportAsFixedFormat(
            0,
            str(target_pdf.resolve()),
        )

    finally:

        if workbook is not None:
            try:
                workbook.Close(False)
            except Exception:
                pass

        if excel is not None:
            try:
                excel.Quit()
            except Exception:
                pass

        pythoncom.CoUninitialize()


def convert_powerpoint_with_office(
    source: Path,
    target_pdf: Path
) -> None:

    pythoncom, win32 = _import_win32com()

    pythoncom.CoInitialize()

    powerpoint = None
    presentation = None

    try:

        powerpoint = win32.DispatchEx(
            "PowerPoint.Application"
        )
        powerpoint.AutomationSecurity = 3  # Disable macros in imported documents.

        presentation = (
            powerpoint.Presentations.Open(
                str(source.resolve()),
                ReadOnly=True,
                Untitled=False,
                WithWindow=False,
            )
        )

        # 32 = PowerPoint PDF format
        presentation.SaveAs(
            str(target_pdf.resolve()),
            32,
        )

    finally:

        if presentation is not None:
            try:
                presentation.Close()
            except Exception:
                pass

        if powerpoint is not None:
            try:
                powerpoint.Quit()
            except Exception:
                pass

        pythoncom.CoUninitialize()


# ============================================================
# IMAGE CONVERSION
# ============================================================

def convert_image(
    source: Path,
    target_pdf: Path
) -> None:

    from PIL import Image

    if Image is None:

        raise RuntimeError(
            "Image conversion requires Pillow.\n\n"
            "Install it with:\n"
            "pip install Pillow"
        )

    with Image.open(source) as img:

        # Images with transparency need a white background.
        if (
            img.mode in ("RGBA", "LA")
            or (
                img.mode == "P"
                and "transparency" in img.info
            )
        ):

            rgba = img.convert("RGBA")

            background = Image.new(
                "RGB",
                rgba.size,
                "white",
            )

            background.paste(
                rgba,
                mask=rgba.getchannel("A"),
            )

            final = background

        else:

            final = img.convert("RGB")

        final.save(
            target_pdf,
            "PDF",
            resolution=150.0,
        )


# ============================================================
# GENERAL CONVERSION FUNCTION
# ============================================================

def convert_to_pdf(
    source: Path,
    target_pdf: Path
) -> None:

    ext = source.suffix.lower()

    # Existing PDFs do not need conversion.
    if ext == ".pdf":

        shutil.copy2(
            source,
            target_pdf,
        )

        return

    # Images
    if ext in IMAGE_EXTENSIONS:

        convert_image(
            source,
            target_pdf,
        )

        return

    # Office documents
    if ext in (
        WORD_EXTENSIONS
        | EXCEL_EXTENSIONS
        | POWERPOINT_EXTENSIONS
    ):

        office_error = None

        # On Windows, try Microsoft Office first.
        if os.name == "nt":

            try:

                if ext in WORD_EXTENSIONS:

                    convert_word_with_office(
                        source,
                        target_pdf,
                    )

                elif ext in EXCEL_EXTENSIONS:

                    convert_excel_with_office(
                        source,
                        target_pdf,
                    )

                else:

                    convert_powerpoint_with_office(
                        source,
                        target_pdf,
                    )

                return

            except Exception as exc:

                office_error = exc

        # On a Mac, LibreOffice converts silently; Office asks for permissions,
        # so it is used only without LibreOffice or when LibreOffice fails.
        elif sys.platform == "darwin" and not _libreoffice_succeeds(source, target_pdf):

            target_pdf.unlink(missing_ok=True)
            app = macoffice.office_app_for(ext)

            # Word documents are handled by macOS itself: driving Word makes macOS ask
            # the user for permission, which we avoid.
            if ext in macdocs.EXTENSIONS and macdocs.available():
                try:
                    macdocs.convert(source, target_pdf)
                    return
                except Exception as exc:
                    office_error = exc
                    target_pdf.unlink(missing_ok=True)
                app = None

            if app:

                try:

                    macoffice.convert(source, target_pdf, app)

                    return

                except Exception as exc:

                    office_error = exc

        elif sys.platform == "darwin":

            return  # LibreOffice already produced the PDF.

        target_pdf.unlink(missing_ok=True)  # A failed export may leave a partial PDF.

        # If Microsoft Office fails,
        # try LibreOffice.
        try:

            convert_with_libreoffice(
                source,
                target_pdf,
            )

            return

        except Exception as lo_exc:

            if office_error is not None:

                raise RuntimeError(
                    f"Could not convert {source.name}.\n\n"
                    f"Microsoft Office error:\n"
                    f"{office_error}\n\n"
                    f"LibreOffice error:\n"
                    f"{lo_exc}"
                ) from lo_exc

            if sys.platform == "darwin" and not find_libreoffice():
                raise RuntimeError(macoffice.missing_message(ext)) from lo_exc

            raise

    raise RuntimeError(
        f"Unsupported file type: "
        f"{source.suffix or '(no extension)'}"
    )


