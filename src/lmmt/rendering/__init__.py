"""Rendering boundary. Future implementation uses pypdfium2 and Pillow."""
from typing import Protocol, TYPE_CHECKING
from lmmt.document import Page, SourceReference

if TYPE_CHECKING:
    from PIL.Image import Image


class Renderer(Protocol):
    def render(self, source: SourceReference, page: Page, scale: float) -> "Image":
        """Render a source page with model rotation. Caller owns the image."""
        ...
