"""Local signature library picker with image previews."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QListWidget, QListWidgetItem, QPushButton,
    QDialogButtonBox, QFileDialog, QMessageBox,
)


class SignatureDialog(QDialog):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.path = None
        self.original_path = None
        self.setWindowTitle("Signatures")
        self.resize(360, 320)
        layout = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.setIconSize(QSize(160, 64))
        self.list_widget.itemDoubleClicked.connect(lambda item: self.use_selected())
        layout.addWidget(self.list_widget)
        button = QPushButton("Import PNG / JPG...")
        button.clicked.connect(self.import_signature)
        layout.addWidget(button)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.use_selected)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.reload()

    def reload(self):
        self.list_widget.clear()
        for index, path in enumerate(self.store.list()):
            item = QListWidgetItem(QIcon(str(path)), f"Signature {index+1}")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.list_widget.addItem(item)
        if self.list_widget.count():
            self.list_widget.setCurrentRow(0)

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

    def use_selected(self):
        item = self.list_widget.currentItem()
        if item:
            self.path = item.data(Qt.ItemDataRole.UserRole)
            self.accept()
