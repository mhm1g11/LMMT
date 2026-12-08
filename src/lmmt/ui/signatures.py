"""Saved-signature library: pick, draw, import, rename and delete signatures."""
from PySide6.QtCore import Qt, QSize, QPointF, QRectF, QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QIcon, QImage, QPainter, QPainterPath, QPen, QColor
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton,
    QDialogButtonBox, QFileDialog, QMessageBox, QInputDialog, QWidget, QLabel,
    QLineEdit,
)

INK = QColor(16, 24, 40)
PEN_WIDTH = 2.5


def strokes_to_png(strokes, scale=3, pen_width=PEN_WIDTH, colour=INK, margin=6):
    """Render pen strokes (lists of (x, y) points) to a cropped transparent PNG.

    Returns PNG bytes, or None when nothing was drawn.
    """
    strokes = [list(s) for s in strokes if s]
    if not strokes:
        return None
    xs = [x for s in strokes for x, _ in s]
    ys = [y for s in strokes for _, y in s]
    pad = margin + pen_width
    bounds = QRectF(min(xs) - pad, min(ys) - pad,
                    max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad)
    image = QImage(max(1, round(bounds.width() * scale)), max(1, round(bounds.height() * scale)),
                   QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(scale, scale)
        painter.translate(-bounds.left(), -bounds.top())
        _paint_strokes(painter, strokes, pen_width, colour)
    finally:
        painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def _paint_strokes(painter, strokes, pen_width, colour):
    pen = QPen(colour, pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
               Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for stroke in strokes:
        if len(stroke) == 1:
            painter.drawPoint(QPointF(*stroke[0]))
            continue
        path = QPainterPath(QPointF(*stroke[0]))
        for point in stroke[1:]:
            path.lineTo(QPointF(*point))
        painter.drawPath(path)


class SignaturePad(QWidget):
    """A white pad that records mouse or pen strokes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.strokes = []
        self.setMinimumSize(420, 160)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_StaticContents)

    def clear(self):
        self.strokes = []
        self.update()

    def is_empty(self):
        return not self.strokes

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            p = event.position()
            self.strokes.append([(p.x(), p.y())])
            self.update()

    def mouseMoveEvent(self, event):
        if self.strokes and event.buttons() & Qt.MouseButton.LeftButton:
            p = event.position()
            self.strokes[-1].append((p.x(), p.y()))
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), Qt.GlobalColor.white)
            painter.setPen(QPen(QColor(200, 205, 212), 1, Qt.PenStyle.DashLine))
            baseline = self.height() * 0.72
            painter.drawLine(QPointF(16, baseline), QPointF(self.width() - 16, baseline))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            _paint_strokes(painter, self.strokes, PEN_WIDTH, INK)
        finally:
            painter.end()


class DrawSignatureDialog(QDialog):
    def __init__(self, parent=None, default_name=""):
        super().__init__(parent)
        self.setWindowTitle("Draw signature")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sign with your mouse, trackpad or pen."))
        self.pad = SignaturePad()
        layout.addWidget(self.pad, 1)
        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Name"))
        self.name_edit = QLineEdit(default_name)
        name_row.addWidget(self.name_edit, 1)
        layout.addLayout(name_row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        clear = buttons.addButton("Clear", QDialogButtonBox.ButtonRole.ResetRole)
        clear.clicked.connect(self.pad.clear)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def png_bytes(self):
        return strokes_to_png(self.pad.strokes)

    def name(self):
        return self.name_edit.text().strip()

    def save(self):
        if self.pad.is_empty():
            QMessageBox.information(self, "Draw signature", "Draw your signature first.")
            return
        self.accept()


class SignatureDialog(QDialog):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.path = None
        self.original_path = None
        self.setWindowTitle("Saved signatures")
        self.resize(420, 380)
        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.setIconSize(QSize(160, 64))
        # Signatures are dark ink, so their list stays paper-white in both themes.
        self.list_widget.setStyleSheet(
            "QListWidget { background: white; color: #30343a; }"
            "QListWidget::item:selected { background: #d5e7e9; color: #252a31; }")
        self.list_widget.itemDoubleClicked.connect(lambda item: self.use_selected())
        self.list_widget.currentItemChanged.connect(lambda *_: self._update_buttons())
        layout.addWidget(self.list_widget)
        self.empty_label = QLabel("No saved signatures yet. Draw one or import an image.")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)

        add_row = QHBoxLayout()
        self.draw_button = QPushButton("Draw new...")
        self.draw_button.clicked.connect(self.draw_signature)
        self.import_button = QPushButton("Import PNG / JPG...")
        self.import_button.clicked.connect(self.import_signature)
        add_row.addWidget(self.draw_button)
        add_row.addWidget(self.import_button)
        layout.addLayout(add_row)

        manage_row = QHBoxLayout()
        self.rename_button = QPushButton("Rename...")
        self.rename_button.clicked.connect(self.rename_selected)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self.delete_selected)
        manage_row.addWidget(self.rename_button)
        manage_row.addWidget(self.delete_button)
        manage_row.addStretch(1)
        layout.addLayout(manage_row)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Use signature")
        self.buttons.accepted.connect(self.use_selected)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.reload()

    # -- list --------------------------------------------------------------
    def reload(self, select_id=None):
        self.list_widget.clear()
        for entry in self.store.entries():
            item = QListWidgetItem(QIcon(str(entry.path)), entry.name)
            item.setData(Qt.ItemDataRole.UserRole, str(entry.path))
            item.setData(Qt.ItemDataRole.UserRole + 1, entry.id)
            item.setToolTip(entry.name)
            self.list_widget.addItem(item)
            if entry.id == select_id:
                self.list_widget.setCurrentItem(item)
        if self.list_widget.count() and self.list_widget.currentItem() is None:
            self.list_widget.setCurrentRow(0)
        self._update_buttons()

    def selected_id(self):
        item = self.list_widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole + 1) if item else None

    def _update_buttons(self):
        has_items = self.list_widget.count() > 0
        selected = self.list_widget.currentItem() is not None
        self.list_widget.setVisible(has_items)
        self.empty_label.setVisible(not has_items)
        self.rename_button.setEnabled(selected)
        self.delete_button.setEnabled(selected)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(selected)

    def _default_name(self):
        taken = {e.name for e in self.store.entries()}
        number = len(taken) + 1
        while f"Signature {number}" in taken:
            number += 1
        return f"Signature {number}"

    # -- adding ------------------------------------------------------------
    def draw_signature(self):
        dialog = DrawSignatureDialog(self, self._default_name())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        data = dialog.png_bytes()
        if not data:
            return
        try:
            self.path = self.store.add_png_bytes(data, dialog.name())
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not save signature", str(error))
            return
        self.original_path = None
        self.accept()

    def import_signature(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import signature", "", "Images (*.png *.jpg *.jpeg)")
        if not path:
            return
        try:
            self.path = self.store.add(path)
            self.original_path = path
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not import signature", str(error))
            return
        self.accept()

    # -- managing ----------------------------------------------------------
    def rename_selected(self):
        signature_id = self.selected_id()
        if signature_id is None:
            return
        current = self.list_widget.currentItem().text()
        name, ok = QInputDialog.getText(self, "Rename signature", "Name", text=current)
        if not ok:
            return
        try:
            self.store.rename(signature_id, name)
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, "Could not rename signature", str(error))
            return
        self.reload(signature_id)

    def delete_selected(self):
        signature_id = self.selected_id()
        if signature_id is None:
            return
        name = self.list_widget.currentItem().text()
        answer = QMessageBox.question(
            self, "Delete signature",
            f"Delete “{name}” from your saved signatures?\n"
            "Signatures already placed in documents are not affected.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        row = self.list_widget.currentRow()
        try:
            self.store.delete(signature_id)
        except (OSError, KeyError) as error:
            QMessageBox.warning(self, "Could not delete signature", str(error))
            return
        self.reload()
        if self.list_widget.count():
            self.list_widget.setCurrentRow(min(row, self.list_widget.count() - 1))

    def use_selected(self):
        item = self.list_widget.currentItem()
        if item:
            self.path = item.data(Qt.ItemDataRole.UserRole)
            self.accept()
