"""Read the fillable fields (AcroForm widgets) of a PDF page; no GUI."""
from functools import lru_cache
from pathlib import Path

READ_ONLY, MULTILINE, PASSWORD = 1, 1 << 12, 1 << 13
RADIO, PUSHBUTTON, COMBO = 1 << 15, 1 << 16, 1 << 17


def _inherited(node, key):
    seen = 0
    while node is not None and seen < 64:
        if key in node:
            return node[key]
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
        seen += 1
    return None


def full_name(widget):
    parts, node, seen = [], widget, 0
    while node is not None and seen < 64:
        if "/T" in node:
            parts.insert(0, str(node["/T"]))
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
        seen += 1
    return ".".join(parts)


def _text(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ""
    return str(value)


def _states(widget):
    appearance = widget.get("/AP")
    normal = appearance.get_object().get("/N") if appearance is not None else None
    normal = normal.get_object() if normal is not None else None
    if not hasattr(normal, "keys"):
        return ()
    return tuple(str(k) for k in normal.keys() if str(k) != "/Off")


def _options(field):
    options = []
    for entry in _inherited(field, "/Opt") or ():
        entry = entry.get_object() if hasattr(entry, "get_object") else entry
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            options.append((str(entry[0]), str(entry[1])))
        else:
            options.append((str(entry), str(entry)))
    return tuple(options)


def annotations(page):
    """A page's /Annots as a list, whether stored inline or as a reference."""
    value = page.get("/Annots")
    if value is None:
        return []
    value = value.get_object() if hasattr(value, "get_object") else value
    return list(value) if isinstance(value, list) else []


def page_fields(page):
    """Fields on a pypdf page as plain dicts in raw PDF coordinates."""
    fields = []
    for reference in annotations(page):
        widget = reference.get_object()
        if widget.get("/Subtype") != "/Widget":
            continue
        name = full_name(widget)
        kind = _inherited(widget, "/FT")
        flags = int(_inherited(widget, "/Ff") or 0)
        rect = widget.get("/Rect")
        if not name or kind is None or rect is None or flags & PUSHBUTTON:
            continue
        x0, y0, x1, y1 = (float(v) for v in rect)
        box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        if box[2]-box[0] < 1 or box[3]-box[1] < 1:
            continue
        value = _inherited(widget, "/V")
        field = dict(name=name, rect=box, read_only=bool(flags & READ_ONLY))
        if kind == "/Tx":
            max_length = _inherited(widget, "/MaxLen")
            field.update(kind="text", value=_text(value), multiline=bool(flags & MULTILINE),
                         password=bool(flags & PASSWORD),
                         max_length=int(max_length) if max_length is not None else 0)
        elif kind == "/Btn":
            states = _states(widget)
            field.update(kind="radio" if flags & RADIO else "check",
                         on=states[0] if states else "/Yes",
                         value=str(value) if value is not None else "/Off")
        elif kind == "/Ch":
            field.update(kind="choice", value=_text(value), options=_options(widget),
                         combo=bool(flags & COMBO))
        else:
            continue  # Signature fields are not filled here.
        fields.append(field)
    return tuple(fields)


@lru_cache(maxsize=64)
def _document_fields(path, stamp):
    from pypdf import PdfReader
    reader = PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        return ()
    if "/AcroForm" not in reader.trailer["/Root"]:
        return tuple(() for _ in reader.pages)
    pages = tuple(page_fields(page) for page in reader.pages)
    # A field with several widgets (the same answer shown in more than one place) is
    # marked shared: it can be filled, but not moved or renamed as one box.
    from collections import Counter
    counts = Counter(f["name"] for fields in pages for f in fields)
    for fields in pages:
        for f in fields:
            f["shared"] = counts[f["name"]] > 1
    return pages


def form_fields(path, index):
    """Fillable fields of one page, or () when the page has none or cannot be read."""
    path = Path(path)
    try:
        stat = path.stat()
        pages = _document_fields(str(path), (stat.st_mtime_ns, stat.st_size))
        return pages[index] if 0 <= index < len(pages) else ()
    except Exception:
        return ()
