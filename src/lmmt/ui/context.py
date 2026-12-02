"""Selection-aware controls; changes are committed through the document controller."""
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QFontComboBox, QDoubleSpinBox, QSpinBox,
    QToolButton, QComboBox, QColorDialog, QLabel,
)
from lmmt.ui.chrome import icon


class ContextToolbar(QWidget):
    changed = Signal(object)
    delete_requested = Signal()

    def __init__(self):
        super().__init__()
        self.loading = False
        self.selection_key = None
        self.setMinimumWidth(0)
        self.setFixedHeight(38)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.text_group = QWidget()
        text = QHBoxLayout(self.text_group)
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(3)
        self.font = QFontComboBox()
        self.font.setFixedWidth(150)
        self.font.setToolTip("Font")
        self.size = QDoubleSpinBox()
        self.size.setRange(1, 512)
        self.size.setSuffix(" pt")
        self.size.setFixedWidth(76)
        self.size.setKeyboardTracking(False)
        self.size.setToolTip("Font size")
        self.colour = QToolButton()
        self.colour.setIcon(icon("palette"))
        self.colour.setToolTip("Text colour")
        self.bold = QToolButton()
        self.bold.setIcon(icon("bold"))
        self.bold.setCheckable(True)
        self.bold.setToolTip("Bold")
        self.italic = QToolButton()
        self.italic.setIcon(icon("italic"))
        self.italic.setCheckable(True)
        self.italic.setToolTip("Italic")
        self.align = QComboBox()
        for value in ("left", "center", "right"):
            self.align.addItem(icon("align-"+value), "", value)
        self.align.setToolTip("Alignment")
        self.align.setFixedWidth(48)
        for widget in (self.font, self.size, self.colour, self.bold, self.italic, self.align):
            text.addWidget(widget)
        layout.addWidget(self.text_group)
        self.image_group = QWidget()
        image = QHBoxLayout(self.image_group)
        image.setContentsMargins(0, 0, 0, 0)
        image.setSpacing(4)
        self.opacity = QSpinBox()
        self.opacity.setRange(0, 100)
        self.opacity.setSuffix("%")
        self.opacity.setKeyboardTracking(False)
        self.opacity.setToolTip("Opacity")
        self.rotation = QDoubleSpinBox()
        self.rotation.setRange(-360, 360)
        self.rotation.setSuffix("°")
        self.rotation.setKeyboardTracking(False)
        self.rotation.setToolTip("Clockwise rotation about centre")
        image.addWidget(QLabel("Opacity"))
        image.addWidget(self.opacity)
        image.addWidget(QLabel("Rotation"))
        image.addWidget(self.rotation)
        layout.addWidget(self.image_group)
        # Reserved extension points; unavailable tools never activate these groups yet.
        self.highlight_group = QLabel("Highlight colour")
        self.drawing_group = QLabel("Stroke colour / width")
        for group in (self.highlight_group, self.drawing_group):
            group.setEnabled(False)
            layout.addWidget(group)
        self.delete = QToolButton()
        self.delete.setIcon(icon("trash-2"))
        self.delete.setToolTip("Delete selected element")
        self.delete.clicked.connect(lambda: self.delete_requested.emit())
        layout.addWidget(self.delete)
        layout.addStretch()
        self.font.currentFontChanged.connect(lambda value: self.emit_change(font=value.family()))
        self.size.valueChanged.connect(lambda value: self.emit_change(size=value))
        self.bold.toggled.connect(lambda value: self.emit_change(bold=value))
        self.italic.toggled.connect(lambda value: self.emit_change(italic=value))
        self.align.currentIndexChanged.connect(lambda value: self.emit_change(align=self.align.itemData(value)))
        self.opacity.valueChanged.connect(lambda value: self.emit_change(opacity=value/100))
        self.rotation.valueChanged.connect(lambda value: self.emit_change(view_rotation=value))
        self.colour.clicked.connect(self.choose_colour)
        self.refresh(None)

    def emit_change(self, **changes):
        if not self.loading and self.selection_key:
            self.changed.emit(changes)

    def choose_colour(self):
        colour = QColorDialog.getColor(QColor(self.current_colour), self, "Text colour")
        if colour.isValid():
            self.emit_change(color=colour.name())

    def refresh(self, annotation, data=None, geometry=None, active_tool="select"):
        self.loading = True
        self.selection_key = annotation.id if annotation else None
        kind = annotation.kind if annotation else None
        self.text_group.setVisible(kind == "text")
        self.image_group.setVisible(kind in ("image", "signature"))
        self.delete.setVisible(annotation is not None)
        self.highlight_group.setVisible(active_tool == "highlight")
        self.drawing_group.setVisible(active_tool == "draw")
        if kind == "text":
            self.font.setCurrentFont(QFont(data["font"]))
            self.size.setValue(data["size"])
            self.bold.setChecked(data.get("bold", False))
            self.italic.setChecked(data.get("italic", False))
            self.align.setCurrentIndex(self.align.findData(data["align"]))
            self.current_colour = data["color"]
            self.colour.setStyleSheet("border-bottom: 3px solid "+data["color"]+";")
        elif kind in ("image", "signature"):
            self.opacity.setValue(round(data.get("opacity", 1)*100))
            self.rotation.setValue(((geometry.rotation-data["angle"]+180) % 360)-180)
        self.loading = False
