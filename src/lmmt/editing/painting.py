"""One Qt text/image painter shared by the interactive overlay and vector export."""
import base64
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QColor, QImage, QTextDocument, QTextOption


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
    if kind == "text":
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
