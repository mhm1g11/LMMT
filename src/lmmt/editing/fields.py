"""Form fields as editable elements: taking over a PDF's own fields; no GUI or PDF code.

A source field (a plain dict from lmmt.rendering.forms) can be turned into a "field"
element so it can be moved, resized, renamed or deleted. The page then hides the
original by name, and export writes the element as a new field in its place."""
import json
from dataclasses import replace
from uuid import NAMESPACE_URL, uuid5

from lmmt.document import Annotation

ELEMENT_PREFIX = "element:"  # How element fields are named inside the fill layer.
CHECKED = "Yes"


def adoptable(field):
    return field["kind"] in ("text", "check", "choice") and not field.get("shared")


def field_element_id(page_id, name):
    """Stable, so a selected field stays selected when it is taken over."""
    return str(uuid5(NAMESPACE_URL, f"lmpt-field:{page_id}:{name}"))


def _label(field, value):
    for option, label in field.get("options", ()):
        if option == value:
            return label
    return value


def element_for_source_field(page_id, field, value=None):
    """The element that stands in for a source field, carrying its current answer."""
    value = field["value"] if value is None else value
    x0, y0, x1, y1 = field["rect"]
    data = dict(version=1, x=x0, y=y1, width=x1-x0, height=y1-y0, angle=0,
                field_type=field["kind"], multiline=bool(field.get("multiline")),
                options=[label for _, label in field.get("options", ()) if label],
                name=(field["name"].replace(".", "_").strip() or "Field")[:100])
    if field["kind"] == "check":
        data["value"] = CHECKED if value not in ("", "/Off", None) else ""
    elif field["kind"] == "choice":
        data["value"] = _label(field, value or "")
    else:
        data["value"] = value or ""
    return Annotation("field", json.dumps(data, ensure_ascii=False),
                      field_element_id(page_id, field["name"]))


def _page(document, page_id):
    page = next((p for p in document.pages if p.id == page_id), None)
    if page is None:
        raise KeyError(page_id)
    return page


def hide_field(document, page_id, name):
    page = _page(document, page_id)
    if name in page.hidden_fields:
        return document
    return document.replace_page(replace(page, hidden_fields=page.hidden_fields + (name,)))


def adopt_field(document, page_id, field, value=None):
    """Replace a source field by an editable element with the same place and answer."""
    page = _page(document, page_id)
    element = element_for_source_field(page_id, field, value)
    if element.id in {a.id for a in page.annotations}:
        return document
    page = replace(page, annotations=page.annotations + (element,),
                   hidden_fields=page.hidden_fields + (field["name"],))
    return document.replace_page(page)


def layer_field(annotation, data):
    """An element field described like a source field, so the fill layer can show it."""
    left, top = data["x"], data["y"]
    kind = data["field_type"]
    field = dict(name=ELEMENT_PREFIX + annotation.id, rect=(left, top-data["height"],
                 left+data["width"], top), read_only=False, kind=kind,
                 value=data.get("value", ""), multiline=bool(data.get("multiline")),
                 password=False, max_length=0, combo=True,
                 options=tuple((o, o) for o in data.get("options", [])))
    if kind == "check":
        field["on"] = CHECKED
        field["value"] = field["value"] or "/Off"
    return field
