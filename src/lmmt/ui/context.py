"""Selection-aware controls; changes are committed through the document controller."""
from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QFontComboBox, QDoubleSpinBox, QSpinBox,
    QToolButton, QComboBox, QColorDialog, QLabel, QSlider,
)
from lmmt.ui.chrome import icon


class ContextToolbar(QWidget):
    changed = Signal(object)
    tool_changed = Signal(str, object)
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
        self.opacity_slider = self._opacity_slider(self.opacity)
        image.addWidget(self.opacity_slider)
        image.addWidget(self.opacity)
        image.addWidget(QLabel("Rotation"))
        image.addWidget(self.rotation)
        layout.addWidget(self.image_group)
        self.markup_controls = {}
        for tool in ("highlight", "draw"):
            group = QWidget()
            row = QHBoxLayout(group)
            row.setContentsMargins(0,0,0,0)
            row.setSpacing(4)
            colour = QToolButton()
            colour.setIcon(icon("palette"))
            colour.setToolTip("Highlight colour" if tool == "highlight" else "Stroke colour")
            opacity = QSpinBox()
            opacity.setRange(0,100)
            opacity.setSuffix("%")
            opacity.setKeyboardTracking(False)
            opacity.setToolTip("Opacity")
            row.addWidget(colour)
            row.addWidget(QLabel("Opacity"))
            slider = self._opacity_slider(opacity)
            row.addWidget(slider)
            row.addWidget(opacity)
            controls = dict(group=group, colour=colour, opacity=opacity, slider=slider)
            if tool == "highlight":
                mode = QComboBox()
                mode.addItem("Text", "text")
                mode.addItem("Rectangle", "rectangle")
                mode.setToolTip("Select actual PDF text or highlight a rectangle")
                mode.currentIndexChanged.connect(
                    lambda index: self.emit_markup_change("highlight", mode=self.markup_controls["highlight"]["mode"].itemData(index)))
                row.addWidget(mode)
                controls["mode"] = mode
            else:
                width = QDoubleSpinBox()
                width.setRange(.1,100)
                width.setValue(2)
                width.setSuffix(" pt")
                width.setKeyboardTracking(False)
                width.setToolTip("Stroke width")
                width.valueChanged.connect(lambda value: self.emit_markup_change("draw", stroke_width=value))
                row.addWidget(width)
                controls["width"] = width
            colour.clicked.connect(lambda checked=False, t=tool: self.choose_markup_colour(t))
            opacity.valueChanged.connect(lambda value, t=tool: self.emit_markup_change(t, opacity=value/100))
            layout.addWidget(group)
            self.markup_controls[tool] = controls
        self.highlight_group = self.markup_controls["highlight"]["group"]
        self.drawing_group = self.markup_controls["draw"]["group"]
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

    @staticmethod
    def _opacity_slider(spin):
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0,100)
        slider.setFixedWidth(64)
        slider.setTracking(False)
        slider.setToolTip("Opacity")
        slider.valueChanged.connect(spin.setValue)
        spin.valueChanged.connect(slider.setValue)
        slider.setValue(spin.value())
        return slider

    def emit_change(self, **changes):
        if not self.loading and self.selection_key:
            self.changed.emit(changes)

    def choose_colour(self):
        colour = QColorDialog.getColor(QColor(self.current_colour), self, "Text colour")
        if colour.isValid():
            self.emit_change(color=colour.name())

    def emit_markup_change(self, tool, **changes):
        if self.loading:
            return
        if self.selection_key:
            self.changed.emit(changes)
        else:
            self.tool_changed.emit(tool, changes)

    def choose_markup_colour(self, tool):
        colour = QColorDialog.getColor(QColor(self.markup_controls[tool]["value_colour"]),
                                       self, "Annotation colour")
        if colour.isValid():
            self.emit_markup_change(tool, color=colour.name())

    def refresh(self, annotation, data=None, geometry=None, active_tool="select", tool_settings=None):
        self.loading = True
        self.selection_key = annotation.id if annotation else None
        kind = annotation.kind if annotation else None
        self.text_group.setVisible(kind == "text")
        self.image_group.setVisible(kind in ("image", "signature"))
        self.delete.setVisible(annotation is not None)
        for tool, target_kind in (("highlight","highlight"), ("draw","ink")):
            controls = self.markup_controls[tool]
            visible = kind == target_kind or (annotation is None and active_tool == tool)
            controls["group"].setVisible(visible)
            if visible:
                values = data if annotation else (tool_settings or {}).get(tool, {})
                controls["value_colour"] = values.get("color", "#ffe066" if tool == "highlight" else "#30343a")
                controls["colour"].setStyleSheet("border-bottom: 3px solid "+controls["value_colour"]+";")
                controls["opacity"].setValue(round(values.get("opacity", .4 if tool == "highlight" else 1)*100))
                if tool == "highlight":
                    controls["mode"].setVisible(annotation is None)
                    controls["mode"].setCurrentIndex(controls["mode"].findData(values.get("mode","text")))
                else:
                    controls["width"].setValue(values.get("stroke_width",2))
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
