"""Versioned immutable editing payloads. Positions and sizes use PDF user units."""
import base64
import json
import math
import re
from dataclasses import replace
from lmmt.document import Annotation

KINDS = {"text", "image", "signature"}


def element_data(annotation):
    if annotation.kind not in KINDS:
        raise ValueError(f"Unsupported element: {annotation.kind}")
    data = json.loads(annotation.payload_json)
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unsupported element schema")
    for key in ("x", "y", "width", "height", "angle"):
        if type(data.get(key)) not in (int, float) or not math.isfinite(data[key]):
            raise ValueError(f"Invalid {key}")
    if data["width"] <= 0 or data["height"] <= 0:
        raise ValueError("Element dimensions must be positive")
    opacity = data.get("opacity", 1)
    if type(opacity) not in (int, float) or not math.isfinite(opacity) or not 0 <= opacity <= 1:
        raise ValueError("Opacity must be between zero and one")
    for key in ("bold", "italic"):
        if key in data and type(data[key]) is not bool:
            raise ValueError(f"{key} must be a boolean")
    if annotation.kind == "text":
        if not isinstance(data.get("text"), str) or not isinstance(data.get("font"), str):
            raise ValueError("Text and font must be strings")
        if type(data.get("size")) not in (int, float) or not 1 <= data["size"] <= 512:
            raise ValueError("Font size must be 1..512")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", data.get("color", "")):
            raise ValueError("Invalid text colour")
        if data.get("align") not in ("left", "center", "right"):
            raise ValueError("Invalid alignment")
    else:
        if not isinstance(data.get("image_base64"), str):
            raise ValueError("Missing image snapshot")
        raw = base64.b64decode(data["image_base64"], validate=True)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Image elements require a PNG snapshot")
    return data


def make_element(kind, x, y, width, height, angle=0, **properties):
    data = dict(version=1, x=x, y=y, width=width, height=height, angle=angle, **properties)
    element = Annotation(kind, json.dumps(data, ensure_ascii=False))
    element_data(element)
    return element


def update_element(document, page_id, element_id, **changes):
    for page in document.pages:
        if page.id == page_id:
            annotations = []
            found = False
            for annotation in page.annotations:
                if annotation.id == element_id:
                    data = element_data(annotation)
                    data.update(changes)
                    annotation = replace(annotation, payload_json=json.dumps(data, ensure_ascii=False))
                    element_data(annotation)
                    found = True
                annotations.append(annotation)
            if not found:
                raise KeyError(element_id)
            return document.replace_page(replace(page, annotations=tuple(annotations)))
    raise KeyError(page_id)


def delete_element(document, page_id, element_id):
    for page in document.pages:
        if page.id == page_id:
            if element_id not in {a.id for a in page.annotations}:
                raise KeyError(element_id)
            return document.replace_page(replace(
                page, annotations=tuple(a for a in page.annotations if a.id != element_id)))
    raise KeyError(page_id)
