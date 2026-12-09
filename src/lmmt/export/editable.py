"""Keep LMPT! edits editable inside a saved PDF.

Every viewer sees the added text, notes, pictures, page numbers and watermark as normal
page content. LMPT! also wraps that content in marked-content blocks and stores the
elements as JSON, so reopening the file in LMPT! takes the drawn edits off the page again
and turns them back into editable elements (see lmmt.conversion.editable)."""
import json
from uuid import uuid4

BASE, EDITS = "/LMPTBase", "/LMPTEdits"
PAGE_KEY, ROOT_KEY = "/LMPT_Elements", "/LMPT_Document"
XOBJECT_PREFIX = "/LMPT_"


def _stream(writer, data, compress=True):
    from pypdf.generic import DecodedStreamObject
    stream = DecodedStreamObject()
    stream.set_data(data)
    if compress:
        stream = stream.flate_encode()
    return writer._add_object(stream)


def _contents(output):
    from pypdf.generic import ArrayObject
    contents = output.get("/Contents")
    if contents is None:
        return ArrayObject()
    raw = output.raw_get("/Contents")
    contents = contents.get_object() if hasattr(contents, "get_object") else contents
    if isinstance(contents, list):
        return ArrayObject(list(contents))
    return ArrayObject([raw])


def _wrap_base(writer, output):
    """Bracket the page's own drawing once, so later edits can be told apart from it."""
    from pypdf.generic import ArrayObject, BooleanObject, NameObject
    if output.get("/LMPT_Wrapped"):
        return
    contents = _contents(output)
    contents.insert(0, _stream(writer, f"{BASE} BMC q\n".encode(), compress=False))
    contents.append(_stream(writer, b"\nQ EMC\n", compress=False))
    output[NameObject("/Contents")] = ArrayObject(contents)
    output[NameObject("/LMPT_Wrapped")] = BooleanObject(True)


def add_overlay(output, overlay, matrix):
    """Draw the Qt overlay page onto output as one marked Form XObject (not merged)."""
    from pypdf.generic import (ArrayObject, DictionaryObject, FloatObject, NameObject)
    writer = output.indirect_reference.pdf
    _wrap_base(writer, output)
    form = overlay.get_contents()
    data = form.get_data() if form is not None else b""
    from pypdf.generic import DecodedStreamObject
    xobject = DecodedStreamObject()
    xobject.set_data(data)
    box = overlay.mediabox
    xobject.update({
        NameObject("/Type"): NameObject("/XObject"),
        NameObject("/Subtype"): NameObject("/Form"),
        NameObject("/BBox"): ArrayObject(FloatObject(v) for v in
                                         (box.left, box.bottom, box.right, box.top)),
        NameObject("/Resources"): (overlay["/Resources"].clone(writer)
                                   if "/Resources" in overlay else DictionaryObject()),
    })
    xobject = xobject.flate_encode()
    name = f"{XOBJECT_PREFIX}{uuid4().hex[:12]}"
    resources = output.get("/Resources")
    resources = resources.get_object() if resources is not None else DictionaryObject()
    # Give this page its own resource dictionaries: duplicates may share the originals.
    resources = DictionaryObject(resources)
    xobjects = resources.get("/XObject")
    xobjects = DictionaryObject(xobjects.get_object()) if xobjects is not None else DictionaryObject()
    xobjects[NameObject(name)] = writer._add_object(xobject)
    resources[NameObject("/XObject")] = xobjects
    output[NameObject("/Resources")] = resources
    a, b, c, d, e, f = matrix
    contents = _contents(output)
    contents.append(_stream(writer, (
        f"\n{EDITS} BMC q {a:.6f} {b:.6f} {c:.6f} {d:.6f} {e:.6f} {f:.6f} cm {name} Do Q EMC\n"
    ).encode(), compress=False))
    output[NameObject("/Contents")] = ArrayObject(contents)


def store_page_elements(output, annotations):
    from pypdf.generic import NameObject
    if not annotations:
        return
    writer = output.indirect_reference.pdf
    payload = [dict(kind=a.kind, payload_json=a.payload_json, id=a.id) for a in annotations]
    output[NameObject(PAGE_KEY)] = _stream(writer, json.dumps(payload).encode("utf-8"))


def store_document_settings(writer, document):
    from dataclasses import asdict
    from pypdf.generic import NameObject
    settings = dict(schema_version=1,
                    page_numbers=asdict(document.page_numbers) if document.page_numbers else None,
                    watermark=asdict(document.watermark) if document.watermark else None)
    if settings["page_numbers"] is None and settings["watermark"] is None:
        return
    writer._root_object[NameObject(ROOT_KEY)] = _stream(writer, json.dumps(settings).encode())
