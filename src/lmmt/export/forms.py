"""Keep fillable fields working in an exported PDF and write the user's values in."""
from lmmt.rendering.forms import annotations as page_annotations, full_name


def _top_reference(reference):
    node_ref, node = reference, reference.get_object()
    while node.get("/Parent") is not None:
        node_ref = node.raw_get("/Parent")
        node = node_ref.get_object()
    return node_ref


def _terminal(widget):
    """The field dictionary that carries /V: the widget itself, or its parent."""
    if "/T" in widget or widget.get("/Parent") is None:
        return widget
    return widget["/Parent"].get_object()


def drop_fields(output, names):
    """Take the named fields off a written page (deleted, or replaced by an element)."""
    from pypdf.generic import ArrayObject, NameObject
    names, kept = set(names), ArrayObject()
    for reference in page_annotations(output):
        widget = reference.get_object()
        if widget.get("/Subtype") == "/Widget" and full_name(widget) in names:
            parent = widget.get("/Parent")
            if parent is not None and "/Kids" in parent.get_object():
                kids = parent.get_object()["/Kids"]
                parent.get_object()[NameObject("/Kids")] = ArrayObject(
                    k for k in kids if k.get_object() is not widget)
            continue
        kept.append(reference)
    output[NameObject("/Annots")] = kept


def rebuild_form(writer, outputs, readers, document, added=()):
    """outputs: [(written page, Page)]. Adds /AcroForm and fills values; no-op without fields."""
    from pypdf.generic import (ArrayObject, BooleanObject, DictionaryObject, IndirectObject,
                               NameObject, TextStringObject)
    fields, seen, found, pending = ArrayObject(), set(), False, []
    template = None
    for output, page in outputs:
        reader = readers[page.source_id]
        source_form = reader.trailer["/Root"].get("/AcroForm")
        values = document.form_values_for(page.source_id)
        for reference in page_annotations(output):
            widget = reference.get_object()
            if widget.get("/Subtype") != "/Widget":
                continue
            found = True
            if template is None and source_form is not None:
                template = source_form.get_object()
            if isinstance(reference, IndirectObject):
                top = _top_reference(reference)
                if top.idnum not in seen:
                    seen.add(top.idnum)
                    fields.append(top)
            name = full_name(widget)
            if name not in values:
                continue
            value = values[name]
            field = _terminal(widget)
            kind = field.get("/FT") or widget.get("/FT")
            if kind == "/Btn":
                state = NameObject(value if value.startswith("/") else "/" + value)
                field[NameObject("/V")] = state
                appearance = widget.get("/AP")
                normal = appearance.get_object().get("/N") if appearance is not None else None
                normal = normal.get_object() if normal is not None else None
                widget[NameObject("/AS")] = (state if hasattr(normal, "keys") and state in normal
                                             else NameObject("/Off"))
            else:
                field[NameObject("/V")] = TextStringObject(value)
                pending.append((output, name, value, widget))
    if not found:
        return
    pending.extend(added)
    form = DictionaryObject()
    form[NameObject("/Fields")] = fields
    form[NameObject("/NeedAppearances")] = BooleanObject(True)
    from pypdf.generic import TextStringObject as _Text
    form[NameObject("/DA")] = _Text("/Helv 0 Tf 0 g")
    if template is not None:
        for key in ("/DA", "/Q"):
            if key in template:
                form[NameObject(key)] = template[key].clone(writer) if hasattr(template[key], "clone") else template[key]
        if "/DR" in template:
            form[NameObject("/DR")] = template["/DR"].clone(writer)
    # Fields added in LMPT! write with Helvetica: make sure the form can find it.
    resources = form.get("/DR")
    resources = resources.get_object() if resources is not None else DictionaryObject()
    fonts = resources.get("/Font")
    fonts = fonts.get_object() if fonts is not None else DictionaryObject()
    if "/Helv" not in fonts:
        fonts[NameObject("/Helv")] = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding")}))
        resources[NameObject("/Font")] = fonts
        form[NameObject("/DR")] = resources
    writer._root_object[NameObject("/AcroForm")] = form
    for output, name, value, widget in pending:
        # Fields may share one appearance stream in the source; drawing into it would
        # show the last value in every field, so each gets a fresh one.
        if "/AP" in widget:
            del widget["/AP"]
        try:
            # Draw the new text into the field, so every viewer shows it.
            writer.update_page_form_field_values(output, {name: value}, auto_regenerate=False)
        except Exception:
            pass  # Without a picture, viewers draw the value themselves (NeedAppearances).


def restore_parents(writer, output, source_page, cache):
    """pypdf drops /Parent when it copies a page, which splits radio groups and named
    field trees. Re-link each copied widget to a single copy of its parent fields."""
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject
    copied, original = page_annotations(output), page_annotations(source_page)
    if len(copied) != len(original):
        return

    def parent_copy(reference):
        key = (id(reference.pdf), reference.idnum)
        if key in cache:
            return cache[key]
        node = reference.get_object()
        clone = DictionaryObject()
        for name, value in node.items():
            if name not in ("/Kids", "/Parent"):
                clone[NameObject(name)] = value.clone(writer) if hasattr(value, "clone") else value
        clone[NameObject("/Kids")] = ArrayObject()
        clone_ref = writer._add_object(clone)
        cache[key] = clone_ref
        if node.get("/Parent") is not None:
            above = parent_copy(node.raw_get("/Parent"))
            clone[NameObject("/Parent")] = above
            above.get_object()["/Kids"].append(clone_ref)
        return clone_ref

    for before, after in zip(original, copied):
        source = before.get_object()
        if source.get("/Subtype") != "/Widget" or source.get("/Parent") is None:
            continue
        parent = parent_copy(source.raw_get("/Parent"))
        after.get_object()[NameObject("/Parent")] = parent
        parent.get_object()["/Kids"].append(after)


def add_fields(output, annotations):
    """Turn field elements into real PDF form fields on this page, with their answers.

    Returns [(page, name, value, widget)] for text answers that need a drawn picture."""
    from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject,
                               NameObject, NumberObject, TextStringObject)
    from lmmt.editing.elements import element_data
    from lmmt.editing.markup import local_to_pdf
    from lmmt.rendering.forms import COMBO, MULTILINE
    writer = output.indirect_reference.pdf

    def numbers(values):
        return ArrayObject(FloatObject(v) for v in values)

    def appearance(width, height, content):
        stream = DecodedStreamObject()
        stream.set_data(content.encode("ascii"))
        stream.update({NameObject("/Type"): NameObject("/XObject"),
                       NameObject("/Subtype"): NameObject("/Form"),
                       NameObject("/BBox"): numbers((0, 0, width, height))})
        return writer._add_object(stream)

    annots, pending = ArrayObject(page_annotations(output)), []
    for annotation in annotations:
        data = element_data(annotation)
        corners = [local_to_pdf(data, x, y) for x, y in (
            (0, 0), (data["width"], 0), (0, data["height"]), (data["width"], data["height"]))]
        left, bottom = min(p[0] for p in corners), min(p[1] for p in corners)
        right, top = max(p[0] for p in corners), max(p[1] for p in corners)
        width, height = right-left, top-bottom
        background = f"0.86 0.91 1 rg 0 0 {width:.3f} {height:.3f} re f "
        border = f"0.35 0.5 0.75 RG 0.8 w 0.4 0.4 {width-.8:.3f} {height-.8:.3f} re S"
        widget = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/Rect"): numbers((left, bottom, right, top)),
            NameObject("/F"): NumberObject(4),
            NameObject("/T"): TextStringObject(data["name"]),
            NameObject("/NM"): TextStringObject(annotation.id),
            NameObject("/P"): output.indirect_reference,
            NameObject("/MK"): DictionaryObject({
                NameObject("/BG"): numbers((.86, .91, 1)),
                NameObject("/BC"): numbers((.35, .5, .75))}),
        })
        size = max(4, min(12, round(height*.6))) if not data.get("multiline") else 10
        kind = data["field_type"]
        if kind == "check":
            side = min(width, height)
            tick = (f"q 0.1 0.1 0.1 RG {side*.12:.3f} w 1 J 1 j "
                    f"{side*.2:.3f} {side*.5:.3f} m {side*.42:.3f} {side*.28:.3f} l "
                    f"{side*.8:.3f} {side*.75:.3f} l S Q")
            state = NameObject("/Yes" if data.get("value") else "/Off")
            widget.update({
                NameObject("/FT"): NameObject("/Btn"),
                NameObject("/V"): state,
                NameObject("/AS"): state,
                NameObject("/AP"): DictionaryObject({NameObject("/N"): DictionaryObject({
                    NameObject("/Yes"): appearance(width, height, background+border+" "+tick),
                    NameObject("/Off"): appearance(width, height, background+border)})}),
            })
        else:
            widget[NameObject("/DA")] = TextStringObject(f"/Helv {size} Tf 0 g")
            widget[NameObject("/AP")] = DictionaryObject({
                NameObject("/N"): appearance(width, height, background+border)})
            if kind == "choice":
                widget[NameObject("/FT")] = NameObject("/Ch")
                widget[NameObject("/Ff")] = NumberObject(COMBO)
                widget[NameObject("/Opt")] = ArrayObject(TextStringObject(o) for o in data.get("options", []))
            else:
                widget[NameObject("/FT")] = NameObject("/Tx")
                if data.get("multiline"):
                    widget[NameObject("/Ff")] = NumberObject(MULTILINE)
            if data.get("value"):
                widget[NameObject("/V")] = TextStringObject(data["value"])
        reference = writer._add_object(widget)
        annots.append(reference)
        if kind != "check" and data.get("value"):
            pending.append((output, data["name"], data["value"], reference.get_object()))
    output[NameObject("/Annots")] = annots
    return pending
