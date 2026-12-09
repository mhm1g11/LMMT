"""Native /Highlight and /Ink annotations with deterministic vector appearances."""
from pypdf.generic import (
    ArrayObject, DictionaryObject, NameObject, FloatObject, NumberObject,
    TextStringObject, DecodedStreamObject,
)
from lmmt.editing.elements import element_data
from lmmt.editing.markup import local_to_pdf, smooth_commands, sampled_smooth_points


def numbers(values):
    return ArrayObject(FloatObject(value) for value in values)


def add_markup(writer, page, annotations):
    # Duplicate pages must not share a mutable /Annots array.
    from lmmt.rendering.forms import annotations as page_annotations
    page[NameObject("/Annots")] = ArrayObject(page_annotations(page))
    for annotation in annotations:
        data = element_data(annotation)
        corners = [local_to_pdf(data,x,y) for x,y in (
            (0,0),(data["width"],0),(0,data["height"]),(data["width"],data["height"]))]
        left, bottom = min(p[0] for p in corners), min(p[1] for p in corners)
        right, top = max(p[0] for p in corners), max(p[1] for p in corners)
        rgb = [int(data["color"][i:i+2],16)/255 for i in (1,3,5)]
        blend = "/Multiply" if annotation.kind == "highlight" else "/Normal"
        state = DictionaryObject({
            NameObject("/Type"): NameObject("/ExtGState"),
            NameObject("/ca"): FloatObject(data.get("opacity",1)),
            NameObject("/CA"): FloatObject(data.get("opacity",1)),
            NameObject("/BM"): NameObject(blend),
        })
        def point(x,y):
            px,py = local_to_pdf(data,x,y)
            return px-left, py-bottom
        def fmt(values):
            return " ".join(f"{v:.6f}" for v in values)
        commands = ["q /GS gs", fmt(rgb)+" rg", fmt(rgb)+" RG"]
        item = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Highlight" if annotation.kind == "highlight" else "/Ink"),
            NameObject("/Rect"): numbers((left,bottom,right,top)),
            NameObject("/C"): numbers(rgb),
            NameObject("/CA"): FloatObject(data.get("opacity",1)),
            NameObject("/F"): NumberObject(4),
            NameObject("/NM"): TextStringObject(annotation.id),
        })
        if annotation.kind == "highlight":
            quads = [[local_to_pdf(data,q[i],q[i+1]) for i in range(0,8,2)] for q in data["quads"]]
            item[NameObject("/QuadPoints")] = numbers(v for q in quads for p in q for v in p)
            item[NameObject("/Contents")] = TextStringObject(data.get("text", ""))
            item[NameObject("/BM")] = NameObject("/Multiply")
            for quad in data["quads"]:
                for pos, i in enumerate((0,2,6,4)):
                    commands.append(fmt(point(quad[i],quad[i+1]))+(" m" if pos == 0 else " l"))
                commands.append("h")
            commands.append("f")
        else:
            item[NameObject("/InkList")] = ArrayObject([numbers(
                v for p in sampled_smooth_points(data["points"]) for v in local_to_pdf(data,*p))])
            item[NameObject("/BS")] = DictionaryObject({
                NameObject("/W"): FloatObject(data["stroke_width"]), NameObject("/S"): NameObject("/S")})
            commands.extend((f'{data["stroke_width"]:.6f} w', "1 J 1 j"))
            for command in smooth_commands(data["points"]):
                values = [v for i in range(1,len(command),2) for v in point(command[i],command[i+1])]
                commands.append(fmt(values)+" "+{"M":"m","L":"l","C":"c"}[command[0]])
            commands.append("S")
        commands.append("Q")
        appearance = DecodedStreamObject()
        appearance.set_data("\n".join(commands).encode("ascii"))
        appearance.update({
            NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
            NameObject("/FormType"): NumberObject(1),
            NameObject("/BBox"): numbers((0,0,right-left,top-bottom)),
            NameObject("/Resources"): DictionaryObject({
                NameObject("/ExtGState"): DictionaryObject({NameObject("/GS"): state})}),
        })
        item[NameObject("/AP")] = DictionaryObject({NameObject("/N"): writer._add_object(appearance)})
        writer.add_annotation(page, item)
