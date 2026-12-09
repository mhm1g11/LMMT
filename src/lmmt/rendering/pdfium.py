"""PDFium rasterization with explicit lifetime and process-wide serialization."""
from threading import Lock
from functools import lru_cache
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
                bitmap = page.render(scale=scale, rotation=rotation, draw_annots=True)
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


@lru_cache(maxsize=16)
def source_text(path, index):
    """Detached character boxes in unrotated PDF coordinates; no handles escape."""
    with _LOCK:
        with pdfium.PdfDocument(str(path)) as document:
            page = document[index]
            try:
                # PDFium otherwise changes reading order with source /Rotate.
                # This handle is temporary; the original PDF is never saved.
                page.set_rotation(0)
                textpage = page.get_textpage()
                try:
                    characters = []
                    for i in range(textpage.count_chars()):
                        text = textpage.get_text_range(i, 1)
                        if not text:
                            continue
                        try:
                            box = textpage.get_charbox(i, loose=True)
                        except pdfium.PdfiumError:
                            box = (0,0,0,0)
                        if (box[2] > box[0] and box[3] > box[1]) or not text.strip():
                            characters.append((i, text, box))
                    return tuple(characters)
                finally:
                    textpage.close()
            finally:
                page.close()


@lru_cache(maxsize=4096)
def find_text(path, index, query):
    """Matches of a case-insensitive query: one tuple of (left, bottom, right, top) per match.

    Boxes are in unrotated PDF coordinates, like source_text. A match that wraps
    onto another line has one box per line.
    """
    if not query:
        return ()
    with _LOCK:
        with pdfium.PdfDocument(str(path)) as document:
            page = document[index]
            try:
                page.set_rotation(0)
                textpage = page.get_textpage()
                try:
                    searcher = textpage.search(query)
                    matches = []
                    try:
                        while True:
                            found = searcher.get_next()
                            if found is None:
                                break
                            start, count = found
                            matches.append(tuple(
                                tuple(textpage.get_rect(i))
                                for i in range(textpage.count_rects(start, count))))
                    finally:
                        searcher.close()
                    return tuple(match for match in matches if match)
                finally:
                    textpage.close()
            finally:
                page.close()
