"""Versioned immutable editing payloads. Positions and sizes use PDF user units."""
import base64
import json
import math
import re
from dataclasses import replace
from lmmt.document import Annotation

KINDS = {"text", "image", "signature", "highlight", "ink", "field"}
FIELD_TYPES = ("text", "check", "choice")
NOTE_FILL = "#fff0a3"
NOTE_TEXT = "#3b3820"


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
    if annotation.kind in ("text", "highlight", "ink"):
        if not isinstance(data.get("color"), str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", data["color"]):
            raise ValueError("Invalid annotation colour")
    if annotation.kind == "text":
        if not isinstance(data.get("text"), str) or not isinstance(data.get("font"), str):
            raise ValueError("Text and font must be strings")
        if type(data.get("size")) not in (int, float) or not 1 <= data["size"] <= 512:
            raise ValueError("Font size must be 1..512")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", data.get("color", "")):
            raise ValueError("Invalid text colour")
        if data.get("align") not in ("left", "center", "right"):
            raise ValueError("Invalid alignment")
        # A post-it note is a text element on a coloured paper.
        if "fill" in data and (not isinstance(data["fill"], str)
                               or not re.fullmatch(r"#[0-9a-fA-F]{6}", data["fill"])):
            raise ValueError("Invalid note colour")
    elif annotation.kind in ("highlight", "ink"):
        key, count = ("quads", 8) if annotation.kind == "highlight" else ("points", 2)
        values = data.get(key)
        if not isinstance(values, list) or not values:
            raise ValueError(f"Missing {key}")
        for value in values:
            if not isinstance(value, list) or len(value) != count or any(
                type(v) not in (int,float) or not math.isfinite(v) for v in value):
                raise ValueError(f"Invalid {key}")
        if annotation.kind == "ink":
            if len(values) < 2:
                raise ValueError("Ink needs at least two points")
            width = data.get("stroke_width")
            if type(width) not in (int,float) or not math.isfinite(width) or not .1 <= width <= 100:
                raise ValueError("Stroke width must be .1..100")
        elif data.get("mode") not in ("text", "rectangle"):
            raise ValueError("Invalid highlight mode")
    elif annotation.kind == "field":
        # A fillable form field the user adds; it is saved as a real PDF form field.
        if data.get("field_type") not in FIELD_TYPES:
            raise ValueError("Unknown field type")
        name = data.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 100 or "." in name:
            raise ValueError("Field names need 1..100 characters and no dots")
        if type(data.get("multiline", False)) is not bool:
            raise ValueError("multiline must be a boolean")
        options = data.get("options", [])
        if not isinstance(options, list) or not all(isinstance(o, str) and o for o in options):
            raise ValueError("Drop-down options must be text")
        if not isinstance(data.get("value", ""), str):
            raise ValueError("A field value must be text")
    else:
        if not isinstance(data.get("image_base64"), str):
            raise ValueError("Missing image snapshot")
        raw = base64.b64decode(data["image_base64"], validate=True)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Image elements require a PNG snapshot")
    return data


def is_note(annotation):
    return annotation.kind == "text" and "fill" in json.loads(annotation.payload_json)


def note_count(page):
    return sum(is_note(a) for a in page.annotations)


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
                    old_stroke_width = data.get("stroke_width")
                    data.update(changes)
                    if annotation.kind == "ink" and "stroke_width" in changes:
                        # Rebase the local box, retaining every point in absolute PDF space.
                        width = data["stroke_width"]
                        if type(width) not in (int,float) or not math.isfinite(width) or not .1 <= width <= 100:
                            raise ValueError("Stroke width must be .1..100")
                        delta = (width-old_stroke_width)/2
                        angle = math.radians(data["angle"])
                        data["x"] -= (math.cos(angle)+math.sin(angle))*delta
                        data["y"] += (math.cos(angle)-math.sin(angle))*delta
                        data["width"] += 2*delta
                        data["height"] += 2*delta
                        data["points"] = [[x+delta,y+delta] for x,y in data["points"]]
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
