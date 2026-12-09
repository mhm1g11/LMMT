"""Create a vector PDF overlay with Qt; merge it into the source using pypdf."""
from io import BytesIO
from PySide6.QtCore import QBuffer, QIODevice, QSizeF, QMarginsF
from PySide6.QtGui import QGuiApplication, QPdfWriter, QPageSize, QPageLayout, QPainter
from pypdf import PdfReader, Transformation
from lmmt.editing.elements import element_data
from lmmt.editing.painting import paint_element, paint_decorations
from lmmt.editing.geometry import PageGeometry


def visible_box(output):
    crop, media = output.cropbox, output.mediabox
    return (max(float(crop.left), float(media.left)), max(float(crop.bottom), float(media.bottom)),
            min(float(crop.right), float(media.right)), min(float(crop.top), float(media.top)))


def merge_vector_overlay(output, width, height, paint, transformation):
    """Paint with Qt on a width x height point page, then merge it into output."""
    if QGuiApplication.instance() is None:
        raise RuntimeError("Element export requires the application's Qt GUI session")
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.ReadWrite)
    writer = QPdfWriter(buffer)
    # 720 DPI avoids integer point rounding for fractional crop dimensions.
    writer.setResolution(720)
    writer.setPageSize(QPageSize(QSizeF(width, height), QPageSize.Unit.Point,
                                "Overlay", QPageSize.SizeMatchPolicy.ExactMatch))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Point)
    painter = QPainter(writer)
    if not painter.isActive():
        raise RuntimeError("Could not start PDF overlay")
    try:
        painter.setRenderHint(QPainter.RenderHint.LosslessImageRendering)
        painter.scale(10, 10)
        paint(painter)
    finally:
        painter.end()
    del writer
    overlay = PdfReader(BytesIO(bytes(buffer.data()))).pages[0]
    from lmmt.export.editable import add_overlay
    add_overlay(output, overlay, transformation.ctm)
    buffer.close()


def embed_elements(output, annotations):
    left, bottom, right, top = visible_box(output)

    def paint(painter):
        painter.translate(-left, top)
        for annotation in annotations:
            data = element_data(annotation)
            painter.save()
            painter.translate(data["x"], -data["y"])
            painter.rotate(-data["angle"])
            paint_element(painter, annotation.kind, data)
            painter.restore()

    merge_vector_overlay(output, right-left, top-bottom, paint,
                         Transformation().translate(left, bottom))


def embed_decorations(output, decorations):
    """Page numbers and watermark, upright as the page is displayed (after /Rotate)."""
    geometry = PageGeometry(*visible_box(output), output.rotation % 360)
    width, height = geometry.size
    # Map overlay coordinates (origin bottom-left, y up) to PDF user space.
    origin = geometry.to_pdf(0, height)
    across, up = geometry.to_pdf(1, height), geometry.to_pdf(0, height-1)
    matrix = (across[0]-origin[0], across[1]-origin[1], up[0]-origin[0], up[1]-origin[1], *origin)
    merge_vector_overlay(output, width, height,
                         lambda painter: paint_decorations(painter, width, height, decorations),
                         Transformation(matrix))
