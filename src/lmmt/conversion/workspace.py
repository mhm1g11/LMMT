"""Session-owned converted files. Only close after all workers have finished."""
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pypdf import PdfReader
from lmmt.conversion import convert_to_pdf
from lmmt.conversion.legacy import SUPPORTED_EXTENSIONS
from lmmt.document import SourceReference


class Workspace:
    def __init__(self):
        self._temporary = TemporaryDirectory(prefix="lmmt_")
        self.path = Path(self._temporary.name)

    def import_file(self, path):
        original = Path(path).resolve(strict=True)
        if not original.is_file() or original.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError("Unsupported file type")
        target = self.path / f"{uuid4()}.pdf"
        try:
            convert_to_pdf(original, target)
            with target.open("rb") as stream:
                reader = PdfReader(stream)
                if reader.is_encrypted and not reader.decrypt(""):
                    raise ValueError("Password-protected PDF is not supported")
                count = len(reader.pages)
                if not count:
                    raise ValueError("Document contains no pages")
            return SourceReference(original, target), count
        except Exception:
            target.unlink(missing_ok=True)
            raise

    def close(self):
        self._temporary.cleanup()
