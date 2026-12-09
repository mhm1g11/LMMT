"""Keep fillable fields working in an exported PDF and write the user's values in."""
from lmmt.rendering.forms import full_name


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


def rebuild_form(writer, outputs, readers, document):
    """outputs: [(written page, Page)]. Adds /AcroForm and fills values; no-op without fields."""
    from pypdf.generic import (ArrayObject, BooleanObject, DictionaryObject, IndirectObject,
                               NameObject, TextStringObject)
    fields, seen, found, pending = ArrayObject(), set(), False, []
    template = None
    for output, page in outputs:
        reader = readers[page.source_id]
        source_form = reader.trailer["/Root"].get("/AcroForm")
        values = document.form_values_for(page.source_id)
        for reference in output.get("/Annots") or ():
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
    form = DictionaryObject()
    form[NameObject("/Fields")] = fields
    form[NameObject("/NeedAppearances")] = BooleanObject(True)
    if template is not None:
        for key in ("/DA", "/Q"):
            if key in template:
                form[NameObject(key)] = template[key].clone(writer) if hasattr(template[key], "clone") else template[key]
        if "/DR" in template:
            form[NameObject("/DR")] = template["/DR"].clone(writer)
    writer._root_object[NameObject("/AcroForm")] = form
    for output, name, value, widget in pending:
        try:
            # Draw the new text into the field, so every viewer shows it.
            writer.update_page_form_field_values(output, {name: value}, auto_regenerate=False)
        except Exception:
            if "/AP" in widget:
                del widget["/AP"]  # A stale picture would show the old text.


def restore_parents(writer, output, source_page, cache):
    """pypdf drops /Parent when it copies a page, which splits radio groups and named
    field trees. Re-link each copied widget to a single copy of its parent fields."""
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject
    copied, original = output.get("/Annots") or (), source_page.get("/Annots") or ()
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
