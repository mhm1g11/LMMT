"""Continuous page layout with bounded live canvases and lazy raster requests."""
from bisect import bisect_right
from lmmt.ui.empty import EmptyWorkspace
from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtWidgets import QScrollArea, QWidget, QLabel


class DocumentScroll(QScrollArea):
    visible_page = Signal(int)
    zoom_step = Signal(int)

    def __init__(self, factory):
        super().__init__()
        self.factory = factory
        self.empty_logo = EmptyWorkspace(self.viewport())
        self.empty_logo.show()
        self.body = QWidget()
        self.setWidget(self.body)
        self.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.pages = ()
        self.sizes = {}
        self.slots = {}
        self.canvases = {}
        self.keys = {}
        self.positions = []
        self.boxes = []
        self.zoom = "Fit page"
        self.signature = None
        self.active_id = None
        self._index = {}
        self._view = None
        self.body_width = 0
        self._wheel = 0
        self.verticalScrollBar().valueChanged.connect(self._scrolled)

    def configure(self, pages, sizes, zoom):
        self.empty_logo.setVisible(not pages)
        self.empty_logo.setGeometry(self.viewport().rect())
        self.empty_logo.raise_()
        view = (zoom, self.viewport().width(), self.viewport().height())
        # Fast path: the same immutable page tuple and view need no layout pass.
        if pages is self.pages and view == self._view and self.signature is not None:
            self.sizes = sizes
            return
        self._view = view
        signature = (tuple((p.id, p.source_id, p.source_page_index, p.rotation) for p in pages), *view)
        old_index = self.index(self.active_id)
        old_y = self.positions[old_index] if old_index is not None else 0
        self.pages, self.sizes, self.zoom = pages, sizes, zoom
        self._index = {p.id: i for i, p in enumerate(pages)}
        if signature == self.signature:
            return
        blocker = QSignalBlocker(self.verticalScrollBar())
        self.signature = signature
        anchor = self.active_id
        offset = self.verticalScrollBar().value()-old_y
        keep = {p.id for p in pages}
        for page_id in list(self.slots):
            if page_id not in keep:
                self._release(page_id)
                self.slots.pop(page_id).deleteLater()
        y, width = 12, max(32, self.viewport().width())
        self.positions, self.boxes = [], []
        for page in pages:
            w, h, rotation = sizes.get((page.source_id, page.source_page_index), (595, 842, 0))
            if (rotation+page.rotation) % 180:
                w, h = h, w
            scale = min(max(32, self.viewport().width()-24)/w,
                        max(32, self.viewport().height()-24)/h) if zoom == "Fit page" else int(zoom[:-1])/100
            # Explicit zoom matches PDFium's 4096-pixel ceiling. Fit rendering
            # follows the viewport, including on very large high-DPI displays.
            if zoom != "Fit page":
                scale = min(scale, 4096/self.devicePixelRatioF()/max(w, h))
            pw, ph = max(1, round(w*scale)), max(1, round(h*scale))
            self.positions.append(y)
            self.boxes.append((pw, ph))
            width = max(width, pw+24)
            y += ph+18
        self.body_width = width
        self.body.resize(width, max(y, self.viewport().height()))
        for page_id, slot in self.slots.items():
            self._place(slot, self._index[page_id])
        index = self.index(anchor)
        if index is not None:
            self.verticalScrollBar().setValue(self.positions[index]+offset)
        # The scroll bar's signals are blocked here, and the scroll area moves the pages
        # only through them: move the pages to match, or the view stays blank until the
        # next scroll (seen after dragging a page far down a long document).
        self.body.move(-self.horizontalScrollBar().value(), -self.verticalScrollBar().value())
        self.place_slots()

    def _place(self, slot, i):
        w, h = self.boxes[i]
        slot.setGeometry((self.body_width-w)//2, self.positions[i], w, h)
        slot.setAccessibleName(f"Page {i+1} of {len(self.pages)}")

    def _ensure_slot(self, page_id):
        slot = self.slots.get(page_id)
        if slot is None:
            slot = QLabel("Loading...", self.body)
            slot.setAlignment(Qt.AlignmentFlag.AlignCenter)
            slot.setStyleSheet("background: white; color: #8a8e95; border-radius: 2px;")
            self._place(slot, self._index[page_id])
            slot.show()
            self.slots[page_id] = slot
        return slot

    def place_slots(self, margin=2):
        """Keep page placeholders only near the viewport; layout itself is arithmetic."""
        wanted = {self.pages[i].id for i in self.visible_indices(margin)}
        wanted.update(self.canvases)
        if self.active_id in self._index:
            wanted.add(self.active_id)
        for page_id in list(self.slots):
            if page_id not in wanted:
                self._release(page_id)
                self.slots.pop(page_id).deleteLater()
        for page_id in wanted:
            self._ensure_slot(page_id)

    def wheelEvent(self, event):
        """Ctrl+scroll (Cmd+scroll on a Mac) zooms; plain scrolling moves through the pages."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            # One step per wheel notch; smooth trackpad deltas add up to the same notch.
            self._wheel += event.angleDelta().y()
            steps = int(self._wheel/120)
            self._wheel -= steps*120
            if steps:
                self.zoom_step.emit(steps)
            event.accept()
            return
        self._wheel = 0
        super().wheelEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"empty_logo"):
            self.empty_logo.setGeometry(self.viewport().rect())

    def index(self, page_id):
        return self._index.get(page_id)

    def visible_indices(self, margin=1):
        if not self.pages:
            return range(0)
        top = max(0, bisect_right(self.positions, self.verticalScrollBar().value())-1)
        bottom = bisect_right(self.positions, self.verticalScrollBar().value()+self.viewport().height())
        return range(max(0, top-margin), min(len(self.pages), bottom+margin))

    def materialize(self, page_id):
        if page_id not in self.canvases:
            slot = self._ensure_slot(page_id)
            canvas = self.factory(page_id)
            canvas.setParent(slot)
            canvas.show()
            self.canvases[page_id] = canvas
        return self.canvases[page_id]

    def trim(self):
        keep = {self.pages[i].id for i in self.visible_indices()}
        if self.active_id:
            keep.add(self.active_id)
        for page_id in list(self.canvases):
            if page_id not in keep:
                self._release(page_id)
        self.place_slots()

    def _release(self, page_id):
        canvas = self.canvases.pop(page_id, None)
        self.keys.pop(page_id, None)
        if canvas:
            canvas.cancel_gesture()
            canvas.scene().blockSignals(True)
            canvas.hide()
            canvas.deleteLater()

    def go_to(self, page_id):
        index = self.index(page_id)
        if index is not None:
            self.active_id = page_id
            # Do not block the scroll bar's signals: the scroll area itself listens to them
            # to move the pages, and without that the view only caught up on the next
            # scroll. Just keep this jump from reporting a different "visible" page.
            self._jumping = True
            try:
                self.verticalScrollBar().setValue(self.positions[index]-12)
            finally:
                self._jumping = False
            self.place_slots()
            self.viewport().update()

    def _scrolled(self):
        self.place_slots()
        if getattr(self, "_jumping", False):
            return
        indices = list(self.visible_indices(0))
        if not indices:
            return
        top, bottom = self.verticalScrollBar().value(), self.verticalScrollBar().value()+self.viewport().height()
        # Most visible page wins; this remains stable while crossing a page gap.
        index = max(indices, key=lambda i: min(bottom, self.positions[i]+self.boxes[i][1])-max(top,self.positions[i]))
        self.visible_page.emit(index)
