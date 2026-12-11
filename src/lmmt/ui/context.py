"""Centred, selection-specific editing controls with deferred font enumeration."""
from PySide6.QtCore import Signal,Qt,QSize
from PySide6.QtGui import QColor,QFont
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QFontComboBox,QDoubleSpinBox,
                               QToolButton,QComboBox,QColorDialog,QLabel,QFrame,QLineEdit)
from lmmt.ui.chrome import icon
from lmmt.ui.values import ValueSlider


class ContextToolbar(QWidget):
    changed = Signal(object)
    tool_changed = Signal(str,object)
    delete_requested = Signal()
    fields_mode_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("contextToolbar")
        self.loading = False
        self.selection_key = None
        self.current_field_name = None
        self.current_field_options = []
        self._text_built = False
        self.setMinimumWidth(0)
        self.setFixedHeight(38)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(8)
        layout.addStretch(1)
        self.text_group,text = self._group()
        self.text_layout = text
        layout.addWidget(self.text_group)
        self.image_group,image = self._group()
        self.opacity = ValueSlider(0,100,100,"%",tooltip="Opacity")
        self.opacity_slider = self.opacity.slider
        self.rotation = QDoubleSpinBox()
        self.rotation.setRange(-360,360)
        self.rotation.setSuffix("\u00b0")
        self.rotation.setFixedWidth(76)
        self.rotation.setKeyboardTracking(False)
        self.rotation.setToolTip("Clockwise rotation about centre")
        image.addWidget(self._symbol("blend","Opacity"))
        image.addWidget(self.opacity)
        self._divider(image)
        image.addWidget(self._symbol("rotate-cw","Rotation"))
        image.addWidget(self.rotation)
        layout.addWidget(self.image_group)
        self.field_group,field = self._group()
        self.field_type = QComboBox()
        for label,value in (("Text","text"),("Multi-line text","multiline"),
                            ("Tick box","check"),("Drop-down","choice")):
            self.field_type.addItem(label,value)
        self.field_type.setToolTip("Field type")
        self.field_name = QLineEdit()
        self.field_name.setFixedWidth(130)
        self.field_name.setToolTip("Field name")
        self.field_name.setPlaceholderText("Field name")
        self.field_options = QLineEdit()
        self.field_options.setMinimumWidth(240)
        self.field_options.setToolTip("Drop-down choices, separated by commas, "
                                      "for example: Yes, No, Maybe")
        self.field_options.setPlaceholderText("Choices: Yes, No, Maybe")
        field.addWidget(self.field_type)
        self._divider(field)
        field.addWidget(self.field_name)
        field.addWidget(self.field_options)
        self.field_type.currentIndexChanged.connect(self._field_type_changed)
        self.field_name.editingFinished.connect(self._field_name_changed)
        self.field_options.editingFinished.connect(self._field_options_changed)
        layout.addWidget(self.field_group)
        self.fields_divider = self._divider(layout)
        self.fields_toggle = QToolButton()
        self.fields_toggle.setCheckable(True)
        self.fields_toggle.setIcon(icon("text-cursor-input"))
        self.fields_toggle.setIconSize(QSize(18,18))
        self.fields_toggle.setText("Edit fields")
        self.fields_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.fields_toggle.setToolTip("On: move, resize, rename or delete form fields. "
                                      "Off: fill them in.")
        self.fields_toggle.setAccessibleName("Edit fields")
        # The button takes no keyboard focus, so a half-typed name or list of choices
        # would never be confirmed: save it before the mode changes.
        self.fields_toggle.pressed.connect(self.commit_pending)
        self.fields_toggle.toggled.connect(
            lambda on: None if self.loading else self.fields_mode_changed.emit(on))
        layout.addWidget(self.fields_toggle)
        self.markup_controls = {}
        for tool in ("highlight","draw"):
            group,row = self._group()
            colour = self._button("palette","Highlight colour" if tool == "highlight" else "Stroke colour")
            opacity = ValueSlider(0,100,40 if tool == "highlight" else 100,"%",tooltip="Opacity")
            row.addWidget(colour)
            self._divider(row)
            row.addWidget(self._symbol("blend","Opacity"))
            row.addWidget(opacity)
            controls = dict(group=group,colour=colour,opacity=opacity,slider=opacity.slider)
            self._divider(row)
            if tool == "highlight":
                mode = QComboBox()
                mode.addItem("Text","text")
                mode.addItem("Rectangle","rectangle")
                mode.setToolTip("Select PDF text or highlight a rectangle")
                mode.currentIndexChanged.connect(lambda index:self.emit_markup_change("highlight",mode=self.markup_controls["highlight"]["mode"].itemData(index)))
                row.addWidget(mode)
                controls["mode"] = mode
            else:
                width = ValueSlider(.5,20,2," pt",step=.5,tooltip="Stroke width")
                row.addWidget(self._symbol("minus","Stroke width"))
                row.addWidget(width)
                width.valueChanged.connect(lambda value:self.emit_markup_change("draw",stroke_width=value))
                controls["width"] = width
            colour.clicked.connect(lambda checked=False,t=tool:self.choose_markup_colour(t))
            opacity.valueChanged.connect(lambda value,t=tool:self.emit_markup_change(t,opacity=value/100))
            layout.addWidget(group)
            self.markup_controls[tool] = controls
        self.highlight_group = self.markup_controls["highlight"]["group"]
        self.drawing_group = self.markup_controls["draw"]["group"]
        self.delete_divider = self._divider(layout)
        self.delete = self._button("trash-2","Delete selected element")
        self.delete.clicked.connect(lambda:self.delete_requested.emit())
        layout.addWidget(self.delete)
        layout.addStretch(1)
        self.opacity.valueChanged.connect(lambda value:self.emit_change(opacity=value/100))
        self.rotation.valueChanged.connect(lambda value:self.emit_change(view_rotation=value))
        self.refresh(None)
        self.show_fields_toggle(False, False)
        self._name_controls()

    def show_fields_toggle(self, visible, checked):
        self.loading, was = True, self.loading
        self.fields_toggle.setChecked(checked)
        # Say what a click does next: finish editing and fill in, or start editing.
        self.fields_toggle.setText("Done editing fields" if checked else "Edit fields")
        self.loading = was
        self.fields_toggle.setVisible(visible)
        self.fields_divider.setVisible(visible and self.field_group.isVisibleTo(self))

    def has_controls(self):
        """True while any editing control group is showing."""
        return any(group.isVisibleTo(self) for group in
                   (self.text_group, self.image_group, self.field_group,
                    self.highlight_group, self.drawing_group, self.fields_toggle))

    def _name_controls(self):
        """Give every tooltip-labelled control the same screen-reader name."""
        for widget in self.findChildren(QWidget):
            if widget.toolTip() and not widget.accessibleName() and not isinstance(widget, QLabel):
                widget.setAccessibleName(widget.toolTip())

    @staticmethod
    def _group():
        group = QWidget()
        group.setObjectName("contextGroup")
        row = QHBoxLayout(group)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(6)
        return group,row

    @staticmethod
    def _divider(row):
        line = QFrame()
        line.setObjectName("toolbarDivider")
        line.setFixedSize(1,22)
        row.addWidget(line)
        return line

    @staticmethod
    def _button(name,tooltip):
        button = QToolButton()
        button.setIcon(icon(name))
        button.setIconSize(QSize(18,18))
        button.setToolTip(tooltip)
        return button

    def _symbol(self,name,tooltip):
        label = QLabel()
        label.setStyleSheet("background: transparent;")
        label.setFixedSize(18,22)
        label.setToolTip(tooltip)
        label.setPixmap(icon(name).pixmap(QSize(18,18),self.devicePixelRatioF()))
        label.setProperty("symbol",name)
        return label

    def refresh_theme(self):
        """Redraw the static icon labels in the current theme's colour."""
        for label in self.findChildren(QLabel):
            name = label.property("symbol")
            if name:
                label.setPixmap(icon(name).pixmap(QSize(18,18),self.devicePixelRatioF()))

    def _ensure_text(self):
        if self._text_built:
            return
        self._text_built = True
        row = self.text_layout
        self.font = QFontComboBox()
        self.font.setFixedWidth(112)
        self.font.setToolTip("Font")
        self.size = ValueSlider(6,72,12," pt",tooltip="Font size")
        self.colour = self._button("palette","Text colour")
        self.bold = self._button("bold","Bold")
        self.bold.setCheckable(True)
        self.italic = self._button("italic","Italic")
        self.italic.setCheckable(True)
        self.align = QComboBox()
        for value in ("left","center","right"):
            self.align.addItem(icon("align-"+value),"",value)
        self.align.setToolTip("Alignment")
        self.align.setFixedWidth(48)
        row.addWidget(self.font)
        row.addWidget(self._symbol("a-large-small","Font size"))
        row.addWidget(self.size)
        self._divider(row)
        for widget in (self.colour,self.bold,self.italic,self.align):
            row.addWidget(widget)
        self.font.currentFontChanged.connect(lambda value:self.emit_change(font=value.family()))
        self.size.valueChanged.connect(lambda value:self.emit_change(size=value))
        self.bold.toggled.connect(lambda value:self.emit_change(bold=value))
        self.italic.toggled.connect(lambda value:self.emit_change(italic=value))
        self.align.currentIndexChanged.connect(lambda value:self.emit_change(align=self.align.itemData(value)))
        self.colour.clicked.connect(self.choose_colour)
        self._name_controls()

    def _field_type_changed(self,index):
        value = self.field_type.itemData(index)
        self.field_options.setVisible(value == "choice")
        if value == "multiline":
            self.emit_change(field_type="text",multiline=True)
        else:
            self.emit_change(field_type=value,multiline=False)

    def _field_name_changed(self):
        name = self.field_name.text().strip().replace(".","")[:100]
        if name and name != self.current_field_name:
            self.current_field_name = name
            self.emit_change(name=name)

    def commit_pending(self):
        """Save field settings still being typed (Enter not pressed yet)."""
        if self.loading or not self.selection_key or not self.field_group.isVisibleTo(self):
            return
        self._field_name_changed()
        options = [o.strip() for o in self.field_options.text().split(",") if o.strip()]
        if options != self.current_field_options:
            self._field_options_changed()

    def _field_options_changed(self):
        options = [o.strip() for o in self.field_options.text().split(",") if o.strip()]
        self.current_field_options = options
        self.emit_change(options=options)

    def emit_change(self,**changes):
        if not self.loading and self.selection_key:
            self.changed.emit(changes)

    def choose_colour(self):
        colour = QColorDialog.getColor(QColor(self.current_colour),self,"Text colour")
        if colour.isValid():
            self.emit_change(color=colour.name())

    def emit_markup_change(self,tool,**changes):
        if self.loading:
            return
        if self.selection_key:
            self.changed.emit(changes)
        else:
            self.tool_changed.emit(tool,changes)

    def choose_markup_colour(self,tool):
        colour = QColorDialog.getColor(QColor(self.markup_controls[tool]["value_colour"]),self,"Annotation colour")
        if colour.isValid():
            self.emit_markup_change(tool,color=colour.name())

    def refresh(self,annotation,data=None,geometry=None,active_tool="select",tool_settings=None):
        self.loading = True
        self.selection_key = annotation.id if annotation else None
        kind = annotation.kind if annotation else None
        if kind == "text":
            self._ensure_text()
        self.text_group.setVisible(kind == "text")
        self.image_group.setVisible(kind in ("image","signature"))
        self.field_group.setVisible(kind == "field")
        self.delete.setVisible(annotation is not None)
        self.delete_divider.setVisible(annotation is not None)
        for tool,target_kind in (("highlight","highlight"),("draw","ink")):
            controls = self.markup_controls[tool]
            visible = kind == target_kind or (annotation is None and active_tool == tool)
            controls["group"].setVisible(visible)
            if visible:
                values = data if annotation else (tool_settings or {}).get(tool,{})
                controls["value_colour"] = values.get("color","#ffe066" if tool == "highlight" else "#30343a")
                controls["colour"].setStyleSheet("border-bottom: 3px solid "+controls["value_colour"]+";")
                controls["opacity"].setValue(round(values.get("opacity",.4 if tool == "highlight" else 1)*100))
                if tool == "highlight":
                    controls["mode"].setVisible(annotation is None)
                    controls["mode"].setCurrentIndex(controls["mode"].findData(values.get("mode","text")))
                else:
                    controls["width"].setValue(values.get("stroke_width",2))
        if kind == "text":
            self.font.setCurrentFont(QFont(data["font"]))
            self.size.setValue(data["size"])
            self.bold.setChecked(data.get("bold",False))
            self.italic.setChecked(data.get("italic",False))
            self.align.setCurrentIndex(self.align.findData(data["align"]))
            self.current_colour = data["color"]
            self.colour.setStyleSheet("border-bottom: 3px solid "+data["color"]+";")
        elif kind == "field":
            kind_value = "multiline" if data["field_type"] == "text" and data.get("multiline") else data["field_type"]
            self.field_type.setCurrentIndex(self.field_type.findData(kind_value))
            self.current_field_name = data["name"]
            self.current_field_options = list(data.get("options",[]))
            if not self.field_name.hasFocus():
                self.field_name.setText(data["name"])
            if not self.field_options.hasFocus():
                self.field_options.setText(", ".join(data.get("options",[])))
            self.field_options.setVisible(data["field_type"] == "choice")
        elif kind in ("image","signature"):
            self.opacity.setValue(round(data.get("opacity",1)*100))
            self.rotation.setValue(((geometry.rotation-data["angle"]+180)%360)-180)
        self.loading = False
