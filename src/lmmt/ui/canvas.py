"""Interactive PDF-coordinate overlay; the base page remains a cached raster preview."""
import base64
import json
from lmmt.branding import ACCENT
from PySide6.QtCore import Qt, QRectF, QEvent, Signal, Slot
from PySide6.QtGui import QPainter, QPen, QColor, QTransform, QPixmap, QImage, QPainterPathStroker, QTextCursor
from PySide6.QtWidgets import (
    QGraphicsView, QGraphicsScene, QGraphicsObject, QGraphicsItem, QGraphicsPathItem,
    QGraphicsTextItem,
)
from lmmt.editing.elements import element_data
from lmmt.editing.painting import (paint_element, text_document, markup_path, paint_order,
                                   paint_decorations, NOTE_PADDING)
from lmmt.editing.markup import highlight_from_quads, selected_text_quads, ink_from_points


class TextEditor(QGraphicsTextItem):
    """In-place editor laid over a text box or post-it; ends on Esc, Ctrl+Enter or focus loss."""
    finished = Signal(bool)  # True when the user cancelled with Esc.
    cover = QRectF()  # The whole box in this item's units, so a click anywhere on it lands here.

    def boundingRect(self):
        return super().boundingRect().united(self.cover)

    def shape(self):
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addRect(self.boundingRect())
        return path

    def keyPressEvent(self, event):
        ctrl_enter = (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                      and event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if event.key() == Qt.Key.Key_Escape or ctrl_enter:
            event.accept()
            self.finished.emit(event.key() == Qt.Key.Key_Escape)
            return
        super().keyPressEvent(event)

    # Only a deliberate move ends editing. Focus also drops for reasons the user did not
    # choose (the page being redrawn, a window or menu appearing); the box must stay open.
    DELIBERATE = (Qt.FocusReason.MouseFocusReason, Qt.FocusReason.TabFocusReason,
                  Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if event.reason() in self.DELIBERATE:
            self.finished.emit(False)

    # The box moves while it is being typed in: drag it anywhere that is not text
    # (all of a new, empty note), or by its frame. Dragging over text selects text.
    drag = None  # (press point in the scene, box position) while a drag may move the box.
    moved = False

    def _moves_here(self, pos):
        box = self.parentItem()
        if box is None:
            return False
        if not self.toPlainText().strip() or box.on_edge(box.mapFromItem(self, pos)):
            return True
        return self.document().documentLayout().hitTest(pos, Qt.HitTestAccuracy.ExactHit) < 0

    def hoverMoveEvent(self, event):
        self.setCursor(Qt.CursorShape.SizeAllCursor if self._moves_here(event.pos())
                       else Qt.CursorShape.IBeamCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        self.moved = False
        box = self.parentItem()
        self.drag = ((event.scenePos(), box.pos()) if event.button() == Qt.MouseButton.LeftButton
                     and self._moves_here(event.pos()) else None)
        super().mousePressEvent(event)  # A click still places the caret.

    def mouseMoveEvent(self, event):
        if self.drag is None:
            super().mouseMoveEvent(event)
            return
        start, position = self.drag
        box = self.parentItem()
        layer = box.parentItem()
        now, then = layer.mapFromScene(event.scenePos()), layer.mapFromScene(start)
        view = box.canvas.transform().m11() or 1
        if not self.moved and (now-then).manhattanLength()*view < 4:
            return  # A small wobble while clicking is not a move.
        self.moved = True
        box.setPos(position + now - then)
        event.accept()

    def mouseReleaseEvent(self, event):
        drag, self.drag = self.drag, None
        if drag is not None and self.moved:
            event.accept()
            self.parentItem().commit_geometry(drag[1])
            self.setFocus()
            return
        super().mouseReleaseEvent(event)


class ElementItem(QGraphicsObject):
    def __init__(self, annotation, canvas, parent):
        super().__init__(parent)
        self.annotation = annotation
        self.data = element_data(annotation)
        self.canvas = canvas
        self.document = text_document(self.data) if annotation.kind == "text" else None
        self.is_markup = annotation.kind in ("highlight","ink")
        self.image = (QImage.fromData(base64.b64decode(self.data["image_base64"]))
                      if annotation.kind in ("image","signature") else None)
        self.setPos(self.data["x"], -self.data["y"])
        self.setRotation(-self.data["angle"])
        flags = QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemIsFocusable
        if not self.is_markup:
            flags |= QGraphicsItem.GraphicsItemFlag.ItemIsMovable
        self.setFlags(flags)
        self.setAcceptHoverEvents(True)
        self.resizing = False
        self.before = None
        self.editor = None
        self.edit_drag = None  # (press point in the scene, start position) while typing.

    def begin_edit(self, text=None, select_all=False, position=None):
        """Type straight into the box: the shared document keeps the exact page layout."""
        if self.annotation.kind != "text" or self.editor is not None:
            return
        data = dict(self.data, text=self.data["text"] if text is None else text)
        padding = NOTE_PADDING if "fill" in data else 0
        editor = TextEditor(self)
        editor.setDocument(text_document(data))
        editor.setDefaultTextColor(QColor(data["color"]))
        editor.setScale(1/64)
        editor.setPos(padding, padding)
        editor.cover = QRectF(-padding*64, -padding*64, data["width"]*64, data["height"]*64)
        editor.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        editor.setAcceptHoverEvents(True)
        editor.finished.connect(self.canvas.finish_editing)
        self.editor = editor
        cursor = editor.textCursor()
        if select_all:
            cursor.select(QTextCursor.SelectionType.Document)
        else:
            cursor.setPosition(min(len(data["text"]) if position is None else position,
                                   len(data["text"])))
        editor.setTextCursor(cursor)
        editor.setFocus()
        self.update()

    def end_edit(self):
        """Remove the editor, returning its text and the height the text needs."""
        editor, self.editor = self.editor, None
        text = editor.toPlainText()
        padding = NOTE_PADDING if "fill" in self.data else 0
        needed = editor.document().size().height()/64+2*padding
        editor.finished.disconnect()
        editor.clearFocus()
        editor.setParentItem(None)
        if self.scene() is not None:
            self.scene().removeItem(editor)
        self.update()
        return text, needed

    def boundingRect(self):
        margin = max(2, 3/max(.05,self.canvas.transform().m11())) if self.annotation.kind == "ink" else 2
        return QRectF(0, 0, self.data["width"], self.data["height"]).adjusted(-margin,-margin,margin,margin)

    def paint(self, painter, option, widget=None):
        paint_element(painter, self.annotation.kind, self.data, self.document, self.image,
                      text=self.editor is None)
        if self.isSelected():
            pen = QPen(QColor(ACCENT))
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(0, 0, self.data["width"], self.data["height"]))
            if not self.is_markup:
                painter.fillRect(self.handle_rect(), QColor(ACCENT))

    def shape(self):
        if not self.is_markup:
            return super().shape()
        path = markup_path(self.annotation.kind, self.data)
        if self.annotation.kind == "ink":
            stroker = QPainterPathStroker()
            stroker.setWidth(max(self.data["stroke_width"], 6/max(.05,self.canvas.transform().m11())))
            return stroker.createStroke(path)
        return path

    def handle_rect(self):
        size = 8 / max(.05, self.canvas.transform().m11())
        return QRectF(self.data["width"]-size, self.data["height"]-size, size, size)

    def on_edge(self, pos):
        """True on the frame of the box: while typing, that is where it is moved."""
        margin = 7 / max(.05, self.canvas.transform().m11())
        x, y, w, h = pos.x(), pos.y(), self.data["width"], self.data["height"]
        return min(x, y, w-x, h-y) < margin

    def hoverMoveEvent(self, event):
        if self.editor is not None:
            self.setCursor(Qt.CursorShape.SizeAllCursor if self.on_edge(event.pos())
                           else Qt.CursorShape.IBeamCursor)
            super().hoverMoveEvent(event)
            return
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.is_markup else Qt.CursorShape.SizeFDiagCursor if self.isSelected()
                       and self.handle_rect().contains(event.pos()) else Qt.CursorShape.SizeAllCursor)
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event):
        if self.editor is not None and self.on_edge(event.pos()):
            # Dragging the frame moves the box without leaving the text.
            self.edit_drag = (event.scenePos(), self.pos())
            self.before = (self.pos().x(), self.pos().y(), self.data["width"], self.data["height"])
            event.accept()
            return
        if self.editor is not None:
            # A click on the sheet outside the (short) text area still means "type here":
            # keep the keyboard in the editor and put the caret where the click landed.
            layout = self.editor.document().documentLayout()
            position = layout.hitTest(self.editor.mapFromItem(self, event.pos()),
                                      Qt.HitTestAccuracy.FuzzyHit)
            cursor = self.editor.textCursor()
            cursor.setPosition(max(0, position))
            self.editor.setTextCursor(cursor)
            self.editor.setFocus()
            event.accept()
            return
        self.before = (self.pos().x(), self.pos().y(), self.data["width"], self.data["height"])
        self.resizing = not self.is_markup and self.isSelected() and self.handle_rect().adjusted(-3, -3, 3, 3).contains(event.pos())
        if self.resizing:
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.editor is not None:
            if self.edit_drag is not None:
                start, position = self.edit_drag
                offset = self.mapToParent(self.mapFromScene(event.scenePos())) - \
                    self.mapToParent(self.mapFromScene(start))
                self.setPos(position + offset)
            event.accept()  # Elsewhere, the box stays put while its text is edited.
            return
        if self.resizing:
            self.prepareGeometryChange()
            width, height = max(8., event.pos().x()), max(8., event.pos().y())
            if self.annotation.kind not in ("text", "field"):
                ratio = self.before[2] / self.before[3]
                width = max(width, height * ratio)
                height = width / ratio
            self.data["width"], self.data["height"] = width, height
            if self.document:
                self.document.setTextWidth(max(1, width-2*(NOTE_PADDING if "fill" in self.data else 0)) * 64)
            self.update()
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.editor is not None:
            event.accept()
            if self.edit_drag is None:
                return
            self.edit_drag = None
            self.editor.setFocus()
        elif not self.resizing:
            super().mouseReleaseEvent(event)
        self.resizing = False
        after = (self.pos().x(), self.pos().y(), self.data["width"], self.data["height"])
        if self.before is not None and after != self.before:
            # Commit after the event unwinds: syncing replaces scene items.
            from PySide6.QtCore import QTimer
            page_id, element_id = self.canvas.page_id, self.annotation.id
            changes = dict(x=after[0], y=-after[1], width=after[2], height=after[3])
            QTimer.singleShot(0, lambda: self.canvas.changed.emit(page_id, element_id, changes))

    def commit_geometry(self, start):
        """Record a move made while typing, once the mouse event has unwound."""
        if self.pos() == start:
            return
        from PySide6.QtCore import QTimer
        page_id, element_id = self.canvas.page_id, self.annotation.id
        changes = dict(x=self.pos().x(), y=-self.pos().y())
        QTimer.singleShot(0, lambda: self.canvas.changed.emit(page_id, element_id, changes))

    def mouseDoubleClickEvent(self, event):
        if self.annotation.kind == "text":
            from PySide6.QtCore import QTimer
            element_id = self.annotation.id
            QTimer.singleShot(0, lambda: self.canvas.start_editing(element_id))
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class DraftMarkup(QGraphicsPathItem):
    def paint(self, painter, option, widget=None):
        painter.save()
        if self.highlight:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        super().paint(painter, option, widget)
        painter.restore()


class DecorationItem(QGraphicsItem):
    """Non-interactive watermark and page number above the page and its elements."""
    def __init__(self, width, height, decorations):
        super().__init__()
        self.size = (width, height)
        self.decorations = decorations
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setZValue(5)

    def boundingRect(self):
        return QRectF(0, 0, *self.size)

    def shape(self):
        from PySide6.QtGui import QPainterPath
        return QPainterPath()  # Never intercept clicks meant for elements below.

    def paint(self, painter, option, widget=None):
        painter.setClipRect(self.boundingRect())
        paint_decorations(painter, *self.size, self.decorations)


class PageCanvas(QGraphicsView):
    activated = Signal()

    def wheelEvent(self, event):
        event.ignore()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange and self.isEnabled() and self.editing_id:
            # The page was redrawn and re-enabled while typing: take the keyboard back.
            item = self.elements.get(self.editing_id)
            if item is not None and item.editor is not None:
                self.setFocus()
                item.editor.setFocus()

    def focusInEvent(self, event):
        self.activated.emit()
        super().focusInEvent(event)

    created = Signal(str, object)
    notice = Signal(str)
    selection_mode_requested = Signal()
    selection_changed = Signal()
    changed = Signal(str, str, object)
    form_changed = Signal(str, str, str)  # page id, field name, value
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
        self.decorations = ()
        self.decoration_item = None
        self.find_layer = None
        self.find_state = ()
        self.form_layer = None
        self.form_values = {}
        self.source_fields = ()  # The PDF's own fields on this page, as last rendered.
        self.fields_editable = False  # Edit fields (move, resize, rename) or fill them in.
        self.virtual_fields = {}  # element id -> source field shown as an editable box.
        self.element_values = {}  # Fill-layer name -> answer held by a field element.
        self.form_key = None
        self.editing_id = None
        self.editing_new = False
        self.text_map = ()
        self.markup_settings = {
            "highlight": dict(color="#ffe066", opacity=.4, mode="text"),
            "draw": dict(color="#30343a", stroke_width=2, opacity=1),
        }
        self.gesture = None
        self.draft = None
        self.setText("")

    @Slot()
    def _selection_changed(self):
        self.selection_changed.emit()

    def closeEvent(self, event):
        self.scene().blockSignals(True)
        super().closeEvent(event)

    def showEvent(self, event):
        self.scene().blockSignals(False)
        super().showEvent(event)

    def _drop_editors(self):
        """Detach open editors before their items go, so no focus-out commits half-built state."""
        for item in self.elements.values():
            if item.editor is not None:
                try:
                    item.editor.finished.disconnect()
                except (RuntimeError, TypeError):
                    pass
                item.editor = None

    def _retire_form_layer(self):
        """Take the fill-in widgets off the page but delete them only once the current
        event is over: a drop-down whose own signal led here must not vanish mid-call."""
        layer, self.form_layer = self.form_layer, None
        if layer is None:
            return
        layer.hide()
        if layer.scene() is not None:
            layer.scene().removeItem(layer)
        retired = getattr(self, "_retired_layers", [])
        retired.append(layer)
        self._retired_layers = retired
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, lambda: retired.remove(layer) if layer in retired else None)

    def clear(self):
        self._drop_editors()
        self.cancel_gesture()
        self.text_map = ()
        self._retire_form_layer()
        self.scene().clear()
        self.elements = {}
        self.overlay = None
        self.page_id = None
        self.geometry = None
        self.base_pixmap = None
        self.annotation_state = None
        self.decorations = ()
        self.decoration_item = None
        self.find_layer = None
        self.form_layer = None
        self.form_key = None
        self.virtual_fields = {}
        self.element_values = {}
        self.editing_id = None

    def setText(self, text):
        self.clear()
        if text:
            self.scene().addText(text)
        self.resetTransform()
        self.setSceneRect(0, 0, 360, 60)
        self.resize(360, 60)

    def pixmap(self):
        return self.base_pixmap

    def adjustSize(self):
        pass  # The rendered page sets an exact widget size inside the outer scroll area.

    def set_page(self, image, geometry, page, text_map=(), fields=()):
        selected = self.selected_element_id() if self.page_id == page.id else None
        editing = self._suspend_editing() if self.page_id == page.id else None
        self.clear()
        self.page_id = page.id
        self.geometry = geometry
        self.text_map = text_map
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
        self.source_fields = fields
        self.refresh_elements(page)
        if selected in self.elements:
            self.elements[selected].setSelected(True)
        self.set_find(self.find_state)
        self._resume_editing(editing)

    def set_form_values(self, values):
        self.form_values = values
        if self.form_layer is not None:
            self.form_layer.set_values({**values, **self.element_values})

    def has_fields(self, page):
        return bool([f for f in self.source_fields if f["name"] not in page.hidden_fields]
                    or any(a.kind == "field" for a in page.annotations))

    def _virtual_annotations(self, page):
        """In edit mode the PDF's own fields show as boxes that can be moved and changed."""
        from lmmt.editing.fields import adoptable, element_for_source_field
        self.virtual_fields = {}
        if not self.fields_editable:
            return ()
        values, taken = self.form_values, {a.id for a in page.annotations}
        result = []
        for field in self.source_fields:
            if field["name"] in page.hidden_fields or not adoptable(field):
                continue
            annotation = element_for_source_field(page.id, field, values.get(field["name"]))
            if annotation.id not in taken:
                self.virtual_fields[annotation.id] = field
                result.append(annotation)
        return tuple(result)

    def _sync_fields(self, page):
        """Show fields to fill: the PDF's own and, unless they are being edited, added ones."""
        from lmmt.editing.elements import element_data
        from lmmt.editing.fields import adoptable, layer_field
        fillable = [f for f in self.source_fields if f["name"] not in page.hidden_fields
                    and not (self.fields_editable and adoptable(f))]
        self.element_values = {}
        structure = []
        if not self.fields_editable:
            for annotation in page.annotations:
                if annotation.kind != "field":
                    continue
                try:
                    data = element_data(annotation)
                except ValueError:
                    continue
                field = layer_field(annotation, data)
                fillable.append(field)
                self.element_values[field["name"]] = field["value"]
                structure.append((annotation.id, json.dumps(
                    {k: v for k, v in data.items() if k != "value"}, sort_keys=True)))
        key = (self.fields_editable, id(self.source_fields), page.hidden_fields, tuple(structure))
        if key != self.form_key or self.form_layer is None and fillable:
            self._retire_form_layer()
            self.form_key = key
            if fillable:
                from lmmt.ui.forms import FormLayer
                self.form_layer = FormLayer(self.geometry, fillable)
                self.form_layer.notifier.changed.connect(
                    lambda name, value, page_id=page.id: self.form_changed.emit(page_id, name, value))
                self.scene().addItem(self.form_layer)
        if self.form_layer is not None:
            self.form_layer.set_values({**self.form_values, **self.element_values})

    def refresh_elements(self, page):
        if self.page_id != page.id or self.geometry is None:
            return
        state = (page.annotations, page.hidden_fields, self.fields_editable, id(self.source_fields))
        if self.annotation_state == state:
            return
        selected = self.selected_element_id()
        editing = self._suspend_editing()
        self._drop_editors()
        if self.overlay is not None:
            self.scene().removeItem(self.overlay)
        from PySide6.QtWidgets import QGraphicsRectItem
        self.overlay = QGraphicsRectItem()
        self.overlay.setPen(Qt.PenStyle.NoPen)
        self.overlay.setTransform(QTransform(*self.geometry.scene_matrix()))
        self.scene().addItem(self.overlay)
        self.elements = {}
        shown = tuple(a for a in page.annotations if self.fields_editable or a.kind != "field")
        for annotation in paint_order(shown + self._virtual_annotations(page)):
            try:
                item = ElementItem(annotation, self, self.overlay)
            except ValueError:
                continue
            self.elements[annotation.id] = item
            item.setSelected(annotation.id == selected)
        self.annotation_state = state
        self._sync_fields(page)
        self._resume_editing(editing)

    def set_find(self, highlights):
        """Mark search matches: ((rects, is_current), ...) in unrotated PDF coordinates."""
        self.find_state = highlights
        if self.geometry is None:
            return
        from PySide6.QtWidgets import QGraphicsRectItem
        if self.find_layer is not None:
            self.scene().removeItem(self.find_layer)
            self.find_layer = None
        if not highlights:
            return
        layer = QGraphicsRectItem()
        layer.setPen(Qt.PenStyle.NoPen)
        layer.setTransform(QTransform(*self.geometry.scene_matrix()))
        layer.setZValue(5)
        for rects, current in highlights:
            for left, bottom, right, top in rects:
                box = QGraphicsRectItem(QRectF(left, -top, right-left, top-bottom), layer)
                box.setPen(QPen(QColor("#ff8800"), 1.5) if current else Qt.PenStyle.NoPen)
                box.setBrush(QColor(255, 136, 0, 120) if current else QColor(255, 214, 0, 110))
                box.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        layer.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.scene().addItem(layer)
        self.find_layer = layer

    def set_decorations(self, decorations):
        if self.geometry is None or decorations == self.decorations:
            return
        if self.decoration_item is not None:
            self.scene().removeItem(self.decoration_item)
            self.decoration_item = None
        self.decorations = decorations
        if decorations:
            self.decoration_item = DecorationItem(*self.geometry.size, decorations)
            self.scene().addItem(self.decoration_item)

    def selected_element_id(self):
        return next((item.annotation.id for item in self.scene().selectedItems()
                     if isinstance(item, ElementItem)), None)

    def delete_selected(self):
        element_id = self.selected_element_id()
        if self.page_id and element_id:
            self.delete_requested.emit(self.page_id, element_id)

    def keyPressEvent(self, event):
        from PySide6.QtWidgets import QGraphicsProxyWidget
        if self.editing_id is not None or isinstance(self.scene().focusItem(), QGraphicsProxyWidget):
            super().keyPressEvent(event)  # Typing belongs to the text being edited.
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_gesture()
            self.selection_mode_requested.emit()
            event.accept()
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected()
            event.accept()
        elif event.key() in self.NUDGE and self.nudge_selected(
                *self.NUDGE[event.key()],
                10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1):
            event.accept()
        else:
            super().keyPressEvent(event)

    NUDGE = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0),
             Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}

    def nudge_selected(self, dx, dy, step=1):
        """Move the selected element by step PDF points in on-screen direction."""
        element_id = self.selected_element_id()
        item = self.elements.get(element_id)
        if item is None or item.is_markup or self.overlay is None:
            return False
        from PySide6.QtCore import QPointF
        origin = self.overlay.mapFromScene(QPointF(0, 0))
        delta = self.overlay.mapFromScene(QPointF(dx*step, dy*step))-origin
        position = item.pos()+delta
        self.changed.emit(self.page_id, element_id, dict(x=position.x(), y=-position.y()))
        return True

    def mousePressEvent(self, event):
        self.activated.emit()
        if self.mode in ("highlight","draw") and self.geometry and event.button() == Qt.MouseButton.LeftButton:
            scene = self.mapToScene(event.position().toPoint())
            if not self.sceneRect().contains(scene):
                return
            point = self.geometry.to_pdf(scene.x(),scene.y())
            self.gesture = dict(mode=self.mode, page_id=self.page_id, geometry=self.geometry,
                                points=[point], settings=dict(self.markup_settings[self.mode]))
            self._update_draft()
            event.accept()
            return
        if self.mode != "select" and self.geometry and event.button() == Qt.MouseButton.LeftButton:
            point = self.mapToScene(event.position().toPoint())
            w, h = self.geometry.size
            if 0 <= point.x() <= w and 0 <= point.y() <= h:
                x, y = self.geometry.to_pdf(point.x(), point.y())
                self.insert_requested.emit(self.page_id, x, y)
                event.accept()
                return
        super().mousePressEvent(event)

    def start_editing(self, element_id, new=False, select_all=False):
        """Edit a text box or post-it in place. A new element left empty is removed again."""
        item = self.elements.get(element_id)
        if item is None or item.annotation.kind != "text":
            return
        self.finish_editing()
        self.editing_id, self.editing_new = element_id, new
        self.scene().clearSelection()
        item.setSelected(True)
        self.setFocus()
        item.begin_edit(select_all=select_all)

    def finish_editing(self, cancelled=False):
        """Close the editor. Only Esc on a new, untouched box takes it away again; any other
        way out keeps the box, so a note can never vanish on its own."""
        item = self.elements.get(self.editing_id)
        if item is None or item.editor is None:
            self.editing_id = None
            return
        page_id, element_id, new = self.page_id, self.editing_id, self.editing_new
        self.editing_id = None
        text, needed = item.end_edit()
        if new and cancelled and not text.strip():
            changes = None  # Nothing was typed: take the empty box away again.
        else:
            changes = {}
            if text != item.data["text"]:
                changes["text"] = text
            if needed > item.data["height"]+.5:
                changes["height"] = needed  # Grow the box so the text always fits.
        from PySide6.QtCore import QTimer
        if changes is None:
            QTimer.singleShot(0, lambda: self.delete_requested.emit(page_id, element_id))
        elif changes:
            QTimer.singleShot(0, lambda: self.changed.emit(page_id, element_id, changes))

    def _suspend_editing(self):
        """Note an open editor before the scene is rebuilt, so typing is not lost."""
        item = self.elements.get(self.editing_id)
        if item is None or item.editor is None:
            return None
        return (self.editing_id, self.editing_new, item.editor.toPlainText(),
                item.editor.textCursor().position())

    def _resume_editing(self, state):
        if state is None:
            return
        element_id, new, text, position = state
        item = self.elements.get(element_id)
        if item is None:
            return
        self.editing_id, self.editing_new = element_id, new
        item.begin_edit(text=text, position=position)


    def cancel_gesture(self):
        active = self.gesture is not None
        self.gesture = None
        if self.draft is not None:
            self.draft.setParentItem(None)
            self.scene().removeItem(self.draft)
            self.draft = None
        return active

    def _gesture_point(self, event):
        point = self.mapToScene(event.position().toPoint())
        w,h = self.geometry.size
        return self.geometry.to_pdf(max(0,min(w,point.x())), max(0,min(h,point.y())))

    def _gesture_annotation(self, final=False):
        gesture = self.gesture
        points, settings = gesture["points"], gesture["settings"]
        if gesture["mode"] == "draw":
            return ink_from_points(points, simplify=final, **settings)
        if settings["mode"] == "text":
            quads, text = selected_text_quads(self.text_map, points[0], points[-1])
        else:
            a = self.geometry.to_view(*points[0])
            b = self.geometry.to_view(*points[-1])
            l,t,r,bottom = min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])
            if r-l < 1 or bottom-t < 1:
                return None
            quads = [[v for x,y in ((l,t),(r,t),(l,bottom),(r,bottom))
                      for v in self.geometry.to_pdf(x,y)]]
            text = ""
        return highlight_from_quads(quads, text=text, **settings)

    def _update_draft(self):
        annotation = self._gesture_annotation()
        if annotation is None:
            if self.draft:
                self.draft.hide()
            return
        data = element_data(annotation)
        if self.draft is None:
            self.draft = DraftMarkup(self.overlay)
            self.draft.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.draft.setZValue(10000)
        self.draft.show()
        self.draft.highlight = annotation.kind == "highlight"
        self.draft.setPath(markup_path(annotation.kind,data))
        self.draft.setPos(data["x"],-data["y"])
        self.draft.setOpacity(data["opacity"])
        self.draft.setBrush(QColor(data["color"]) if self.draft.highlight else Qt.BrushStyle.NoBrush)
        self.draft.setPen(QPen(Qt.PenStyle.NoPen) if self.draft.highlight else QPen(
            QColor(data["color"]),data["stroke_width"],Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))

    def mouseMoveEvent(self, event):
        if self.gesture:
            point = self._gesture_point(event)
            from math import hypot
            last = self.gesture["points"][-1]
            if hypot(point[0]-last[0],point[1]-last[1]) >= .15:
                self.gesture["points"].append(point)
                self._update_draft()
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.gesture and event.button() == Qt.MouseButton.LeftButton:
            point = self._gesture_point(event)
            if point != self.gesture["points"][-1]:
                self.gesture["points"].append(point)
            annotation = self._gesture_annotation(final=True)
            page_id, mode = self.gesture["page_id"], self.gesture["mode"]
            moved = len(self.gesture["points"]) > 1
            self.cancel_gesture()
            if annotation is not None and (mode == "draw" or moved):
                self.created.emit(page_id, annotation)
            elif mode == "highlight":
                self.notice.emit("No selectable text in this drag. Choose Rectangle for scanned pages or images.")
            event.accept()
        else:
            super().mouseReleaseEvent(event)
