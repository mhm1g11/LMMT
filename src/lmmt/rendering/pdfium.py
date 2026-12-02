"""PDFium rasterization with explicit lifetime and process-wide serialization."""
from threading import Lock
import pypdfium2 as pdfium

_LOCK = Lock()


def render_page(path, index, width, height, rotation=0):
    """Return a detached RGB Pillow image bounded by the requested pixel box."""
    if width <= 0 or height <= 0:
        raise ValueError("Render dimensions must be positive")
    with _LOCK:
        with pdfium.PdfDocument(str(path)) as document:
            page = document[index]
            try:
                w, h = page.get_size()
                if rotation % 180:
                    w, h = h, w
                scale = min(width / w, height / h)
                bitmap = page.render(scale=scale, rotation=rotation)
                try:
                    return bitmap.to_pil().convert("RGB").copy()
                finally:
                    bitmap.close()
            finally:
                page.close()


def render_zoom(path, index, zoom, rotation=0):
    """Render at 72 DPI times zoom; cap large pages to a 4096-pixel edge."""
    with _LOCK:
        with pdfium.PdfDocument(str(path)) as document:
            page = document[index]
            try:
                width, height = page.get_size()
            finally:
                page.close()
    if rotation % 180:
        width, height = height, width
    scale = min(zoom, 4096 / max(width, height))
    return render_page(path, index, max(1, int(width * scale)),
                       max(1, int(height * scale)), rotation)


def page_geometry(path, index, rotation=0):
    from lmmt.editing.geometry import PageGeometry
    with _LOCK:
        with pdfium.PdfDocument(str(path)) as document:
            page = document[index]
            try:
                return PageGeometry(*page.get_bbox(), (page.get_rotation() + rotation) % 360)
            finally:
                page.close()
