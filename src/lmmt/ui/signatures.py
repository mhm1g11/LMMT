"""Saved-signature library: pick, draw, import, rename and delete named signatures."""
from PySide6.QtCore import Qt, QSize, QPointF, QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QIcon, QImage, QPainter, QPainterPath, QPen, QColor
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton,
    QDialogButtonBox, QFileDialog, QMessageBox, QInputDialog, QLabel, QWidget,
)

INK = QColor("#1b1f24")
PEN_WIDTH = 3.0
EXPORT_SCALE = 3


class SignaturePad(QWidget):
    """Freehand signature input; strokes are widget-space point lists."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.strokes = []
        self.setMinimumSize(420, 160)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background:#ffffff;border:1px solid #c9ced3;")
        self.changed = None

    def is_empty(self):
        return not any(self.strokes)

    def clear(self):
        self.strokes = []
        self._notify()

    def add_stroke(self, points):
        points = [QPointF(p) for p in points]
        if points:
            self.strokes.append(points)
            self._notify()

    def _notify(self):
        self.update()
        if self.changed:
            self.changed()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.strokes.append([event.position()])
            self._notify()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton and self.strokes:
            self.strokes[-1].append(event.position())
            self.update()

    def path(self):
        path = QPainterPath()
        for stroke in self.strokes:
            path.moveTo(stroke[0])
            if len(stroke) == 1:
                path.lineTo(stroke[0] + QPointF(.01, .01))  # a dot
            for point in stroke[1:]:
                path.lineTo(point)
        return path

    def _pen(self):
        pen = QPen(INK, PEN_WIDTH)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return pen

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(self._pen())
        painter.drawPath(self.path())
        painter.end()

    def png_bytes(self):
        """Transparent PNG cropped to the strokes, at EXPORT_SCALE for print sharpness."""
        if self.is_empty():
            raise ValueError("Draw a signature first")
        margin = PEN_WIDTH
        bounds = self.path().boundingRect().adjusted(-margin, -margin, margin, margin)
        width = max(1, round(bounds.width() * EXPORT_SCALE))
        height = max(1, round(bounds.height() * EXPORT_SCALE))
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(EXPORT_SCALE, EXPORT_SCALE)
        painter.translate(-bounds.topLeft())
        painter.setPen(self._pen())
        painter.drawPath(self.path())
        painter.end()
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        buffer.close()
        return bytes(data)


class SignaturePadDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Draw signature")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sign with the mouse, trackpad or pen."))
        self.pad = SignaturePad()
        layout.addWidget(self.pad, 1)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        clear = self.buttons.addButton("Clear", QDialogButtonBox.ButtonRole.ResetRole)
        clear.clicked.connect(self.pad.clear)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.pad.changed = self._update_buttons
        self._update_buttons()

    def _update_buttons(self):
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(not self.pad.is_empty())


class SignatureDialog(QDialog):
    """Choose a saved signature. After accept, path is the stored PNG to insert and
    original_path the user's imported file (if any), for export overwrite protection."""

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.path = None
        self.original_path = None
        self.setWindowTitle("Signatures")
        self.resize(420, 380)
        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.setIconSize(QSize(160, 64))
        self.list_widget.itemDoubleClicked.connect(lambda item: self.use_selected())
        self.list_widget.currentItemChanged.connect(lambda *_: self._update_buttons())
        layout.addWidget(self.list_widget)
        self.empty_label = QLabel("No saved signatures yet. Draw one or import an image.")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)
        row = QHBoxLayout()
        self.draw_button = QPushButton("Draw...")
        self.draw_button.clicked.connect(self.draw_signature)
        self.import_button = QPushButton("Import PNG / JPG...")
        self.import_button.clicked.connect(self.import_signature)
        self.rename_button = QPushButton("Rename...")
        self.rename_button.clicked.connect(self.rename_selected)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self.delete_selected)
        for button in (self.draw_button, self.import_button, self.rename_button, self.delete_button):
            row.addWidget(button)
        layout.addLayout(row)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Use")
        self.buttons.accepted.connect(self.use_selected)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.reload()

    def reload(self, select_id=None):
        current = select_id if select_id is not None else self.selected_id()
        self.list_widget.clear()
        for entry in self.store.entries():
            item = QListWidgetItem(QIcon(str(entry.path)), entry.name)
            item.setData(Qt.ItemDataRole.UserRole, entry.id)
            item.setData(Qt.ItemDataRole.UserRole + 1, str(entry.path))
            item.setToolTip(f"{entry.name} (from an earlier version)" if entry.legacy else entry.name)
            self.list_widget.addItem(item)
            if entry.id == current:
                self.list_widget.setCurrentItem(item)
        if self.list_widget.count() and self.list_widget.currentItem() is None:
            self.list_widget.setCurrentRow(0)
        self.empty_label.setVisible(self.list_widget.count() == 0)
        self._update_buttons()

    def selected_id(self):
        item = self.list_widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _update_buttons(self):
        selected = self.list_widget.currentItem() is not None
        for button in (self.rename_button, self.delete_button,
                       self.buttons.button(QDialogButtonBox.StandardButton.Ok)):
            button.setEnabled(selected)

    def _ask_name(self, title, default):
        """One name prompt; None when cancelled."""
        name, ok = QInputDialog.getText(self, title, "Name:", text=default)
        return name if ok else None

    def _save_named(self, title, save):
        """Ask for a name and call save(name) until it succeeds or the user cancels."""
        default = self.store.default_name()
        while True:
            name = self._ask_name(title, default)
            if name is None:
                return None
            try:
                return save(name)
            except ValueError as error:
                QMessageBox.warning(self, "Could not save signature", str(error))
                default = name
            except OSError as error:
                QMessageBox.warning(self, "Could not save signature", str(error))
                return None

    def draw_signature(self):
        pad = SignaturePadDialog(self)
        if pad.exec() != QDialog.DialogCode.Accepted or pad.pad.is_empty():
            return
        data = pad.pad.png_bytes()
        stored = self._save_named("Save signature", lambda name: self.store.add_png(data, name))
        if stored is not None:
            self.path = str(stored)
            self.original_path = None
            self.accept()

    def import_signature(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import signature", "", "Images (*.png *.jpg *.jpeg)")
        if not path:
            return
        try:
            from lmmt.editing.assets import image_snapshot
            image_snapshot(path)  # validate before asking for a name
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not import signature", str(error))
            return
        stored = self._save_named("Save signature", lambda name: self.store.add(path, name))
        if stored is not None:
            self.path = str(stored)
            self.original_path = path
            self.accept()

    def rename_selected(self):
        signature_id = self.selected_id()
        if signature_id is None:
            return
        default = self.list_widget.currentItem().text()
        while True:
            name, ok = QInputDialog.getText(self, "Rename signature", "Name:", text=default)
            if not ok:
                return
            try:
                self.store.rename(signature_id, name)
            except ValueError as error:
                QMessageBox.warning(self, "Could not rename signature", str(error))
                default = name
                continue
            except (OSError, KeyError) as error:
                QMessageBox.warning(self, "Could not rename signature", str(error))
            break
        self.reload(signature_id)

    def delete_selected(self):
        item = self.list_widget.currentItem()
        if item is None:
            return
        answer = QMessageBox.question(
            self, "Delete signature", f'Delete the saved signature "{item.text()}"?\n'
            "Signatures already placed in documents are not affected.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        row = self.list_widget.currentRow()
        try:
            self.store.delete(item.data(Qt.ItemDataRole.UserRole))
        except (OSError, KeyError) as error:
            QMessageBox.warning(self, "Could not delete signature", str(error))
        self.reload("")
        if self.list_widget.count():
            self.list_widget.setCurrentRow(min(row, self.list_widget.count() - 1))

    def use_selected(self):
        item = self.list_widget.currentItem()
        if item:
            self.path = item.data(Qt.ItemDataRole.UserRole + 1)
            self.accept()
