"""A small fillable PDF built with pypdf: text, multiline, tick box, radio pair, drop-down."""
from pypdf import PdfWriter
from pypdf.generic import (ArrayObject, BooleanObject, DecodedStreamObject, DictionaryObject,
                           FloatObject, NameObject, NumberObject, TextStringObject)


def _stream(writer, content=b""):
    stream = DecodedStreamObject()
    stream.set_data(content)
    stream.update({NameObject("/Type"): NameObject("/XObject"),
                   NameObject("/Subtype"): NameObject("/Form"),
                   NameObject("/BBox"): ArrayObject([FloatObject(0)]*2 + [FloatObject(14)]*2)})
    return writer._add_object(stream)


def _rect(*values):
    return ArrayObject([FloatObject(v) for v in values])


def write_form_pdf(path, indirect=False):
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    font_ref = writer._add_object(font)
    annots, fields = ArrayObject(), ArrayObject()

    def widget(**entries):
        data = DictionaryObject({NameObject("/Type"): NameObject("/Annot"),
                                 NameObject("/Subtype"): NameObject("/Widget"),
                                 NameObject("/P"): page.indirect_reference})
        data.update({NameObject(k): v for k, v in entries.items()})
        return writer._add_object(data)

    def check_ap(state):
        return DictionaryObject({NameObject("/N"): DictionaryObject({
            NameObject(state): _stream(writer, b"0 0 m 14 14 l S"),
            NameObject("/Off"): _stream(writer)})})

    name = widget(**{"/FT": NameObject("/Tx"), "/T": TextStringObject("name"),
                     "/Rect": _rect(72, 700, 300, 720), "/V": TextStringObject("Old"),
                     "/DA": TextStringObject("/Helv 12 Tf 0 g")})
    notes = widget(**{"/FT": NameObject("/Tx"), "/T": TextStringObject("notes"),
                      "/Ff": NumberObject(1 << 12), "/Rect": _rect(72, 600, 300, 680),
                      "/DA": TextStringObject("/Helv 10 Tf 0 g")})
    agree = widget(**{"/FT": NameObject("/Btn"), "/T": TextStringObject("agree"),
                      "/Rect": _rect(72, 560, 86, 574), "/V": NameObject("/Off"),
                      "/AS": NameObject("/Off"), "/AP": check_ap("/Yes")})
    colour = widget(**{"/FT": NameObject("/Ch"), "/T": TextStringObject("colour"),
                       "/Ff": NumberObject(1 << 17), "/Rect": _rect(72, 520, 200, 540),
                       "/Opt": ArrayObject([TextStringObject("Red"), TextStringObject("Green")]),
                       "/V": TextStringObject("Red"), "/DA": TextStringObject("/Helv 10 Tf 0 g")})
    group = writer._add_object(DictionaryObject({
        NameObject("/FT"): NameObject("/Btn"), NameObject("/T"): TextStringObject("size"),
        NameObject("/Ff"): NumberObject(1 << 15), NameObject("/V"): NameObject("/Off")}))
    kids = ArrayObject()
    for index, state in enumerate(("/S", "/L")):
        kid = widget(**{"/Parent": group, "/Rect": _rect(72+30*index, 480, 86+30*index, 494),
                        "/AS": NameObject("/Off"), "/AP": check_ap(state)})
        kids.append(kid)
        annots.append(kid)
    group.get_object()[NameObject("/Kids")] = kids
    for ref in (name, notes, agree, colour):
        annots.append(ref)
        fields.append(ref)
    fields.append(group)
    if indirect:
        # As Word's PDF export writes it: /Annots by reference, one shared text picture.
        shared = _stream(writer, b"")
        for ref in (name, notes):
            ref.get_object()[NameObject("/AP")] = DictionaryObject({NameObject("/N"): shared})
        page[NameObject("/Annots")] = writer._add_object(annots)
    else:
        page[NameObject("/Annots")] = annots
    writer._root_object[NameObject("/AcroForm")] = DictionaryObject({
        NameObject("/Fields"): fields,
        NameObject("/DA"): TextStringObject("/Helv 12 Tf 0 g"),
        NameObject("/DR"): DictionaryObject({NameObject("/Font"): DictionaryObject(
            {NameObject("/Helv"): font_ref})}),
        NameObject("/NeedAppearances"): BooleanObject(False)})
    with open(path, "wb") as handle:
        writer.write(handle)
    return path
