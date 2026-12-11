"""Fillable PDF fields drawn over the page: type, tick and choose in place."""
from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPen, QTransform
from PySide6.QtWidgets import (QGraphicsObject, QGraphicsProxyWidget,
                               QGraphicsRectItem, QLineEdit, QPlainTextEdit)

FIELD_FILL = QColor(219, 233, 255)  # The familiar pale blue of fillable fields.
FIELD_EDGE = QColor(120, 150, 200)


class _Notifier(QObject):
    changed = Signal(str, str)


class MultilineField(QPlainTextEdit):
    committed = Signal()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.committed.emit()


class TickItem(QGraphicsObject):
    """A tick box or one radio button; clicking sets the field's value."""

    def __init__(self, field, layer, parent):
        super().__init__(parent)
        self.field, self.layer = field, layer
        x0, y0, x1, y1 = field["rect"]
        self.box = QRectF(0, 0, x1-x0, y1-y0)
        self.setPos(x0, -y1)
        self.value = field["value"]
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton if field["read_only"]
                                     else Qt.MouseButton.LeftButton)
        self.setToolTip(field["name"])

    def checked(self):
        return self.value == self.field["on"]

    def set_value(self, value):
        if value != self.value:
            self.value = value
            self.update()

    def boundingRect(self):
        return self.box

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(QPen(FIELD_EDGE, .8))
        painter.setBrush(QBrush(FIELD_FILL))
        side = min(self.box.width(), self.box.height())
        square = QRectF(0, 0, side, side)
        square.moveCenter(self.box.center())
        radio = self.field["kind"] == "radio"
        if radio:
            painter.drawEllipse(square)
        else:
            painter.drawRect(square)
        if not self.checked():
            return
        painter.setBrush(QColor("#1d1d1f"))
        painter.setPen(Qt.PenStyle.NoPen)
        if radio:
            dot = QRectF(square)
            dot.setSize(dot.size()*.5)
            dot.moveCenter(square.center())
            painter.drawEllipse(dot)
        else:
            from PySide6.QtCore import QPointF
            pen = QPen(QColor("#1d1d1f"), side*.14)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            s, o = side, square.topLeft()
            painter.drawPolyline([o+QPointF(s*.22, s*.52), o+QPointF(s*.42, s*.72),
                                  o+QPointF(s*.78, s*.28)])

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        if not self.box.contains(event.pos()):
            return
        if self.field["kind"] == "radio":
            value = self.field["on"]
        else:
            value = "/Off" if self.checked() else self.field["on"]
        self.layer.notifier.changed.emit(self.field["name"], value)


class ChoiceItem(QGraphicsObject):
    """A drop-down drawn on the page; clicking opens a real menu of its choices.

    It shows the Document's value itself, so nothing inside a page widget can fall out
    of step with what is saved (an embedded combo box did, on Windows)."""

    def __init__(self, field, layer, parent):
        super().__init__(parent)
        self.field, self.layer = field, layer
        x0, y0, x1, y1 = field["rect"]
        self.box = QRectF(0, 0, x1-x0, y1-y0)
        self.setPos(x0, -y1)
        self.value = field["value"]
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton if field["read_only"]
                                     else Qt.MouseButton.LeftButton)
        self.setToolTip(field["name"])

    def label(self):
        for value, label in self.field["options"]:
            if value == self.value:
                return label
        return self.value or ""

    def set_value(self, value):
        if value != self.value:
            self.value = value
            self.update()

    def boundingRect(self):
        return self.box

    def paint(self, painter, option, widget=None):
        painter.setPen(QPen(FIELD_EDGE, .8))
        painter.setBrush(QBrush(FIELD_FILL))
        painter.drawRect(self.box.adjusted(.4, .4, -.4, -.4))
        font = QFont("Helvetica")
        font.setPixelSize(max(5, min(14, round(self.box.height()*.6))))
        painter.setFont(font)
        painter.setPen(QColor("#1d1d1f"))
        arrow = min(12., self.box.height())
        text = self.box.adjusted(3, 0, -arrow-2, 0)
        painter.drawText(text, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                         self.label())
        painter.drawText(QRectF(self.box.right()-arrow-1, 0, arrow, self.box.height()),
                         int(Qt.AlignmentFlag.AlignCenter), "\u25be")

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        if not self.box.contains(event.pos()):
            return
        from PySide6.QtWidgets import QMenu
        menu = QMenu()
        for value, label in self.field["options"]:
            action = menu.addAction(label or " ")
            action.setCheckable(True)
            action.setChecked(value == self.value)
            action.setData(value)
        chosen = menu.exec(event.screenPos())
        if chosen is not None:
            self.choose(chosen.data())

    def choose(self, value):
        self.set_value(value)
        self.layer.notifier.changed.emit(self.field["name"], value)


class FormLayer(QGraphicsRectItem):
    """All fields of one page, in raw PDF units; values come from the Document."""

    def __init__(self, geometry, fields):
        super().__init__()
        self.setPen(Qt.PenStyle.NoPen)
        self.setTransform(QTransform(*geometry.scene_matrix()))
        self.setZValue(-.5)  # Above the page picture, below added text, notes and images.
        self.notifier = _Notifier()
        self.items = []  # (field, item or widget)
        self.shown = None  # The values last shown; the window refreshes many times a second.
        for field in fields:
            self.items.append((field, self._make(field)))

    def _proxy(self, field, widget):
        x0, y0, x1, y1 = field["rect"]
        proxy = QGraphicsProxyWidget(self)
        proxy.setWidget(widget)
        widget.setToolTip(field["name"])
        widget.setEnabled(not field["read_only"])
        proxy.setGeometry(QRectF(x0, -y1, x1-x0, y1-y0))
        proxy.setMinimumSize(1, 1)
        widget.setMinimumSize(1, 1)
        widget.resize(round(x1-x0), round(y1-y0))
        return widget

    def _style(self, widget, height):
        font = QFont("Helvetica")
        font.setPixelSize(max(5, min(14, round(height*.62))))
        widget.setFont(font)
        widget.setStyleSheet("background: rgb(219,233,255); color: #1d1d1f;"
                             "border: 1px solid rgb(120,150,200); padding: 0 2px;")

    def _make(self, field):
        name, height = field["name"], field["rect"][3]-field["rect"][1]
        changed = self.notifier.changed
        if field["kind"] in ("check", "radio"):
            return TickItem(field, self, self)
        if field["kind"] == "choice":
            return ChoiceItem(field, self, self)
        if field["multiline"]:
            edit = MultilineField()
            self._style(edit, 16)
            edit.committed.connect(lambda e=edit: changed.emit(name, e.toPlainText()))
        else:
            edit = QLineEdit()
            self._style(edit, height)
            if field["password"]:
                edit.setEchoMode(QLineEdit.EchoMode.Password)
            if field["max_length"]:
                edit.setMaxLength(field["max_length"])
            edit.editingFinished.connect(lambda e=edit: changed.emit(name, e.text()))
        return self._proxy(field, edit)

    def set_values(self, values):
        """Show the Document's values, falling back to what the PDF itself holds.

        A field being typed in is never overwritten: its text is committed on Enter or
        when it loses focus, and only then does the Document hold the new value."""
        if values == self.shown:
            return
        before, self.shown = self.shown or {}, dict(values)
        for field, item in self.items:
            name = field["name"]
            if (not isinstance(item, (TickItem, ChoiceItem)) and item.hasFocus()
                    and before.get(name) == values.get(name)):
                continue  # Unchanged in the Document: keep what is being typed.
            value = values.get(field["name"], field["value"])
            if isinstance(item, (TickItem, ChoiceItem)):
                item.set_value(value)
            elif isinstance(item, QLineEdit):
                if item.text() != value:
                    item.setText(value)
            elif item.toPlainText() != value:
                item.setPlainText(value)

    def editing(self):
        """True while a text field holds the keyboard."""
        return any(not isinstance(item, (TickItem, ChoiceItem)) and item.hasFocus()
                   for _, item in self.items)
