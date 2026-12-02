"""Export boundary; see export.pdf for the pypdf implementation."""
from pathlib import Path
from typing import Protocol
from lmmt.document import Document


class Exporter(Protocol):
    def export(self, document: Document, destination: Path) -> None:
        """Write a new PDF in model order with rotations, preserving sources.

        Embed supported text/image/signature elements; reject unknown schemas.
        """
        ...
