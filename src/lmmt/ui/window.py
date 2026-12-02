"""Three-pane organiser with interactive text, image and signature overlays."""
from collections import deque, OrderedDict
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QThreadPool, QTimer, Slot
from PySide6.QtGui import QIcon, QImage, QPixmap, QKeySequence, QAction
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidgetItem, QPushButton, QSplitter, QLabel, QScrollArea,
    QFileDialog, QProgressBar, QComboBox, QMenu, QMessageBox, QGridLayout,
)
from lmmt.conversion.legacy import SUPPORTED_EXTENSIONS
from lmmt.conversion.workspace import Workspace
from lmmt.document import Document
from lmmt.rendering.pdfium import render_page
from lmmt.ui.workers import Task
from lmmt.ui.lists import SourceList, OrganisationList
from lmmt.document.organisation import (
    move_pages, move_sources, remove_sources, delete_pages, duplicate_pages,
    rotate_pages, insert_blank,
)
from lmmt.history import History
from lmmt.export.pdf import export_pdf
from lmmt.ui.canvas import PageCanvas, TextDialog
from lmmt.ui.signatures import SignatureDialog
from lmmt.editing.elements import make_element, update_element, delete_element
from lmmt.editing import add_annotation
from lmmt.editing.assets import image_snapshot, SignatureStore


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Let Me Merge This! - 2.0")
        self.resize(1280, 820)
        self.document = Document()
        self.history = History(self.document)
        self.view_states = {}
        self.icon_cache = OrderedDict()
        self.signature_store = SignatureStore()
        self.pending_asset = None
        self.edit_mode = "select"
        self.workspace = Workspace()
        self.export_pool = QThreadPool(self)
        self.export_pool.setMaxThreadCount(1)
        self.export_task = None
        self.import_pool = QThreadPool(self)
        self.import_pool.setMaxThreadCount(1)
        self.render_pool = QThreadPool(self)
        self.render_pool.setMaxThreadCount(1)
        self.pending = deque()
        self.import_task = None
        self.render_task = None
        self.closing = False
        self.cleaned = False
        self.completed = 0
        self.total = 0
        self.failed = 0
        self.preview_key = None
        self.wanted_preview = None
        self.thumbnail_ids = set()
        self.thumbnail_errors = set()
        self._build()
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    def _build(self):
        splitter = QSplitter()
        self.setCentralWidget(splitter)
        left = QWidget()
        layout = QVBoxLayout(left)
        layout.setContentsMargins(8, 8, 8, 8)
        button = QPushButton("Import...")
        button.clicked.connect(self.choose_files)
        layout.addWidget(button)
        self.sources = SourceList(self.import_files, self.move_source_items)
        self.sources.setToolTip("Drop PDF, Office or image files here")
        layout.addWidget(self.sources, 4)
        reserve = QWidget()
        reserve.setMinimumHeight(70)
        tools = QVBoxLayout(reserve)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.addStretch()
        self._build_editing_tools(tools)
        self.save_button = QPushButton("Save PDF")
        self.save_button.clicked.connect(lambda: self.save_pdf(False))
        tools.addWidget(self.save_button)
        layout.addWidget(reserve, 1)
        splitter.addWidget(left)

        self.thumbnails = OrganisationList(self.move_page_items, "application/x-lmmt-pages")
        self.thumbnails.setIconSize(QSize(120, 156))
        self.thumbnails.setSpacing(4)
        self.thumbnails.setUniformItemSizes(True)

        self.thumbnails.currentRowChanged.connect(self._selection_changed)
        self.thumbnails.itemSelectionChanged.connect(self._highlight_sources)
        self.sources.itemSelectionChanged.connect(lambda: self._source_clicked(None))
        self._organisation_actions()
        splitter.addWidget(self.thumbnails)

        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(8, 8, 8, 8)
        controls = QHBoxLayout()
        controls.addStretch()
        self.zoom = QComboBox()
        self.zoom.addItems(["Fit page", "50%", "75%", "100%", "125%", "150%", "200%"])
        self.zoom.currentIndexChanged.connect(self._request_preview)
        controls.addWidget(self.zoom)
        layout.addLayout(controls)
        self.preview = PageCanvas()
        self.preview.changed.connect(self.change_element)
        self.preview.insert_requested.connect(self.insert_element)
        self.preview.delete_requested.connect(self.remove_element)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.preview)
        layout.addWidget(self.scroll)
        splitter.addWidget(right)
        splitter.setSizes([256, 192, 832])
        for i in range(3):
            splitter.setCollapsible(i, False)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(180)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().showMessage("Drop files into the left pane or choose Import")
        action = QAction("Import", self)
        action.setShortcut(QKeySequence.StandardKey.Open)
        action.triggered.connect(self.choose_files)
        self.addAction(action)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #f3f4f5; color: #24272b; }
            QListWidget, QScrollArea { background: #e8eaed; border: 0; }
            QListWidget::item { padding: 6px; border-radius: 4px; }
            QListWidget::item:selected { background: #cdd9e7; color: #162536; }
            QPushButton, QComboBox { padding: 5px 9px; border: 1px solid #c5c9ce;
                border-radius: 4px; background: #fafafa; }
            QSplitter::handle { background: #d3d6da; width: 3px; }
        """)

    def choose_files(self):
        patterns = " ".join("*" + ext for ext in sorted(SUPPORTED_EXTENSIONS))
        paths, _ = QFileDialog.getOpenFileNames(self, "Import files", "", f"Documents ({patterns})")
        self.import_files(paths)

    def import_files(self, paths):
        if self.closing:
            return
        for path in paths:
            item = QListWidgetItem(f"{Path(path).name}  -  Queued")
            item.setToolTip(str(path))
            self.sources.addItem(item)
            self.pending.append((path, item))
            self.total += 1
        self._start_import()

    def _start_import(self):
        if self.import_task or not self.pending or self.closing:
            return
        path, item = self.pending.popleft()
        item.setText(f"{Path(path).name}  -  Converting - ")
        self.progress.show()
        self.progress.setRange(0, 0)
        self.statusBar().showMessage(
            f"Importing {self.completed + 1}/{self.total}: {Path(path).name}")
        task = Task((path, item), lambda: self.workspace.import_file(path))
        task.signals.done.connect(self._import_done, Qt.ConnectionType.QueuedConnection)
        self.import_task = task
        self.import_pool.start(task)

    @Slot(object, object, str)
    def _import_done(self, token, result, error):
        self.import_task = None
        self.completed += 1
        path, item = token
        if error:
            self.failed += 1
            item.setText(f"{Path(path).name}  -  Failed")
            item.setToolTip(f"{path}\n{error}")
        elif not self.closing:
            source, count = result
            item.setData(Qt.ItemDataRole.UserRole, source.id)
            self.apply_document(self.document.add_source(source, count))
        if self.pending and not self.closing:
            self._start_import()
        else:
            self.progress.setRange(0, max(1, self.total))
            self.progress.setValue(self.completed)
            self.statusBar().showMessage(
                f"{self.completed}/{self.total} imported  -  {self.failed} failed"
                + ("  -  Hover over failed files for details" if self.failed else ""))

    def _selection_changed(self, row):
        self.preview_key = None
        self.preview.clear()
        self.preview.setText("Loading - ")
        self._request_preview()

    def _request_preview(self, *args):
        row = self.thumbnails.currentRow()
        if row < 0 or row >= len(self.document.pages):
            self.wanted_preview = None
            self.preview_key = None
            self.preview.clear()
            self.preview.setText("No page selected")
            self.preview.adjustSize()
            return
        page = self.document.pages[row]
        if self.zoom.currentIndex() == 0:
            size = self.scroll.viewport().size()
            box = (max(32, size.width() - 24), max(32, size.height() - 24))
        else:
            # PDFium resolves the exact aspect ratio; zoom uses a 72-DPI page box.
            box = None
        self.wanted_preview = (page.id, self.zoom.currentText(), box, page.rotation)
        self.preview.setEnabled(self.preview_key == self.wanted_preview)
        if self.preview_key == self.wanted_preview:
            self.preview.refresh_elements(page)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "zoom"):
            self._request_preview()

    def _visible_rows(self):
        viewport = self.thumbnails.viewport().rect()
        # Derive visible rows without scanning every page.
        top = self.thumbnails.indexAt(viewport.topLeft()).row()
        if top < 0:
            top = max(0, self.thumbnails.verticalScrollBar().value() // 190)
        return range(max(0, top - 1),
                     min(self.thumbnails.count(), top + viewport.height() // 186 + 3))

    def _tick(self):
        if self.closing:
            if (self.import_pool.activeThreadCount() == 0
                    and self.render_pool.activeThreadCount() == 0
                    and self.export_pool.activeThreadCount() == 0):
                self.workspace.close()
                self.cleaned = True
                self.close()
            return
        self._request_preview()
        if self.render_task:
            return
        if self.wanted_preview and self.wanted_preview != self.preview_key:
            self._start_render("preview", self.wanted_preview)
            return
        visible = list(self._visible_rows())
        keep = {self.document.pages[r].id for r in visible}
        for page_id in self.thumbnail_ids - keep:
            row = self._row_for_id(page_id)
            if row is not None:
                self.thumbnails.item(row).setIcon(QIcon())
        self.thumbnail_ids.intersection_update(keep)
        for row in visible:
            page_id = self.document.pages[row].id
            if page_id not in self.thumbnail_ids | self.thumbnail_errors:
                content = self._content_key(self.document.pages[row])
                if content in self.icon_cache:
                    self.thumbnails.item(row).setIcon(self.icon_cache[content])
                    self.icon_cache.move_to_end(content)
                    self.thumbnail_ids.add(page_id)
                    continue
                self._start_render("thumbnail", (page_id, "", (120, 156), self.document.pages[row].rotation,
                                                  self.document.pages[row].annotations))
                break

    def _row_for_id(self, page_id):
        # Stable IDs resolve against the current order.
        return next((i for i, p in enumerate(self.document.pages) if p.id == page_id), None)

    def _start_render(self, kind, key):
        row = self._row_for_id(key[0])
        if row is None:
            return
        page = self.document.pages[row]
        source = next(s for s in self.document.sources if s.id == page.source_id)
        def render():
            if key[2] is None:
                # Read PDF dimensions in the same serialized rendering worker.
                from lmmt.rendering.pdfium import render_zoom
                image = render_zoom(source.pdf_path, page.source_page_index,
                                    int(key[1][:-1]) / 100, page.rotation)
            else:
                image = render_page(source.pdf_path, page.source_page_index, *key[2], page.rotation)
            try:
                from lmmt.rendering.pdfium import page_geometry
                geometry = page_geometry(source.pdf_path, page.source_page_index, page.rotation)
                result = QImage(image.tobytes(), image.width, image.height,
                                image.width * 3, QImage.Format.Format_RGB888).copy()
                if kind == "thumbnail" and page.annotations:
                    from lmmt.editing.composite import composite_image
                    result = composite_image(result, geometry, page.annotations)
                return (result, geometry) if kind == "preview" else result
            finally:
                image.close()
        task = Task((kind, key), render)
        task.signals.done.connect(self._render_done, Qt.ConnectionType.QueuedConnection)
        self.render_task = task
        self.render_pool.start(task)

    @Slot(object, object, str)
    def _render_done(self, token, image, error):
        self.render_task = None
        if self.closing:
            return
        kind, key = token
        row = self._row_for_id(key[0])
        if row is None or self.document.pages[row].rotation != key[3]:
            return
        if kind == "thumbnail" and len(key) > 4 and self.document.pages[row].annotations != key[4]:
            return
        if kind == "preview":
            if key != self.wanted_preview:
                return
            self.preview_key = key
            if error:
                self.preview.setText(f"Preview unavailable\n{error}")
                self.preview.adjustSize()
            else:
                bitmap, geometry = image
                self.preview.set_page(bitmap, geometry, self.document.pages[row])
                self.preview.mode = self.edit_mode
                self.preview.setEnabled(True)
        else:
            row = self._row_for_id(key[0])
            if row is None:
                return
            item = self.thumbnails.item(row)
            if error:
                self.thumbnail_errors.add(key[0])
                item.setToolTip(f"Thumbnail unavailable: {error}")
            else:
                item.setIcon(QIcon(QPixmap.fromImage(image)))
                self.thumbnail_ids.add(key[0])
                content = self._content_key(self.document.pages[row])
                self.icon_cache[content] = item.icon()
                self.icon_cache.move_to_end(content)
                while len(self.icon_cache) > 128:
                    self.icon_cache.popitem(last=False)

    def closeEvent(self, event):
        if self.cleaned:
            self.timer.stop()
            event.accept()
        else:
            self.closing = True
            self.pending.clear()
            self.setEnabled(False)
            self.statusBar().showMessage("Finishing active work and cleaning temporary files - ")
            event.ignore()

    def selected_page_ids(self):
        return [self.thumbnails.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.thumbnails.count()) if self.thumbnails.item(i).isSelected()]

    def _content_key(self, page):
        return (page.source_id, page.source_page_index, page.rotation, page.annotations)

    def _remember_view(self):
        item = self.thumbnails.currentItem()
        self.view_states[id(self.document)] = (
            self.document, self.selected_page_ids(),
            item.data(Qt.ItemDataRole.UserRole) if item else None)

    def apply_document(self, document, select_ids=None):
        if document == self.document:
            return
        self._remember_view()
        old_row = self.thumbnails.currentRow()
        state = self.view_states[id(self.document)]
        self.history.apply(document)
        self._sync_document(document, select_ids if select_ids is not None else state[1],
                            state[2], old_row)

    def _sync_document(self, document, selected, current, old_row=0):
        old_pages = {p.id: p for p in self.document.pages}
        self.document = document
        self.sources.blockSignals(True)
        self.thumbnails.blockSignals(True)
        # Reuse actual items so unchanged visible thumbnails never rerender on moves.
        old_items = {}
        while self.thumbnails.count():
            item = self.thumbnails.takeItem(0)
            old_items[item.data(Qt.ItemDataRole.UserRole)] = item
        self.thumbnail_ids.clear()
        self.thumbnail_errors = {
            p.id for p in document.pages if p.id in self.thumbnail_errors
            and p.id in old_pages and self._content_key(p) == self._content_key(old_pages[p.id])
        }
        sources = {s.id: s for s in document.sources}
        for index, page in enumerate(document.pages):
            item = old_items.get(page.id, QListWidgetItem())
            old = old_pages.get(page.id)
            if old is None or self._content_key(old) != self._content_key(page):
                item.setIcon(self.icon_cache.get(self._content_key(page), QIcon()))
            if not item.icon().isNull():
                self.thumbnail_ids.add(page.id)
            item.setText(str(index + 1))
            item.setSizeHint(QSize(132, 186))
            item.setData(Qt.ItemDataRole.UserRole, page.id)
            item.setToolTip(f"{sources[page.source_id].original_path.name} | Page {page.source_page_index + 1}")
            self.thumbnails.addItem(item)
            item.setSelected(page.id in selected)
        old_sources = {}
        pending = []
        while self.sources.count():
            item = self.sources.takeItem(0)
            source_id = item.data(Qt.ItemDataRole.UserRole)
            if source_id:
                old_sources[source_id] = item
            else:
                pending.append(item)
        for source in document.sources:
            item = old_sources.get(source.id, QListWidgetItem())
            count = sum(p.source_id == source.id for p in document.pages)
            name = "Blank pages" if source.original_path.name == "blank.pdf" else source.original_path.name
            item.setText(f"{name} | {source.original_path.suffix[1:].upper()} | {count} {'page' if count == 1 else 'pages'}")
            item.setData(Qt.ItemDataRole.UserRole, source.id)
            item.setToolTip(str(source.original_path))
            self.sources.addItem(item)
        for item in pending:
            self.sources.addItem(item)
        row = self._row_for_id(current)
        if row is None and document.pages:
            row = min(max(old_row, 0), len(document.pages) - 1)
        if row is not None:
            # NoUpdate retains multi-selection rather than collapsing it.
            from PySide6.QtCore import QItemSelectionModel
            self.thumbnails.setCurrentRow(row, QItemSelectionModel.SelectionFlag.NoUpdate)
            if not self.thumbnails.selectedItems():
                self.thumbnails.item(row).setSelected(True)
        self.sources.blockSignals(False)
        self.thumbnails.blockSignals(False)
        self._highlight_sources()
        self._request_preview()

    def undo(self):
        self._restore_history(False)

    def redo(self):
        self._restore_history(True)

    def _restore_history(self, redo):
        self._remember_view()
        document = self.history.redo() if redo else self.history.undo()
        state = self.view_states.get(id(document), (document, [], None))
        self._sync_document(document, state[1], state[2], self.thumbnails.currentRow())

    def move_page_items(self, ids, index):
        self.apply_document(move_pages(self.document, ids, index))

    def move_source_items(self, ids, index):
        self.apply_document(move_sources(self.document, ids, index))

    def remove_source_items(self):
        ids = [item.data(Qt.ItemDataRole.UserRole) for item in self.sources.selectedItems()
               if item.data(Qt.ItemDataRole.UserRole)]
        if ids:
            self.apply_document(remove_sources(self.document, ids))

    def delete_selected_pages(self):
        self.apply_document(delete_pages(self.document, self.selected_page_ids()))

    def duplicate_selected_pages(self):
        ids = set(self.selected_page_ids())
        document = duplicate_pages(self.document, ids)
        new_ids = [p.id for p in document.pages if p.id not in {p.id for p in self.document.pages}]
        self.apply_document(document, new_ids)
        if new_ids:
            from PySide6.QtCore import QItemSelectionModel
            self.thumbnails.setCurrentRow(
                self._row_for_id(new_ids[0]), QItemSelectionModel.SelectionFlag.NoUpdate)

    def rotate_selected_pages(self, degrees=90):
        self.apply_document(rotate_pages(self.document, self.selected_page_ids(), degrees))

    def insert_blank_page(self):
        source = self.workspace.blank_source()
        index = self.thumbnails.currentRow()
        index = index + 1 if index >= 0 else len(self.document.pages)
        document = insert_blank(self.document, source, index)
        self.apply_document(document, [document.pages[index].id])
        self.thumbnails.setCurrentRow(index)

    def _highlight_sources(self):
        selected = set(self.selected_page_ids())
        source_ids = {p.source_id for p in self.document.pages if p.id in selected}
        self.sources.blockSignals(True)
        for i in range(self.sources.count()):
            item = self.sources.item(i)
            item.setSelected(item.data(Qt.ItemDataRole.UserRole) in source_ids)
        self.sources.blockSignals(False)

    def _source_clicked(self, item):
        ids = {i.data(Qt.ItemDataRole.UserRole) for i in self.sources.selectedItems()}
        first = None
        self.thumbnails.blockSignals(True)
        for row, page in enumerate(self.document.pages):
            self.thumbnails.item(row).setSelected(page.source_id in ids)
            if first is None and page.source_id in ids:
                first = row
        if first is not None:
            from PySide6.QtCore import QItemSelectionModel
            self.thumbnails.setCurrentRow(first, QItemSelectionModel.SelectionFlag.NoUpdate)
            self.thumbnails.scrollToItem(self.thumbnails.item(first))
        self.thumbnails.blockSignals(False)
        self._request_preview()

    def _organisation_actions(self):
        def action(widget, text, shortcut, callback):
            result = QAction(text, widget)
            result.setShortcut(shortcut)
            result.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            result.triggered.connect(callback)
            widget.addAction(result)
            return result
        self.page_actions = [
            action(self.thumbnails, "Delete pages", "Delete", self.delete_selected_pages),
            action(self.thumbnails, "Duplicate pages", "Ctrl+D", self.duplicate_selected_pages),
            action(self.thumbnails, "Rotate clockwise", "Ctrl+R", lambda: self.rotate_selected_pages(90)),
            action(self.thumbnails, "Rotate counterclockwise", "Ctrl+Shift+R",
                   lambda: self.rotate_selected_pages(-90)),
            action(self.thumbnails, "Insert blank page", "Ctrl+Shift+B", self.insert_blank_page),
            action(self.thumbnails, "Extract selected pages...", "Ctrl+E", lambda: self.save_pdf(True)),
        ]
        self.source_actions = [
            action(self.sources, "Remove source files", "Delete", self.remove_source_items)]
        for widget, actions in ((self.thumbnails, self.page_actions), (self.sources, self.source_actions)):
            widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            widget.customContextMenuRequested.connect(
                lambda position, w=widget, a=actions: self._context_menu(w, a, position))
        for text, shortcut, callback in (
                ("Undo", "Ctrl+Z", self.undo), ("Redo", "Ctrl+Shift+Z", self.redo),
                ("Redo", "Ctrl+Y", self.redo), ("Save PDF", "Ctrl+S", lambda: self.save_pdf(False))):
            a = QAction(text, self)
            a.setShortcut(shortcut)
            a.triggered.connect(callback)
            self.addAction(a)

    def _context_menu(self, widget, actions, position):
        item = widget.itemAt(position)
        if item and not item.isSelected():
            widget.setCurrentItem(item)
        menu = QMenu(widget)
        for action in actions:
            menu.addAction(action)
        menu.exec(widget.viewport().mapToGlobal(position))

    def save_pdf(self, extract=False):
        if self.export_task or not self.document.pages:
            return
        ids = tuple(self.selected_page_ids()) if extract else None
        if extract and not ids:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Extract pages" if extract else "Save PDF", "", "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        self.export_to(path, ids)

    def export_to(self, path, ids=None):
        if self.export_task:
            return
        document = self.document
        protected = tuple(self.workspace.protected_paths)
        task = Task(str(path), lambda: export_pdf(document, path, ids, protected))
        task.signals.done.connect(self._export_done, Qt.ConnectionType.QueuedConnection)
        self.export_task = task
        self.save_button.setEnabled(False)
        self.statusBar().showMessage("Saving PDF...")
        self.export_pool.start(task)

    @Slot(object, object, str)
    def _export_done(self, path, result, error):
        self.export_task = None
        self.save_button.setEnabled(True)
        if self.closing:
            return
        if error:
            self.statusBar().showMessage(f"Save failed: {error}")
            QMessageBox.warning(self, "Could not save PDF", error)
        else:
            self.statusBar().showMessage(f"Saved {path}")


    def _build_editing_tools(self, tools):
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(3)
        labels = [("Select", "select"), ("Add text", "text"),
                  ("Add signature", "signature"), ("Insert image", "image")]
        self.mode_buttons = {}
        for index, (label, mode) in enumerate(labels):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setChecked(mode == "select")
            button.clicked.connect(lambda checked=False, m=mode: self.set_edit_mode(m))
            self.mode_buttons[mode] = button
            grid.addWidget(button, index // 2, index % 2)
        delete = QPushButton("Delete element")
        delete.clicked.connect(lambda: self.preview.delete_selected())
        grid.addWidget(delete, 2, 0, 1, 2)
        undo, redo = QPushButton("Undo"), QPushButton("Redo")
        undo.clicked.connect(self.undo)
        redo.clicked.connect(self.redo)
        grid.addWidget(undo, 3, 0)
        grid.addWidget(redo, 3, 1)
        tools.addLayout(grid)

    def set_edit_mode(self, mode):
        # A cancelled picker keeps the previous tool selected.
        for key, button in self.mode_buttons.items():
            button.setChecked(key == self.edit_mode)
        if mode in ("image", "signature"):
            try:
                path = None
                if mode == "signature":
                    dialog = SignatureDialog(self.signature_store, self)
                    if dialog.exec() != dialog.DialogCode.Accepted:
                        return
                    path = dialog.path
                    if dialog.original_path:
                        self.workspace.protected_paths.add(Path(dialog.original_path).resolve())
                if path is None:
                    path, _ = QFileDialog.getOpenFileName(
                        self, "Choose signature" if mode == "signature" else "Choose image",
                        "", "Images (*.png *.jpg *.jpeg)")
                    if not path:
                        return
                self.pending_asset = image_snapshot(path)
                self.workspace.protected_paths.add(Path(path).resolve())
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Could not import image", str(error))
                return
        self.edit_mode = mode
        for key, button in self.mode_buttons.items():
            button.setChecked(key == mode)
        self.preview.mode = mode
        self.statusBar().showMessage(
            "Select an element; drag to move, use the lower-right handle to resize, double-click text to edit"
            if mode == "select" else "Click on the page to place the element")

    def insert_element(self, page_id, x, y):
        if self.preview.page_id != page_id or self.preview.geometry is None:
            return
        angle = self.preview.geometry.rotation
        if self.edit_mode == "text":
            properties = dict(text="Text", font="Arial", size=12, color="#000000", align="left")
            dialog = TextDialog(properties, self)
            if dialog.exec() != dialog.DialogCode.Accepted:
                return
            element = make_element("text", x, y, 180, 60, angle, **dialog.properties())
        elif self.edit_mode in ("image", "signature") and self.pending_asset:
            encoded, (width, height) = self.pending_asset
            display_width = min(180, self.preview.geometry.size[0] / 2)
            element = make_element(self.edit_mode, x, y, display_width, display_width*height/width,
                                   angle, image_base64=encoded)
        else:
            return
        self.apply_document(add_annotation(self.document, page_id, element))
        self.set_edit_mode("select")
        self.preview.refresh_elements(self.document.pages[self._row_for_id(page_id)])
        item = self.preview.elements.get(element.id)
        if item:
            item.setSelected(True)

    def change_element(self, page_id, element_id, changes):
        row = self._row_for_id(page_id)
        if row is None or element_id not in {a.id for a in self.document.pages[row].annotations}:
            return
        self.apply_document(update_element(self.document, page_id, element_id, **changes))

    def remove_element(self, page_id, element_id):
        row = self._row_for_id(page_id)
        if row is not None and element_id in {a.id for a in self.document.pages[row].annotations}:
            self.apply_document(delete_element(self.document, page_id, element_id))
