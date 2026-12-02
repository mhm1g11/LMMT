"""One Qt text/image painter shared by the interactive overlay and vector export."""
import base64
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QColor, QImage, QTextDocument, QTextOption, QPainterPath, QPainter, QPen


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
    document.setTextWidth(data["width"] * 64)
    cursor = document.rootFrame().firstCursorPosition()
    cursor.select(cursor.SelectionType.Document)
    fmt = cursor.charFormat()
    fmt.setForeground(QColor(data["color"]))
    cursor.mergeCharFormat(fmt)
    return document


def paint_element(painter, kind, data, document=None, image=None):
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
    elif kind == "text":
        document = document or text_document(data)
        # 64 layout units per PDF unit support fractional sizes on any paint device.
        painter.scale(1/64, 1/64)
        document.drawContents(painter, QRectF(0, 0, data["width"]*64, data["height"]*64))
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
