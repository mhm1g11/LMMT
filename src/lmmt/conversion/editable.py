"""Turn a PDF saved by LMPT! back into a clean page plus editable elements.

The working copy (never the user's original) is rewritten without the drawn edits;
the elements and document settings come back as plain data for the Document."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from lmmt.export.editable import BASE, EDITS, PAGE_KEY, ROOT_KEY, XOBJECT_PREFIX


def _matching_end(operations, start):
    depth = 0
    for index in range(start, len(operations)):
        operator = operations[index][1]
        if operator in (b"BMC", b"BDC"):
            depth += 1
        elif operator == b"EMC":
            depth -= 1
            if depth == 0:
                return index
    return None


def _strip_operations(operations):
    """Remove LMPT! edit blocks and the bracket around the original drawing."""
    result, index = [], 0
    while index < len(operations):
        operands, operator = operations[index]
        tag = str(operands[0]) if operator == b"BMC" and operands else None
        if tag == EDITS:
            end = _matching_end(operations, index)
            if end is None:
                return None
            index = end+1
            continue
        if tag == BASE:
            end = _matching_end(operations, index)
            if (end is None or index+1 >= len(operations) or operations[index+1][1] != b"q"
                    or operations[end-1][1] != b"Q"):
                return None
            result.extend(_strip_operations(operations[index+2:end-1]) or [])
            index = end+1
            continue
        result.append((operands, operator))
        index += 1
    return result


def _clean_page(writer, page, element_ids):
    from pypdf.generic import ArrayObject, ContentStream, DictionaryObject, NameObject
    contents = page.get_contents()
    if contents is not None:
        stream = ContentStream(contents, page.pdf)
        operations = _strip_operations(stream.operations)
        if operations is None:
            return False
        stream.operations = operations
        page.replace_contents(stream)
    resources = page.get("/Resources")
    if resources is not None:
        resources = DictionaryObject(resources.get_object())
        xobjects = resources.get("/XObject")
        if xobjects is not None:
            kept = DictionaryObject({k: v for k, v in xobjects.get_object().items()
                                     if not str(k).startswith(XOBJECT_PREFIX)})
            resources[NameObject("/XObject")] = kept
        page[NameObject("/Resources")] = resources
    from lmmt.rendering.forms import annotations as page_annotations
    if page.get("/Annots") is not None:
        page[NameObject("/Annots")] = ArrayObject(
            a for a in page_annotations(page) if str(a.get_object().get("/NM", "")) not in element_ids)
    for key in (PAGE_KEY, "/LMPT_Wrapped"):
        if key in page:
            del page[key]
    return True


def _filled(widget):
    value = widget.get("/V")
    return value is not None and str(value) not in ("", "/Off")


def _with_answers(page, elements):
    """Fields made in LMPT! come back as elements carrying the answers now in the file,
    including ones typed in another program since."""
    import json
    from dataclasses import replace
    from lmmt.rendering.forms import annotations as page_annotations
    answers = {}
    for reference in page_annotations(page):
        widget = reference.get_object()
        if widget.get("/Subtype") == "/Widget" and "/NM" in widget:
            value = widget.get("/V")
            if widget.get("/FT") == "/Btn":
                answers[str(widget["/NM"])] = "Yes" if _filled(widget) else ""
            else:
                answers[str(widget["/NM"])] = str(value) if value is not None else ""
    result = []
    for element in elements:
        if element.kind == "field" and element.id in answers:
            data = json.loads(element.payload_json)
            data["value"] = answers[element.id]
            element = replace(element, payload_json=json.dumps(data, ensure_ascii=False))
        result.append(element)
    return tuple(result)


def _drop_from_form(writer, removed):
    form = writer._root_object.get("/AcroForm")
    if form is None or not removed:
        return
    from pypdf.generic import ArrayObject, NameObject
    form = form.get_object()
    form[NameObject("/Fields")] = ArrayObject(
        f for f in form.get("/Fields", ()) if str(f.get_object().get("/NM", "")) not in removed)


def extract_edits(path):
    """Edits stored by LMPT!: ({page index: (Annotation, ...)}, settings) or None.

    When edits are found, path is rewritten in place without them."""
    from pypdf import PdfReader, PdfWriter
    from lmmt.document import Annotation
    path = Path(path)
    with path.open("rb") as handle:
        reader = PdfReader(handle)
        root = reader.trailer["/Root"]
        marked = ROOT_KEY in root or any(
            PAGE_KEY in page or "/LMPT_Wrapped" in page for page in reader.pages)
        if not marked:
            return None
        writer = PdfWriter(clone_from=reader)
    pages, settings = {}, {}
    if ROOT_KEY in writer._root_object:
        try:
            settings = json.loads(writer._root_object[ROOT_KEY].get_object().get_data())
        except ValueError:
            settings = {}
        del writer._root_object[ROOT_KEY]
    for index, page in enumerate(writer.pages):
        elements = ()
        if PAGE_KEY in page:
            try:
                elements = tuple(Annotation(**item) for item in
                                 json.loads(page[PAGE_KEY].get_object().get_data()))
            except (ValueError, TypeError):
                elements = ()
        elements = _with_answers(page, elements)
        if not _clean_page(writer, page, {a.id for a in elements}):
            return None  # Changed by another program: keep the page as it is.
        _drop_from_form(writer, {a.id for a in elements if a.kind == "field"})
        if elements:
            pages[index] = elements
    with NamedTemporaryFile(dir=path.parent, prefix=".lmpt-", suffix=".pdf",
                            delete=False) as handle:
        temporary = Path(handle.name)
        writer.write(handle)
    os.replace(temporary, path)
    return pages, settings
