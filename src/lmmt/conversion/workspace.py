"""Session-owned converted files. Only close after all workers have finished."""
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from lmmt.conversion import convert_to_pdf
from lmmt.conversion.legacy import SUPPORTED_EXTENSIONS
from lmmt.document import SourceReference


class Workspace:
    def __init__(self):
        self._temporary = TemporaryDirectory(prefix="lmmt_")
        self.path = Path(self._temporary.name)
        self.protected_paths = set()
        self._blank = None

    def import_file(self, path):
        from pypdf import PdfReader
        from lmmt.conversion.errors import UnsupportedFormatError, ConversionError
        original = Path(path).resolve(strict=True)
        if not original.is_file():
            raise ValueError(f"Not a file: {original}")
        if original.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise UnsupportedFormatError(f"Unsupported format: {original.suffix or '(no extension)'}")
        self.protected_paths.add(original)
        target = self.path / f"{uuid4()}.pdf"
        try:
            try:
                convert_to_pdf(original, target)
            except Exception as error:
                raise ConversionError(f"Conversion failed for {original.name}:\n{error}") from error
            with target.open("rb") as stream:
                reader = PdfReader(stream)
                if reader.is_encrypted and not reader.decrypt(""):
                    raise ValueError("Password-protected PDF is not supported")
                count = len(reader.pages)
                if not count:
                    raise ValueError("Document contains no pages")
            self.protected_paths.add(target)
            return SourceReference(original, target), count
        except Exception:
            target.unlink(missing_ok=True)
            raise

    def close(self):
        self._temporary.cleanup()


    def blank_source(self):
        """One session-owned A4 PDF, shared by distinct blank page records."""
        if self._blank is None:
            from pypdf import PdfWriter
            target = self.path / "blank.pdf"
            writer = PdfWriter()
            try:
                writer.add_blank_page(width=595.276, height=841.89)
                with target.open("wb") as stream:
                    writer.write(stream)
            finally:
                writer.close()
            self.protected_paths.add(target)
            self._blank = SourceReference(target, target)
        return self._blank
