"""Interactive PDF-coordinate overlay; the base page remains a cached raster preview."""
import base64
from PySide6.QtCore import Qt, QRectF, Signal, Slot
from PySide6.QtGui import QPainter, QPen, QColor, QTransform, QPixmap, QImage, QFont
from PySide6.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsObject, QGraphicsItem, QDialog,
    QVBoxLayout, QHBoxLayout, QTextEdit, QFontComboBox, QDoubleSpinBox, QComboBox,
    QPushButton, QColorDialog, QDialogButtonBox,
)
from lmmt.editing.elements import element_data
from lmmt.editing.painting import paint_element, text_document


class TextDialog(QDialog):
    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Text")
        self.resize(420, 270)
        self.color = data["color"]
        self.bold_value = data.get("bold", False)
        self.italic_value = data.get("italic", False)
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.family = QFontComboBox()
        self.family.setCurrentFont(QFont(data["font"]))
        self.size_box = QDoubleSpinBox()
        self.size_box.setRange(1, 512)
        self.size_box.setValue(data["size"])
        self.size_box.setSuffix(" pt")
        self.alignment = QComboBox()
        self.alignment.addItems(["left", "center", "right"])
        self.alignment.setCurrentText(data["align"])
        self.color_button = QPushButton("Colour")
        self.color_button.clicked.connect(self.choose_color)
        for widget in (self.family, self.size_box, self.alignment, self.color_button):
            controls.addWidget(widget)
        layout.addLayout(controls)
        self.text = QTextEdit()
        self.text.setAcceptRichText(False)
        self.text.setPlainText(data["text"])
        layout.addWidget(self.text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.color), self, "Text colour")
        if color.isValid():
            self.color = color.name()

    def properties(self):
        return dict(text=self.text.toPlainText(), font=self.family.currentFont().family(),
                    size=self.size_box.value(), color=self.color, align=self.alignment.currentText(),
                    bold=self.bold_value, italic=self.italic_value)


class ElementItem(QGraphicsObject):
    def __init__(self, annotation, canvas, parent):
        super().__init__(parent)
        self.annotation = annotation
        self.data = element_data(annotation)
        self.canvas = canvas
        self.document = text_document(self.data) if annotation.kind == "text" else None
        self.image = (QImage.fromData(base64.b64decode(self.data["image_base64"]))
                      if annotation.kind != "text" else None)
        self.setPos(self.data["x"], -self.data["y"])
        self.setRotation(-self.data["angle"])
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
                      QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
                      QGraphicsItem.GraphicsItemFlag.ItemIsFocusable)
        self.setAcceptHoverEvents(True)
        self.resizing = False
        self.before = None

    def boundingRect(self):
        return QRectF(0, 0, self.data["width"], self.data["height"]).adjusted(-2, -2, 2, 2)

    def paint(self, painter, option, widget=None):
        paint_element(painter, self.annotation.kind, self.data, self.document, self.image)
        if self.isSelected():
            pen = QPen(QColor("#3979ba"))
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(0, 0, self.data["width"], self.data["height"]))
            painter.fillRect(self.handle_rect(), QColor("#3979ba"))

    def handle_rect(self):
        size = 8 / max(.05, self.canvas.transform().m11())
        return QRectF(self.data["width"]-size, self.data["height"]-size, size, size)

    def hoverMoveEvent(self, event):
        self.setCursor(Qt.CursorShape.SizeFDiagCursor if self.isSelected()
                       and self.handle_rect().contains(event.pos()) else Qt.CursorShape.SizeAllCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        self.before = (self.pos().x(), self.pos().y(), self.data["width"], self.data["height"])
        self.resizing = self.isSelected() and self.handle_rect().adjusted(-3, -3, 3, 3).contains(event.pos())
        if self.resizing:
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.resizing:
            self.prepareGeometryChange()
            width, height = max(8., event.pos().x()), max(8., event.pos().y())
            if self.annotation.kind != "text":
                ratio = self.before[2] / self.before[3]
                width = max(width, height * ratio)
                height = width / ratio
            self.data["width"], self.data["height"] = width, height
            if self.document:
                self.document.setTextWidth(width * 64)
            self.update()
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if not self.resizing:
            super().mouseReleaseEvent(event)
        self.resizing = False
        after = (self.pos().x(), self.pos().y(), self.data["width"], self.data["height"])
        if self.before is not None and after != self.before:
            # Commit after the event unwinds: syncing replaces scene items.
            from PySide6.QtCore import QTimer
            page_id, element_id = self.canvas.page_id, self.annotation.id
            changes = dict(x=after[0], y=-after[1], width=after[2], height=after[3])
            QTimer.singleShot(0, lambda: self.canvas.changed.emit(page_id, element_id, changes))

    def mouseDoubleClickEvent(self, event):
        if self.annotation.kind == "text":
            from PySide6.QtCore import QTimer
            page_id, element_id, data = self.canvas.page_id, self.annotation.id, dict(self.data)
            QTimer.singleShot(0, lambda: self.canvas.edit_text(page_id, element_id, data))
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class PageCanvas(QGraphicsView):
    selection_changed = Signal()
    changed = Signal(str, str, object)
    insert_requested = Signal(str, float, float)
    delete_requested = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.scene().selectionChanged.connect(self._selection_changed)
        self.setFrameShape(self.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.page_id = None
        self.geometry = None
        self.base_pixmap = None
        self.overlay = None
        self.elements = {}
        self.mode = "select"
        self.annotation_state = None
        self.setText("Import files to begin")

    @Slot()
    def _selection_changed(self):
        self.selection_changed.emit()

    def closeEvent(self, event):
        self.scene().blockSignals(True)
        super().closeEvent(event)

    def showEvent(self, event):
        self.scene().blockSignals(False)
        super().showEvent(event)

    def clear(self):
        self.scene().clear()
        self.elements = {}
        self.overlay = None
        self.page_id = None
        self.geometry = None
        self.base_pixmap = None
        self.annotation_state = None

    def setText(self, text):
        self.clear()
        self.scene().addText(text)
        self.resetTransform()
        self.setSceneRect(0, 0, 360, 60)
        self.resize(360, 60)

    def pixmap(self):
        return self.base_pixmap

    def adjustSize(self):
        pass  # The rendered page sets an exact widget size inside the outer scroll area.

    def set_page(self, image, geometry, page):
        selected = self.selected_element_id() if self.page_id == page.id else None
        self.clear()
        self.page_id = page.id
        self.geometry = geometry
        self.base_pixmap = QPixmap.fromImage(image)
        w, h = geometry.size
        background = self.scene().addPixmap(self.base_pixmap)
        dpr = image.devicePixelRatio()
        logical_width, logical_height = image.width()/dpr, image.height()/dpr
        background.setTransform(QTransform.fromScale(w/logical_width, h/logical_height))
        background.setZValue(-1)
        self.setSceneRect(0, 0, w, h)
        self.setTransform(QTransform.fromScale(logical_width/w, logical_height/h))
        self.resize(round(logical_width), round(logical_height))
        self.refresh_elements(page)
        if selected in self.elements:
            self.elements[selected].setSelected(True)

    def refresh_elements(self, page):
        if self.page_id != page.id or self.geometry is None:
            return
        if self.annotation_state == page.annotations:
            return
        selected = self.selected_element_id()
        if self.overlay is not None:
            self.scene().removeItem(self.overlay)
        from PySide6.QtWidgets import QGraphicsRectItem
        self.overlay = QGraphicsRectItem()
        self.overlay.setPen(Qt.PenStyle.NoPen)
        self.overlay.setTransform(QTransform(*self.geometry.scene_matrix()))
        self.scene().addItem(self.overlay)
        self.elements = {}
        for annotation in page.annotations:
            try:
                item = ElementItem(annotation, self, self.overlay)
            except ValueError:
                continue
            self.elements[annotation.id] = item
            item.setSelected(annotation.id == selected)
        self.annotation_state = page.annotations

    def selected_element_id(self):
        return next((item.annotation.id for item in self.scene().selectedItems()
                     if isinstance(item, ElementItem)), None)

    def delete_selected(self):
        element_id = self.selected_element_id()
        if self.page_id and element_id:
            self.delete_requested.emit(self.page_id, element_id)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected()
            event.accept()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self.mode != "select" and self.geometry and event.button() == Qt.MouseButton.LeftButton:
            point = self.mapToScene(event.position().toPoint())
            w, h = self.geometry.size
            if 0 <= point.x() <= w and 0 <= point.y() <= h:
                x, y = self.geometry.to_pdf(point.x(), point.y())
                self.insert_requested.emit(self.page_id, x, y)
                event.accept()
                return
        super().mousePressEvent(event)

    def edit_text(self, page_id, element_id, data):
        dialog = TextDialog(data, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.changed.emit(page_id, element_id, dialog.properties())
