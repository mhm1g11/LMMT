"""Drag/drop list widgets: the model owns order, never Qt's internal row mutation."""
import json
from lmmt.branding import ACCENT
from lmmt.ui.theme import color
from PySide6.QtCore import Qt, QMimeData
from PySide6.QtGui import QDrag, QPainter, QPen, QColor
from PySide6.QtWidgets import QListWidget, QAbstractItemView, QLabel


class OrganisationList(QListWidget):
    def __init__(self, move_items, mime_type):
        super().__init__()
        self.move_items = move_items
        self.mime_type = mime_type
        self.drop_row = None
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def startDrag(self, actions):
        ids = [self.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.count())
               if self.item(i).isSelected() and self.item(i).data(Qt.ItemDataRole.UserRole)]
        if not ids:
            return
        data = QMimeData()
        data.setData(self.mime_type, json.dumps(ids).encode())
        drag = QDrag(self)
        drag.setMimeData(data)
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event):
        if event.source() is self and event.mimeData().hasFormat(self.mime_type):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)
        if event.source() is self and event.mimeData().hasFormat(self.mime_type):
            position = event.position().toPoint()
            item = self.itemAt(position)
            self.drop_row = self.row(item) if item else self.count()
            if item and position.y() > self.visualItemRect(item).center().y():
                self.drop_row += 1
            bar = self.verticalScrollBar()
            if position.y() < 24:
                bar.setValue(bar.value() - bar.singleStep())
            elif position.y() > self.viewport().height() - 24:
                bar.setValue(bar.value() + bar.singleStep())
            self.viewport().update()

    def dragLeaveEvent(self, event):
        self.drop_row = None
        self.viewport().update()
        event.accept()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.drop_row is not None:
            if self.drop_row < self.count():
                y = self.visualItemRect(self.item(self.drop_row)).top()
            elif self.count():
                y = self.visualItemRect(self.item(self.count() - 1)).bottom()
            else:
                y = 1
            painter = QPainter(self.viewport())
            painter.setPen(QPen(QColor(color(ACCENT)), 2))
            painter.drawLine(2, y, self.viewport().width() - 2, y)
            painter.end()

    def dropEvent(self, event):
        if event.source() is not self or not event.mimeData().hasFormat(self.mime_type):
            event.ignore()
            return
        position = event.position().toPoint()
        item = self.itemAt(position)
        row = self.row(item) if item else self.count()
        if item and position.y() > self.visualItemRect(item).center().y():
            row += 1
        # Translate view rows (which may include pending import rows) to model positions.
        index = sum(bool(self.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(row))
        ids = json.loads(bytes(event.mimeData().data(self.mime_type)))
        self.drop_row = None
        self.move_items(ids, index)
        self.viewport().update()
        event.acceptProposedAction()


class SourceList(OrganisationList):
    def __init__(self, import_files, move_items):
        super().__init__(move_items, "application/x-lmmt-sources")
        self.import_files = import_files

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self.import_files([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class DropZone(QLabel):
    def __init__(self, choose_files, import_files):
        super().__init__("Drag & drop files or click here to import")
        self.setObjectName("dropZone")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Import files")
        self.choose_files, self.import_files = choose_files, import_files

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.choose_files()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.choose_files()
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            self.import_files([u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])
            event.acceptProposedAction()
