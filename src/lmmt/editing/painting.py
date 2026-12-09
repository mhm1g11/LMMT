"""One Qt text/image painter shared by the interactive overlay and vector export."""
import base64
import math
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QColor, QImage, QTextDocument, QTextOption, QPainterPath, QPainter, QPen


NOTE_PADDING = 11
NOTE_RADIUS = 6
NOTE_INSET = (3, 2, 3, 7)  # left, top, right, bottom: room for the shadow


def text_document(data):
    document = QTextDocument()
    document.setDocumentMargin(0)
    font = QFont()
    font.setFamilies([data["font"], "Arial"])
    font.setBold(data.get("bold", False))
    font.setItalic(data.get("italic", False))
    font.setPixelSize(round(data["size"] * 64))
    document.setDefaultFont(font)
    # Fixed sub-point pixel metrics avoid screen/printer DPI changing text layout.
    option = document.defaultTextOption()
    option.setAlignment({"left": Qt.AlignmentFlag.AlignLeft,
                         "center": Qt.AlignmentFlag.AlignHCenter,
                         "right": Qt.AlignmentFlag.AlignRight}[data["align"]])
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    document.setDefaultTextOption(option)
    document.setPlainText(data["text"])
    padding = NOTE_PADDING if "fill" in data else 0
    document.setTextWidth(max(1, data["width"] - 2*padding) * 64)
    cursor = document.rootFrame().firstCursorPosition()
    cursor.select(cursor.SelectionType.Document)
    fmt = cursor.charFormat()
    fmt.setForeground(QColor(data["color"]))
    cursor.mergeCharFormat(fmt)
    return document


def note_paper(data):
    """The sheet itself, inset so its soft shadow stays inside the element box."""
    left, top, right, bottom = NOTE_INSET
    return QRectF(left, top, max(1, data["width"]-left-right), max(1, data["height"]-top-bottom))


def paint_note_paper(painter, data):
    """Soft pastel sheet with rounded corners and a gentle layered shadow."""
    paper = note_paper(data)
    painter.setPen(Qt.PenStyle.NoPen)
    for grow, alpha in ((3.0, 9), (2.0, 13), (1.0, 18)):
        painter.setBrush(QColor(0, 0, 0, alpha))
        painter.drawRoundedRect(paper.adjusted(-grow*.6, grow*.2, grow*.6, grow*1.4), NOTE_RADIUS+grow, NOTE_RADIUS+grow)
    painter.setBrush(QColor(data["fill"]))
    painter.drawRoundedRect(paper, NOTE_RADIUS, NOTE_RADIUS)


def paint_element(painter, kind, data, document=None, image=None, text=True):
    painter.save()
    painter.setOpacity(painter.opacity() * data.get("opacity", 1))
    rect = QRectF(0, 0, data["width"], data["height"])
    painter.setClipRect(rect)
    if kind == "highlight":
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        painter.fillPath(markup_path(kind, data), QColor(data["color"]))
    elif kind == "ink":
        pen = QPen(QColor(data["color"]), data["stroke_width"],
                   Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(markup_path(kind, data))
    elif kind == "field":
        paint_field(painter, data)
    elif kind == "text":
        document = document or text_document(data)
        padding = 0
        if "fill" in data:
            padding = NOTE_PADDING
            paint_note_paper(painter, data)
            painter.translate(padding, padding)
        if text:
            # 64 layout units per PDF unit support fractional sizes on any paint device.
            painter.scale(1/64, 1/64)
            document.drawContents(painter, QRectF(0, 0, max(1, data["width"]-2*padding)*64,
                                                  max(1, data["height"]-2*padding)*64))
    else:
        image = image if image is not None else QImage.fromData(base64.b64decode(data["image_base64"]))
        if image.isNull():
            raise ValueError("Invalid image data")
        painter.drawImage(rect, image)
    painter.restore()


def markup_path(kind, data):
    path = QPainterPath()
    if kind == "highlight":
        for quad in data["quads"]:
            path.moveTo(quad[0],quad[1])
            for i in (2,6,4):
                path.lineTo(quad[i],quad[i+1])
            path.closeSubpath()
    else:
        from lmmt.editing.markup import smooth_commands
        for command in smooth_commands(data["points"]):
            {"M":path.moveTo, "L":path.lineTo, "C":path.cubicTo}[command[0]](*command[1:])
    return path


def paint_order(annotations):
    """Native PDF annotations render above page content, including inserted overlays."""
    return tuple(a for a in annotations if a.kind not in ("highlight","ink")) + tuple(
        a for a in annotations if a.kind in ("highlight","ink"))


def paint_decorations(painter, width, height, decorations):
    """Paint a watermark and page number in visible-page points (top-left origin).

    Shared by the preview, thumbnails and vector export so all three agree.
    """
    if not decorations:
        return
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QFontMetricsF
    label, numbers, watermark = decorations

    def outline(text, size, bold=False):
        # Lay out at 64x and scale down for sizes independent of device DPI.
        font = QFont()
        font.setFamilies(["Helvetica", "Arial"])
        font.setBold(bold)
        font.setPixelSize(round(size*64))
        font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        return font, QFontMetricsF(font).horizontalAdvance(text)/64

    def draw(text, font, x, y, color):
        painter.save()
        painter.translate(x, y)
        painter.scale(1/64, 1/64)
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(QPointF(0, 0), text)
        painter.restore()

    if watermark is not None:
        angle = math.degrees(math.atan2(height, width)) if watermark.diagonal else 0
        span = math.hypot(width, height)*.7 if watermark.diagonal else width*.8
        _, unit = outline(watermark.text, 100, True)
        size = min(100*span/max(unit, 1), min(width, height)*.25)
        font, advance = outline(watermark.text, size, True)
        painter.save()
        painter.setOpacity(painter.opacity()*watermark.opacity)
        painter.translate(width/2, height/2)
        painter.rotate(-angle)
        draw(watermark.text, font, -advance/2, size*.35, watermark.color)
        painter.restore()
    if label is not None:
        font, advance = outline(label, numbers.size)
        margin = min(28, width*.08, height*.08)
        vertical, horizontal = numbers.position.split("-")
        x = {"left": margin, "center": (width-advance)/2, "right": width-margin-advance}[horizontal]
        y = margin+numbers.size*.8 if vertical == "top" else height-margin
        draw(label, font, x, y, "#000000")


FIELD_FILL, FIELD_EDGE, FIELD_LABEL = "#dbe9ff", "#5a7fc0", "#5a6b85"


def paint_field(painter, data):
    """How an added form field looks while it is being placed (not in the saved PDF)."""
    from PySide6.QtGui import QFont
    rect = QRectF(0, 0, data["width"], data["height"])
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(FIELD_EDGE), .8, Qt.PenStyle.DashLine))
    painter.setBrush(QColor(FIELD_FILL))
    kind = data["field_type"]
    if kind == "check":
        side = min(rect.width(), rect.height())
        box = QRectF(0, 0, side, side)
        box.moveCenter(rect.center())
        painter.drawRect(box.adjusted(.4, .4, -.4, -.4))
        return
    painter.drawRect(rect.adjusted(.4, .4, -.4, -.4))
    font = QFont("Helvetica")
    font.setPixelSize(max(1, round(min(10, data["height"]*.55))))
    font.setItalic(True)
    painter.setFont(font)
    painter.setPen(QColor(FIELD_LABEL))
    label = data["name"]
    if kind == "choice":
        label += "  \u25be"
        if data.get("options"):
            label += "  " + ", ".join(data["options"][:3])
    flags = Qt.AlignmentFlag.AlignLeft | (Qt.AlignmentFlag.AlignTop if data.get("multiline")
                                          else Qt.AlignmentFlag.AlignVCenter)
    painter.drawText(rect.adjusted(3, 2, -3, -2), int(flags), label)
