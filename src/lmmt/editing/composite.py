"""Compose page elements into a QImage thumbnail, without any GUI pixmaps."""
from PySide6.QtGui import QPainter, QTransform
from lmmt.editing.elements import element_data
from lmmt.editing.painting import paint_element, paint_order, paint_decorations


def composite_image(image, geometry, annotations, decorations=()):
    image = image.copy()
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = geometry.size
        painter.scale(image.width()/w, image.height()/h)
        painter.save()
        painter.setTransform(QTransform(*geometry.scene_matrix()), True)
        for annotation in paint_order(annotations):
            data = element_data(annotation)
            painter.save()
            painter.translate(data["x"], -data["y"])
            painter.rotate(-data["angle"])
            paint_element(painter, annotation.kind, data)
            painter.restore()
        painter.restore()
        paint_decorations(painter, w, h, decorations)
    finally:
        painter.end()
    return image
