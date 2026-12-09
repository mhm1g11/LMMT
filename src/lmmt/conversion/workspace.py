"""Session-owned converted files. Only close after all workers have finished."""
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from lmmt.conversion import convert_to_pdf
from lmmt.conversion.legacy import SUPPORTED_EXTENSIONS
from lmmt.document import SourceReference


def visible_size(page):
    """Crop box clipped to the media box, plus the page's own /Rotate."""
    box, media = page.cropbox, page.mediabox
    return (min(box.right, media.right)-max(box.left, media.left),
            min(box.top, media.top)-max(box.bottom, media.bottom), page.rotation)


def remove_encryption(path, password):
    """Rewrite a session-owned copy without encryption so every engine can read it."""
    from pypdf import PdfReader, PdfWriter
    temporary = path.with_name(path.stem + "-open.pdf")
    try:
        with path.open("rb") as stream:
            reader = PdfReader(stream)
            reader.decrypt(password)
            writer = PdfWriter(clone_from=reader)
            try:
                with temporary.open("wb") as output:
                    writer.write(output)
            finally:
                writer.close()
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class Workspace:
    def __init__(self):
        self._temporary = TemporaryDirectory(prefix="lmmt_")
        self.path = Path(self._temporary.name)
        self.protected_paths = set()
        self.encrypted_originals = set()  # Saving over these would drop their password.
        self._blank = None

    def import_file(self, path, with_sizes=False, password=None):
        """Copy/convert into the session; return (source, count[, sizes]).

        with_sizes adds each page's visible (width, height, rotation), read
        in the same pass that validates the PDF so large files parse once.
        A password-protected PDF needs password; its session copy is then stored
        decrypted (the original is untouched and the copy is removed on close).
        """
        from pypdf import PdfReader
        from lmmt.conversion.errors import (UnsupportedFormatError, ConversionError,
                                            PasswordRequiredError)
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
                locked = reader.is_encrypted and not reader.decrypt("")
                if locked:
                    if password is None:
                        raise PasswordRequiredError("This PDF is protected with a password")
                    if not reader.decrypt(password):
                        raise PasswordRequiredError("That password is not correct")
            if locked:
                remove_encryption(target, password)
                self.encrypted_originals.add(original)
            edits = None
            if original.suffix.lower() == ".pdf":
                from lmmt.conversion.editable import extract_edits
                try:
                    edits = extract_edits(target)  # Reopened LMPT! edits stay editable.
                except Exception:
                    edits = None
            with target.open("rb") as stream:
                reader = PdfReader(stream)
                if reader.is_encrypted:
                    reader.decrypt("")
                count = len(reader.pages)
                if not count:
                    raise ValueError("Document contains no pages")
                sizes = [visible_size(page) for page in reader.pages] if with_sizes else None
            self.protected_paths.add(target)
            if with_sizes:
                return SourceReference(original, target), count, sizes, edits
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
