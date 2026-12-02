"""Create a vector PDF overlay with Qt; merge it into the source using pypdf."""
from io import BytesIO
from PySide6.QtCore import QBuffer, QIODevice, QSizeF, QMarginsF
from PySide6.QtGui import QGuiApplication, QPdfWriter, QPageSize, QPageLayout, QPainter
from pypdf import PdfReader, Transformation
from lmmt.editing.elements import element_data
from lmmt.editing.painting import paint_element


def embed_elements(output, annotations):
    if QGuiApplication.instance() is None:
        raise RuntimeError("Element export requires the application's Qt GUI session")
    crop, media = output.cropbox, output.mediabox
    left, bottom = max(float(crop.left), float(media.left)), max(float(crop.bottom), float(media.bottom))
    right, top = min(float(crop.right), float(media.right)), min(float(crop.top), float(media.top))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.ReadWrite)
    writer = QPdfWriter(buffer)
    # 720 DPI avoids integer point rounding for fractional crop dimensions.
    writer.setResolution(720)
    writer.setPageSize(QPageSize(QSizeF(right-left, top-bottom), QPageSize.Unit.Point,
                                "Overlay", QPageSize.SizeMatchPolicy.ExactMatch))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Point)
    painter = QPainter(writer)
    if not painter.isActive():
        raise RuntimeError("Could not start PDF overlay")
    try:
        painter.setRenderHint(QPainter.RenderHint.LosslessImageRendering)
        painter.scale(10, 10)
        painter.translate(-left, top)
        for annotation in annotations:
            data = element_data(annotation)
            painter.save()
            painter.translate(data["x"], -data["y"])
            painter.rotate(-data["angle"])
            paint_element(painter, annotation.kind, data)
            painter.restore()
    finally:
        painter.end()
    del writer
    overlay = PdfReader(BytesIO(bytes(buffer.data()))).pages[0]
    output.merge_transformed_page(overlay, Transformation().translate(left, bottom))
    buffer.close()
