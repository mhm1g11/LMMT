"""Compact three-pane document browser. No page editing or reordering."""
from collections import deque
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QThreadPool, QTimer, Slot
from PySide6.QtGui import QIcon, QImage, QPixmap, QKeySequence, QAction
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QListWidget,
    QListWidgetItem, QPushButton, QSplitter, QLabel, QScrollArea,
    QFileDialog, QProgressBar, QComboBox, QAbstractItemView,
)
from lmmt.conversion.legacy import SUPPORTED_EXTENSIONS
from lmmt.conversion.workspace import Workspace
from lmmt.document import Document
from lmmt.rendering.pdfium import render_page
from lmmt.ui.workers import Task


class SourceList(QListWidget):
    def __init__(self, import_files):
        super().__init__()
        self.import_files = import_files
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self.import_files(paths)
        event.acceptProposedAction()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Let Me Merge This! Â· 2.0")
        self.resize(1280, 820)
        self.document = Document()
        self.workspace = Workspace()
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
        button = QPushButton("Importâ€¦")
        button.clicked.connect(self.choose_files)
        layout.addWidget(button)
        self.sources = SourceList(self.import_files)
        self.sources.setToolTip("Drop PDF, Office or image files here")
        layout.addWidget(self.sources, 4)
        reserve = QWidget()
        reserve.setMinimumHeight(100)
        layout.addWidget(reserve, 1)
        splitter.addWidget(left)

        self.thumbnails = QListWidget()
        self.thumbnails.setIconSize(QSize(120, 156))
        self.thumbnails.setSpacing(4)
        self.thumbnails.setUniformItemSizes(True)
        self.thumbnails.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.thumbnails.currentRowChanged.connect(self._selection_changed)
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
        self.preview = QLabel("Import files to begin")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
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
            item = QListWidgetItem(f"{Path(path).name} Â· Queued")
            item.setToolTip(str(path))
            self.sources.addItem(item)
            self.pending.append((path, item))
            self.total += 1
        self._start_import()

    def _start_import(self):
        if self.import_task or not self.pending or self.closing:
            return
        path, item = self.pending.popleft()
        item.setText(f"{Path(path).name} Â· Convertingâ€¦")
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
            item.setText(f"{Path(path).name} Â· Failed")
            item.setToolTip(f"{path}\n{error}")
        elif not self.closing:
            source, count = result
            self.document = self.document.add_source(source, count)
            item.setText(f"{Path(path).name} Â· {count} pages")
            item.setData(Qt.ItemDataRole.UserRole, source.id)
            for page in self.document.pages[-count:]:
                thumb = QListWidgetItem(str(self.thumbnails.count() + 1))
                thumb.setData(Qt.ItemDataRole.UserRole, page.id)
                thumb.setSizeHint(QSize(132, 186))
                thumb.setToolTip(f"{Path(path).name} Â· Page {page.source_page_index + 1}")
                self.thumbnails.addItem(thumb)
            if self.thumbnails.currentRow() < 0:
                self.thumbnails.setCurrentRow(0)
        if self.pending and not self.closing:
            self._start_import()
        else:
            self.progress.setRange(0, max(1, self.total))
            self.progress.setValue(self.completed)
            self.statusBar().showMessage(
                f"{self.completed}/{self.total} imported Â· {self.failed} failed"
                + (" Â· Hover over failed files for details" if self.failed else ""))

    def _selection_changed(self, row):
        self.preview_key = None
        self.preview.clear()
        self.preview.setText("Loadingâ€¦")
        self._request_preview()

    def _request_preview(self, *args):
        row = self.thumbnails.currentRow()
        if row < 0:
            return
        page = self.document.pages[row]
        if self.zoom.currentIndex() == 0:
            size = self.scroll.viewport().size()
            box = (max(32, size.width() - 24), max(32, size.height() - 24))
        else:
            # PDFium resolves the exact aspect ratio; zoom uses a 72-DPI page box.
            box = None
        self.wanted_preview = (page.id, self.zoom.currentText(), box)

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
                    and self.render_pool.activeThreadCount() == 0):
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
                self._start_render("thumbnail", (page_id, "", (120, 156)))
                break

    def _row_for_id(self, page_id):
        # IDs stay stable; pages are append-only in this milestone.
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
                return QImage(image.tobytes(), image.width, image.height,
                              image.width * 3, QImage.Format.Format_RGB888).copy()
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
        if kind == "preview":
            if key != self.wanted_preview:
                return
            self.preview_key = key
            if error:
                self.preview.setText(f"Preview unavailable\n{error}")
                self.preview.adjustSize()
            else:
                self.preview.setPixmap(QPixmap.fromImage(image))
                self.preview.adjustSize()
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

    def closeEvent(self, event):
        if self.cleaned:
            self.timer.stop()
            event.accept()
        else:
            self.closing = True
            self.pending.clear()
            self.setEnabled(False)
            self.statusBar().showMessage("Finishing active work and cleaning temporary filesâ€¦")
            event.ignore()
