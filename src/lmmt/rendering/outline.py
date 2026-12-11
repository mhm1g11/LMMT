"""A PDF's bookmarks (outline): headings with the page each one points to; no GUI."""
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=64)
def _outline(path, stamp):
    import pypdfium2 as pdfium
    from lmmt.rendering.pdfium import _LOCK
    entries = []
    with _LOCK:
        with pdfium.PdfDocument(path) as document:
            for item in document.get_toc(max_depth=8):
                destination = item.get_dest()
                index = destination.get_index() if destination is not None else None
                title = " ".join((item.get_title() or "").split())
                if title:
                    entries.append((item.level, title, index))
    return tuple(entries)


def outline(path):
    """((level, title, page index or None), ...) in reading order; () if none or unreadable."""
    path = Path(path)
    try:
        stat = path.stat()
        return _outline(str(path), (stat.st_mtime_ns, stat.st_size))
    except Exception:
        return ()
