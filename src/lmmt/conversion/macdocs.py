"""Word-family documents to PDF on a Mac without any other application.

macOS ships `textutil`, which reads .doc, .docx, .rtf and .odt. It turns the file into
HTML and Qt prints that to a PDF. No permission pop-up appears, because no other app is
driven. Layout is simpler than Word's (fonts, tables, lists and pictures survive;
headers, footers and exact page breaks do not), so LibreOffice stays the first choice.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

EXTENSIONS = {".doc", ".docx", ".rtf", ".odt"}
TEXTUTIL = "/usr/bin/textutil"


def available() -> bool:
    return Path(TEXTUTIL).exists() or shutil.which("textutil") is not None


def convert(source: Path, target_pdf: Path) -> None:
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

    with tempfile.TemporaryDirectory(prefix="lmpt-textutil-") as folder:
        html = Path(folder) / "document.html"
        result = subprocess.run(
            [TEXTUTIL if Path(TEXTUTIL).exists() else "textutil", "-convert", "html",
             "-output", str(html), str(source)],
            capture_output=True, text=True, timeout=120)
        if result.returncode != 0 or not html.exists():
            raise RuntimeError(f"textutil could not read {source.name}: "
                               f"{(result.stderr or result.stdout).strip()}")
        document = QTextDocument()
        document.setBaseUrl(html.parent.as_uri() + "/")
        document.setHtml(html.read_text(encoding="utf-8", errors="replace"))
        writer = QPdfWriter(str(target_pdf))
        writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                         QPageLayout.Orientation.Portrait,
                                         QMarginsF(20, 20, 20, 20),
                                         QPageLayout.Unit.Millimeter))
        writer.setResolution(96)  # Qt lays HTML out at 96 dpi; the default 1200 shrinks it.
        document.print_(writer)
    if not target_pdf.exists() or target_pdf.stat().st_size == 0:
        raise RuntimeError(f"Could not render {source.name}.")
