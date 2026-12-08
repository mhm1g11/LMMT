"""Dialog for document-wide page numbers and watermark."""
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QGroupBox, QComboBox, QSpinBox,
                               QDoubleSpinBox, QCheckBox, QLineEdit, QPushButton, QDialogButtonBox,
                               QColorDialog)

from lmmt.document import PageNumbers, Watermark, NUMBER_FORMATS, NUMBER_POSITIONS


class DecorationDialog(QDialog):
    def __init__(self, numbers=None, watermark=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Page numbers and watermark")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)

        current = numbers or PageNumbers()
        self.numbers_group = QGroupBox("Add page numbers")
        self.numbers_group.setCheckable(True)
        self.numbers_group.setChecked(numbers is not None)
        form = QFormLayout(self.numbers_group)
        self.format = QComboBox()
        for value in NUMBER_FORMATS:
            self.format.addItem(value.format(page=3, total=12), value)
        self.format.setCurrentIndex(self.format.findData(current.format))
        self.position = QComboBox()
        for value in NUMBER_POSITIONS:
            vertical, horizontal = value.split("-")
            self.position.addItem(f"{vertical.title()} {horizontal.replace('center', 'centre')}", value)
        self.position.setCurrentIndex(self.position.findData(current.position))
        self.start = QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setValue(current.start)
        self.size = QDoubleSpinBox()
        self.size.setRange(4, 72)
        self.size.setSuffix(" pt")
        self.size.setValue(current.size)
        self.skip_first = QCheckBox("Leave the first page unnumbered")
        self.skip_first.setChecked(current.skip_first)
        form.addRow("Style", self.format)
        form.addRow("Position", self.position)
        form.addRow("Start at", self.start)
        form.addRow("Size", self.size)
        form.addRow(self.skip_first)
        layout.addWidget(self.numbers_group)

        self.watermark_group = QGroupBox("Add a watermark")
        self.watermark_group.setCheckable(True)
        self.watermark_group.setChecked(watermark is not None)
        form = QFormLayout(self.watermark_group)
        self.text = QLineEdit(watermark.text if watermark else "DRAFT")
        self.text.setMaxLength(100)
        self.color = watermark.color if watermark else "#808080"
        self.color_button = QPushButton("Choose colour...")
        self.color_button.clicked.connect(self.choose_color)
        self.opacity = QSpinBox()
        self.opacity.setRange(5, 100)
        self.opacity.setSuffix(" %")
        self.opacity.setValue(round((watermark.opacity if watermark else .25)*100))
        self.diagonal = QCheckBox("Diagonal")
        self.diagonal.setChecked(watermark.diagonal if watermark else True)
        form.addRow("Text", self.text)
        form.addRow("Colour", self.color_button)
        form.addRow("Opacity", self.opacity)
        form.addRow(self.diagonal)
        layout.addWidget(self.watermark_group)
        self._show_color()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _show_color(self):
        self.color_button.setStyleSheet("border-bottom: 3px solid " + self.color + ";")

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.color), self, "Watermark colour")
        if color.isValid():
            self.color = color.name()
            self._show_color()

    def values(self):
        """(PageNumbers or None, Watermark or None) as currently chosen."""
        numbers = watermark = None
        if self.numbers_group.isChecked():
            numbers = PageNumbers(self.format.currentData(), self.position.currentData(),
                                  self.start.value(), self.skip_first.isChecked(), self.size.value())
        if self.watermark_group.isChecked() and self.text.text().strip():
            watermark = Watermark(self.text.text().strip(), self.color,
                                  self.opacity.value()/100, self.diagonal.isChecked())
        return numbers, watermark
