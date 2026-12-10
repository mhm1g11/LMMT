"""Continuous document workspace with interactive PDF-coordinate editing."""
import sys
from collections import deque, OrderedDict
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QThreadPool, QTimer, Slot, QPoint, QRect
from PySide6.QtGui import (QIcon, QImage, QPixmap, QKeySequence, QAction, QActionGroup,
                           QGuiApplication)
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidgetItem, QPushButton, QSplitter, QLabel, QScrollArea,
    QFileDialog, QProgressBar, QComboBox, QMenu, QMessageBox, QToolBar, QDialog, QAbstractItemView,
    QInputDialog, QLineEdit, QApplication, QToolButton,
)
from lmmt.branding import WINDOW_TITLE, APP_NAME, app_icon
from lmmt.conversion.legacy import SUPPORTED_EXTENSIONS
from lmmt.conversion.workspace import Workspace
from lmmt.document import Document, restore_edits
from lmmt.ui.workers import Task
from lmmt.ui.lists import SourceList, OrganisationList, DropZone
from lmmt.document.organisation import (
    move_pages, move_sources, remove_sources, delete_pages, duplicate_pages,
    rotate_pages, insert_blank,
)
from lmmt.history import History
from lmmt.export.pdf import export_pdf
from lmmt.ui.canvas import PageCanvas
from lmmt.ui.signatures import SignatureDialog
from lmmt.editing.elements import (make_element, element_data, update_element, delete_element,
                                   note_count, NOTE_FILL, NOTE_TEXT)
from lmmt.editing import add_annotation
from lmmt.editing.assets import image_snapshot, SignatureStore
from lmmt.ui.chrome import icon, ui_font, window_style, ThumbnailDelegate, NOTE_ROLE
from lmmt.ui import theme
from lmmt.ui.context import ContextToolbar
from lmmt.ui.navigation import PageCounter, FindBar, Finder
from lmmt.ui.scrolling import DocumentScroll
from lmmt.editing.geometry import centred_anchor, rotated_about_center, insertion_size


def render_page(*args, **kwargs):
    from lmmt.rendering.pdfium import render_page as render
    return render(*args, **kwargs)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.fields_editable = False  # Form fields: edit their layout, or fill them in.
        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.document = Document()
        self.history = History(self.document)
        self.view_states = {}
        self.icon_cache = OrderedDict()
        self.page_decorations = {}
        self.signature_store = SignatureStore()
        self.pending_asset = None
        self.edit_mode = "select"
        self.tool_settings = {
            "highlight": dict(color="#ffe066", opacity=.4, mode="text"),
            "draw": dict(color="#30343a", stroke_width=2, opacity=1),
        }
        self.workspace = Workspace()
        self.export_pool = QThreadPool(self)
        self.export_pool.setMaxThreadCount(1)
        self.export_task = None
        self.output_dialog = None
        self.import_pool = QThreadPool(self)
        self.import_pool.setMaxThreadCount(1)
        self.render_pool = QThreadPool(self)
        self.render_pool.setMaxThreadCount(1)
        self.find_pool = QThreadPool(self)
        self.find_pool.setMaxThreadCount(1)
        self.pending = deque()
        self.import_task = None
        self.retry_passwords = {}
        self.asking_password = False
        self.render_task = None
        self.closing = False
        self.cleaned = False
        self.completed = 0
        self.total = 0
        self.failed = 0
        self.page_sizes = {}
        self.preview_key = None
        self.wanted_preview = None
        self.thumbnail_ids = set()
        self.thumbnail_errors = set()
        self._build()
        self.timer = QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        # Unsaved work: changes since the last full save, kept safe by an autosave.
        self.unsaved = False
        self.importing_quietly = False
        self.close_after_save = False
        self.autosave_task = None
        self.home_path = None  # The opened PDF that Save writes back to.
        self.converter_needed = []  # Office files waiting for the converter download.
        self.converter_offered = False
        from lmmt.ui.recovery import AUTOSAVE_SECONDS
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(AUTOSAVE_SECONDS*1000)
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start()

    def _build(self):
        self.setFont(ui_font())
        # Tall enough for the menu bar and every tool-rail button without overflow.
        self.setMinimumSize(780, 610)
        self._context_state = None
        self._last_dpr = self.devicePixelRatioF()
        self.splitter = QSplitter()
        self.setCentralWidget(self.splitter)
        self.source_panel = QWidget()
        self.source_panel.setMinimumWidth(180)
        self.source_panel.resize(250, 600)
        self.source_layout = QVBoxLayout(self.source_panel)
        self.source_layout.setContentsMargins(6, 6, 6, 6)
        self.source_layout.setSpacing(6)
        self.drop_zone = DropZone(self.choose_files, self.import_files)
        self.source_layout.addWidget(self.drop_zone)
        self.sources = SourceList(self.import_files, self.move_source_items)
        self.sources.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.sources.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.source_layout.addWidget(self.sources, 1)
        self.splitter.addWidget(self.source_panel)

        self.thumbnails = OrganisationList(self.move_page_items, "application/x-lmmt-pages")
        self.thumbnails.setMinimumWidth(130)
        self.thumbnails.setMaximumWidth(150)
        self.thumbnails.setIconSize(QSize(104, 132))
        self.thumbnails.setSpacing(2)
        self.thumbnails.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.thumbnails.setUniformItemSizes(True)
        self.thumbnails.setItemDelegate(ThumbnailDelegate(self.thumbnails))
        self.thumbnails.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thumbnails.currentRowChanged.connect(self._selection_changed)
        self.thumbnails.itemClicked.connect(
            lambda item: self.scroll.go_to(item.data(Qt.ItemDataRole.UserRole)))
        self.thumbnails.itemSelectionChanged.connect(self._highlight_sources)
        self.sources.itemSelectionChanged.connect(lambda: self._source_clicked(None))
        self.sources.itemDoubleClicked.connect(self._show_import_error)
        self._organisation_actions()
        self.splitter.addWidget(self.thumbnails)

        right = QWidget()
        right.setMinimumWidth(400)
        layout = QVBoxLayout(right)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(5)
        self.context_surface = QWidget()
        self.context_surface.setObjectName("contextSurface")
        controls = QHBoxLayout(self.context_surface)
        controls.setContentsMargins(6,0,6,0)
        controls.setSpacing(8)
        self.context = ContextToolbar()
        self.context.changed.connect(self.change_selected_properties)
        self.context.tool_changed.connect(self.change_markup_settings)
        self.context.delete_requested.connect(lambda: self.preview.delete_selected())
        self.context.fields_mode_changed.connect(self.set_fields_editable)
        self.bar_layout = controls
        controls.insertStretch(0, 1)
        controls.addWidget(self.context)
        # Page counter and search sit in the middle, and make way for the editing controls.
        self.navigation = QWidget()
        self.navigation.setObjectName("contextGroup")
        nav = QHBoxLayout(self.navigation)
        nav.setContentsMargins(0, 0, 0, 0)
        nav.setSpacing(6)
        self.page_counter = PageCounter()
        self.find_button = QToolButton()
        self.find_button.setIcon(icon("search"))
        self.find_button.setIconSize(QSize(18, 18))
        self.find_button.setToolTip("Find in document (Ctrl+F)")
        self.find_button.setAccessibleName("Find in document")
        self.find_button.setCheckable(True)
        nav.addWidget(self.page_counter)
        nav.addWidget(self.find_button)
        controls.addWidget(self.navigation)
        controls.addStretch(1)
        self.page_counter.go_to.connect(self._go_to_row)
        self.find_button.clicked.connect(lambda checked: self.open_find() if checked else self.close_find())
        self.contents_button = QToolButton()
        self.contents_button.setIcon(icon("list-tree"))
        self.contents_button.setIconSize(QSize(18, 18))
        self.contents_button.setCheckable(True)
        self.contents_button.setToolTip("Show or hide the contents (headings and documents)")
        self.contents_button.setAccessibleName("Contents")
        self.contents_button.clicked.connect(lambda checked: self.toggle_contents(checked))
        controls.addWidget(self.contents_button)
        self.zoom = QComboBox()
        self.zoom.addItems(["Fit page", "50%", "75%", "100%", "125%", "150%", "200%"])
        self.zoom.setToolTip("Zoom / fit to page")
        self.zoom.setFixedWidth(120)
        self.zoom.currentIndexChanged.connect(self._request_preview)
        controls.addWidget(self.zoom)
        layout.addWidget(self.context_surface)
        self.find_bar = FindBar()
        self.find_bar.hide()
        layout.addWidget(self.find_bar)
        self.finder = Finder(self.find_pool)
        self.find_bar.query_changed.connect(lambda text: self._run_find())
        self.find_bar.next_requested.connect(lambda: self.finder.step(1))
        self.find_bar.previous_requested.connect(lambda: self.finder.step(-1))
        self.find_bar.closed.connect(self.close_find)
        self.finder.changed.connect(self._find_changed)
        self.find_signature = None
        self.empty_preview = self._make_canvas(None)
        self.preview = self.empty_preview
        self.scroll = DocumentScroll(self._make_canvas)
        self.empty_preview.setParent(self.scroll.body)
        self.empty_preview.setText("")
        self.empty_preview.hide()
        self.scroll.visible_page.connect(self._visible_page_changed)
        self.scroll.zoom_step.connect(self._wheel_zoom)
        layout.addWidget(self.scroll)
        self.splitter.addWidget(right)
        from PySide6.QtWidgets import QTreeWidget, QHeaderView
        self.contents_panel = QWidget()
        self.contents_panel.setObjectName("contentsPanel")
        self.contents_panel.setMinimumWidth(180)
        panel = QVBoxLayout(self.contents_panel)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(0)
        title = QLabel("CONTENTS")
        title.setObjectName("contentsTitle")
        panel.addWidget(title)
        self.contents = QTreeWidget()
        self.contents.setObjectName("contents")
        self.contents.setColumnCount(2)
        self.contents.setHeaderHidden(True)
        self.contents.header().setStretchLastSection(False)
        self.contents.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.contents.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.contents.setIndentation(14)
        self.contents.setAnimated(True)
        self.contents.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.contents.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.contents.setAccessibleName("Contents")
        self.contents.itemClicked.connect(self._contents_clicked)
        self.contents.itemActivated.connect(self._contents_clicked)
        panel.addWidget(self.contents, 1)
        self.contents_panel.hide()  # Collapsed until opened with the Contents button.
        self.contents_key = None
        self.splitter.addWidget(self.contents_panel)
        self.splitter.setSizes([250, 140, 840, 230])
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setStretchFactor(2, 1)
        self.splitter.setStretchFactor(3, 0)
        for i in range(4):
            self.splitter.setCollapsible(i, False)
        self._source_width = 250
        self._build_icon_rail()
        self.operation_label = QLabel()
        self.operation_label.hide()
        self.statusBar().addPermanentWidget(self.operation_label)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(160)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().clearMessage()
        action = QAction("Import files", self)
        action.setShortcut(QKeySequence.StandardKey.Open)
        action.triggered.connect(self.choose_files)
        self.addAction(action)
        self.appearance = "light"
        self.setStyleSheet(window_style())
        self._menus()
        self._accessibility()
        self._update_controls()

    def _menus(self):
        """Native menu bar; macOS moves About into the application menu itself."""
        files = self.menuBar().addMenu("&File")
        for text, shortcut, callback in (
                ("Save", QKeySequence.StandardKey.Save, lambda: self.save_pdf(False)),
                ("Save As...", QKeySequence.StandardKey.SaveAs, self.save_as)):
            item = files.addAction(text)
            item.setShortcut(shortcut)
            item.triggered.connect(callback)
        files.addSeparator()
        files.addAction("Save with password...").triggered.connect(self.save_protected_pdf)
        self.remove_password_action = files.addAction("Remove password...")
        self.remove_password_action.triggered.connect(self.remove_password)
        files.aboutToShow.connect(lambda: self.remove_password_action.setEnabled(
            self._protected_original() is not None))
        if sys.platform == "win32":
            files.addSeparator()
            files.addAction("Make LMPT! the default PDF app...").triggered.connect(
                self.choose_default_app)
        appearance = self.menuBar().addMenu("&View").addMenu("Appearance")
        group = QActionGroup(self)
        self.appearance_actions = {}
        for mode, text in (("system", "Match system"), ("light", "Light"), ("dark", "Dark")):
            action = QAction(text, group)
            action.setCheckable(True)
            action.setChecked(mode == self.appearance)
            action.triggered.connect(lambda checked=False, m=mode: self.choose_appearance(m))
            appearance.addAction(action)
            self.appearance_actions[mode] = action
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_scheme_changed)
        menu = self.menuBar().addMenu("&Help")
        self.about_action = QAction(f"About {APP_NAME}", self)
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self.about_action.triggered.connect(lambda: self.show_about())
        menu.addAction(self.about_action)
        self.update_action = QAction("Check for updates...", self)
        self.update_action.setMenuRole(QAction.MenuRole.NoRole)
        self.update_action.triggered.connect(lambda: self.show_about(check=True))
        menu.addAction(self.update_action)

    def choose_appearance(self, mode):
        theme.save_mode(mode)
        self.set_appearance(mode)

    def set_appearance(self, mode):
        """Apply system, light or dark chrome; document pages keep their colours."""
        self.appearance = mode
        self.appearance_actions[mode].setChecked(True)
        theme.apply_mode(QApplication.instance(), mode)
        self.setStyleSheet(window_style())
        self.context.refresh_theme()
        self.contents_key = None  # Rebuild the contents in the new colours.
        for widget in (self.rail, self.thumbnails.viewport(), self.scroll.empty_logo):
            widget.update()
        for action in self.rail_actions.values():
            self.rail.widgetForAction(action).update()

    @Slot()
    def _system_scheme_changed(self, *args):
        if (self.appearance == "system" and not self.closing
                and theme.system_is_dark() != theme.is_dark()):
            self.set_appearance("system")

    def show_about(self, check=False):
        from lmmt.ui.about import AboutDialog
        dialog = AboutDialog(self)
        if check:
            dialog.check()
        dialog.exec()
        dialog.deleteLater()

    def check_for_updates_quietly(self):
        """Startup check: speak only when there is a newer release."""
        from lmmt.ui.updates import UpdateChecker, offer_download, check_at_start
        if self.closing or not check_at_start():
            return
        self.update_checker = UpdateChecker(self)
        self.update_checker.finished.connect(
            lambda release, error: release and not self.closing and offer_download(self, release))
        self.update_checker.check()

    def _accessibility(self):
        """Screen-reader names and keyboard routes for every main area."""
        for widget, name, description in (
                (self.sources, "Source files", "Imported files; Delete removes the selected files"),
                (self.thumbnails, "Pages", "Page order; arrow keys move, Delete removes, "
                                           "Ctrl+R rotates, menu key opens page actions"),
                (self.scroll, "Document", "Continuous page view; select an element and use "
                                          "arrow keys to move it, Shift for larger steps"),
                (self.zoom, "Zoom", "Zoom level or fit to page"),
                (self.rail, "Tools", "Editing, history and output tools"),
                (self.context, "Element properties", "Settings for the selected element or tool")):
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
        for key, action in self.rail_actions.items():
            button = self.rail.widgetForAction(action)
            button.setAccessibleName(action.toolTip().split(" - ")[0].split(" (")[0])
            button.setAccessibleDescription(action.toolTip())
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.thumbnails.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.sources.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for text, shortcut, callback in (
                ("Next area", "F6", lambda: self.cycle_focus(1)),
                ("Previous area", "Shift+F6", lambda: self.cycle_focus(-1)),
                ("Zoom in", (QKeySequence.StandardKey.ZoomIn, "Ctrl+="), lambda: self.step_zoom(1)),
                ("Zoom out", QKeySequence.StandardKey.ZoomOut, lambda: self.step_zoom(-1)),
                ("Fit page", "Ctrl+0", lambda: self.zoom.setCurrentIndex(0)),
                ("Find", QKeySequence.StandardKey.Find, self.open_find),
                ("Next page", "Ctrl+PgDown", lambda: self.step_page(1)),
                ("Previous page", "Ctrl+PgUp", lambda: self.step_page(-1))):
            keys = []
            for value in (shortcut if isinstance(shortcut, tuple) else (shortcut,)):
                found = (QKeySequence.keyBindings(value) if isinstance(value, QKeySequence.StandardKey)
                         else [QKeySequence(value)])
                keys.extend(key for key in found if key not in keys)
            action = QAction(text, self)
            action.setShortcuts(keys)
            action.triggered.connect(callback)
            self.addAction(action)

    def focus_areas(self):
        areas = [self.sources if self.sources.isVisible() else self.drop_zone,
                 self.thumbnails, self.preview if self.preview.page_id else self.scroll,
                 self.rail.widgetForAction(self.rail_actions["import"])]
        return [area for area in areas if area.isVisible() and area.isEnabled()]

    def cycle_focus(self, step):
        """F6 / Shift+F6 move between files, pages, document and tools."""
        areas = self.focus_areas()
        if not areas:
            return
        focus = self.focusWidget()
        current = next((i for i, area in enumerate(areas)
                        if focus is not None and (focus is area or area.isAncestorOf(focus))), None)
        if current is None and focus is not None and focus.parent() is self.rail:
            current = len(areas)-1
        target = areas[0 if current is None and step > 0 else
                       (len(areas)-1 if current is None else (current+step) % len(areas))]
        target.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.statusBar().showMessage(target.accessibleName() or "Tools")

    def _wheel_zoom(self, steps):
        if self.document.pages:
            for _ in range(abs(steps)):
                self.step_zoom(1 if steps > 0 else -1)

    def step_zoom(self, step):
        index = self.zoom.currentIndex()
        if index == 0:
            # From Fit page, zoom in starts at 100%; zoom out at 75%.
            index = self.zoom.findText("100%" if step > 0 else "75%")
        else:
            index = min(max(1, index+step), self.zoom.count()-1)
        self.zoom.setCurrentIndex(index)

    def step_page(self, step):
        if not self.document.pages:
            return
        row = min(max(0, self.thumbnails.currentRow()+step), len(self.document.pages)-1)
        self.thumbnails.setCurrentRow(row)
        self.thumbnails.scrollToItem(self.thumbnails.item(row))

    def _build_icon_rail(self):
        self.rail = QToolBar("Tools", self)
        self.rail.setObjectName("toolRail")
        self.rail.setMovable(False)
        self.rail.setFloatable(False)
        self.rail.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.rail.setIconSize(QSize(20, 20))
        self.rail.setFixedWidth(44)
        self.rail.setOrientation(Qt.Orientation.Vertical)
        workspace = QWidget()
        row = QHBoxLayout(workspace)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.splitter.setParent(workspace)
        row.addWidget(self.rail)
        row.addWidget(self.splitter, 1)
        self.setCentralWidget(workspace)
        self.rail_actions = {}
        definitions = [
            ("import", "folder-input", "Import - show / hide source files", self.toggle_sources),
            None,
            ("text", "type", "Add text", lambda: self.set_edit_mode("text")),
            ("note", "sticky-note", "Add post-it note", lambda: self.set_edit_mode("note")),
            ("field", "text-cursor-input", "Add form field", lambda: self.set_edit_mode("field")),
            ("image", "image-plus", "Add image", lambda: self.set_edit_mode("image")),
            ("signature", "signature", "Add signature", lambda: self.set_edit_mode("signature")),
            ("highlight", "highlighter", "Highlight - drag over PDF text or choose Rectangle (Esc to select)", lambda: self.set_edit_mode("highlight")),
            ("draw", "pencil", "Free draw - drag to draw (Esc to select)", lambda: self.set_edit_mode("draw")),
            ("stamp", "hash", "Page numbers and watermark - applies to all pages", self.edit_decorations),
            None,
            ("undo", "undo-2", "Undo (Ctrl+Z)", self.undo),
            ("redo", "redo-2", "Redo (Ctrl+Shift+Z)", self.redo),
            None,
            ("print", "printer", "Print (Ctrl+P)", self.print_pdf),
            ("save", "save", "Save (Ctrl+S)", lambda: self.save_pdf(False)),
            ("compress", "file-archive", "Save compressed PDF", self.compress_pdf),
            ("protect", "lock", "Save password-protected PDF", self.save_protected_pdf),
        ]
        for definition in definitions:
            if definition is None:
                self.rail.addSeparator()
                continue
            key, name, tooltip, callback = definition
            action = QAction(icon(name), tooltip, self)
            action.setToolTip(tooltip)
            action.setObjectName("tool_"+key)
            action.setEnabled(callback is not None)
            if key in ("import", "text", "note", "field", "image", "signature", "highlight", "draw"):
                action.setCheckable(True)
                action.setChecked(key == "import")
            if callback:
                action.triggered.connect(lambda checked=False, cb=callback: cb())
            self.rail.addAction(action)
            self.rail_actions[key] = action
            self.rail.widgetForAction(action).setFixedSize(34, 34)
        self.mode_buttons = {key: self.rail_actions[key] for key in ("text", "note", "field", "image", "signature", "highlight", "draw")}
        self.save_button = self.rail.widgetForAction(self.rail_actions["save"])

    def toggle_contents(self, visible=None):
        visible = self.contents_panel.isHidden() if visible is None else bool(visible)
        self.contents_panel.setVisible(visible)
        self.contents_button.setChecked(visible)
        if visible:
            sizes = self.splitter.sizes()
            if sizes[3] < 180:
                sizes[2] = max(300, sizes[2]-240)
                sizes[3] = 240
                self.splitter.setSizes(sizes)
        self._request_preview()

    def _refresh_contents(self):
        """Headings of every PDF in the document. With several documents, each one is a
        heading of its own (jumping to its first page) holding its own headings."""
        key = (tuple((s.id, s.original_path.name) for s in self.document.sources),
               tuple((p.id, p.source_id, p.source_page_index) for p in self.document.pages))
        if key == self.contents_key:
            return
        self.contents_key = key
        from PySide6.QtGui import QColor, QFont
        from PySide6.QtWidgets import QTreeWidgetItem
        from lmmt.rendering.outline import outline
        first, order, opening = {}, [], {}
        for row, page in enumerate(self.document.pages):
            first.setdefault((page.source_id, page.source_page_index), (page.id, row))
            if page.source_id not in order:
                order.append(page.source_id)
                opening[page.source_id] = (page.id, row)
        sources = {s.id: s for s in self.document.sources}
        groups = [(sources[i], outline(sources[i].pdf_path)) for i in order if i in sources]
        several = len(groups) > 1

        def entry(title, target, bold=False):
            item = QTreeWidgetItem([title, str(target[1]+1) if target else ""])
            item.setData(0, Qt.ItemDataRole.UserRole, target[0] if target else None)
            item.setToolTip(0, title)
            item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setForeground(1, QColor(theme.color("#8c939d")))
            if bold:
                font = QFont(item.font(0))
                font.setBold(True)
                item.setFont(0, font)
            if target is None:
                item.setDisabled(True)  # Its page was deleted.
            return item

        self.contents.clear()
        for source, entries in groups:
            root = None
            if several:
                root = entry(source.original_path.stem, opening.get(source.id), bold=True)
                self.contents.addTopLevelItem(root)
            stack = []
            for level, title, index in entries:
                item = entry(title, first.get((source.id, index)) if index is not None else None,
                             bold=not several and level == 0)
                del stack[level:]
                parent = stack[-1] if stack else root
                if parent is None:
                    self.contents.addTopLevelItem(item)
                else:
                    parent.addChild(item)
                stack.append(item)
        self.contents.expandAll()
        has_contents = several or any(entries for _, entries in groups)
        self.contents_button.setEnabled(has_contents)
        if not has_contents and not self.contents_panel.isHidden():
            self.toggle_contents(False)

    def _contents_clicked(self, item, column=0):
        page_id = item.data(0, Qt.ItemDataRole.UserRole)
        row = self._row_for_id(page_id) if page_id else None
        if row is not None:
            self._go_to_row(row)
            self.scroll.go_to(page_id)

    def collapse_sources(self):
        """Hide the import pane (used when the system opens PDFs straight into the viewer)."""
        if not self.source_panel.isHidden():
            self.toggle_sources()

    def toggle_sources(self):
        visible = self.source_panel.isHidden()
        if visible:
            self.source_panel.show()
            sizes = self.splitter.sizes()
            sizes[0] = self._source_width
            self.splitter.setSizes(sizes)
        else:
            self._source_width = max(180, self.splitter.sizes()[0])
            self.source_panel.hide()
        self.rail_actions["import"].setChecked(visible)
        self._request_preview()

    def _update_controls(self):
        empty = self.sources.count() == 0
        self.sources.setVisible(not empty)
        self.source_layout.setStretch(0, 1 if empty else 0)
        self.drop_zone.setMinimumHeight(100)
        self.drop_zone.setMaximumHeight(16777215 if empty else 110)
        row = self.thumbnails.currentRow()
        self.page_counter.set_state(row if row >= 0 else None, len(self.document.pages))
        self.find_button.setEnabled(bool(self.document.pages))
        if self.find_bar.isVisible():
            if not self.document.pages:
                self.close_find()
            elif self.find_signature != tuple((p.id, p.source_id, p.source_page_index)
                                              for p in self.document.pages):
                self._run_find()
        self.rail_actions["undo"].setEnabled(self.history.can_undo)
        self.rail_actions["redo"].setEnabled(self.history.can_redo)
        self.rail_actions["stamp"].setEnabled(bool(self.document.pages))
        for key in ("save", "print", "compress", "protect"):
            self.rail_actions[key].setEnabled(bool(self.document.pages) and self.export_task is None)
        ready = bool(self.preview.geometry and self.preview.page_id
                     and self.preview_key == self.wanted_preview)
        for action in self.mode_buttons.values():
            action.setEnabled(ready)
        self._update_context()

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
        if self.import_task or self.asking_password or not self.pending or self.closing:
            return
        path, item = self.pending.popleft()
        password = self.retry_passwords.pop(path, None)
        item.setText(f"{Path(path).name}  -  Converting...")
        self._operation_progress("Importing")
        self.statusBar().showMessage(
            f"Importing {self.completed + 1}/{self.total}: {Path(path).name}")
        def convert():
            from lmmt.conversion.errors import PasswordRequiredError
            try:
                return self.workspace.import_file(path, with_sizes=True, password=password)
            except PasswordRequiredError as error:
                return str(error)  # Ask on the UI thread, then queue the file again.
        task = Task((path, item), convert)
        task.signals.done.connect(self._import_done, Qt.ConnectionType.QueuedConnection)
        self.import_task = task
        self.import_pool.start(task)

    @Slot(object, object, str)
    def _import_done(self, token, result, error):
        self.import_task = None
        path, item = token
        if isinstance(result, str) and not self.closing:
            password = self._ask_password(path, result)
            if password is not None:
                self.retry_passwords[path] = password
                self.pending.appendleft((path, item))
                self._start_import()
                return
            error = "Password required: " + result
        self.completed += 1
        if error:
            self.failed += 1
            unsupported = error.startswith("Unsupported format:")
            label = "Unsupported format" if unsupported else "Failed"
            item.setText(f"{Path(path).name}  -  {label}")
            item.setData(Qt.ItemDataRole.UserRole+1, error)
            item.setToolTip(f"{path}\n{error}\nDouble-click for full details")
            if "needs LibreOffice" in error and sys.platform == "darwin":
                self.converter_needed.append((path, item))
        elif not self.closing and not isinstance(result, str):
            source, count, sizes, edits = result
            self.page_sizes.update({(source.id, i): tuple(map(float, size)) for i,size in enumerate(sizes)})
            item.setData(Qt.ItemDataRole.UserRole, source.id)
            # The first PDF opened into an empty window is the file Save writes back to.
            if (self.home_path is None and not self.document.pages
                    and source.original_path.suffix.lower() == ".pdf"
                    and source.original_path not in self.workspace.encrypted_originals
                    and source.original_path.parent != self._recovery_folder()):
                self.home_path = source.original_path
                self.setWindowFilePath(str(self.home_path))
            # Opening a file is not a change that needs saving.
            self.importing_quietly = not self.unsaved
            try:
                self.apply_document(restore_edits(self.document.add_source(source, count), source, edits))
            finally:
                self.importing_quietly = False
        if self.pending and not self.closing:
            self._start_import()
        else:
            if self.converter_needed and not self.converter_offered and not self.closing:
                QTimer.singleShot(0, self.offer_converter)
            self._operation_progress()
            self.statusBar().showMessage(
                f"{self.completed}/{self.total} imported  -  {self.failed} failed"
                + ("  -  Double-click failed files for details" if self.failed else ""))

    def offer_converter(self):
        """Office files failed for lack of a converter: offer to fetch it, once a session."""
        if self.converter_offered or not self.converter_needed or not self._can_ask_user():
            return
        self.converter_offered = True
        from lmmt.conversion.converter_setup import APPROXIMATE_MB
        count = len(self.converter_needed)
        files = "file" if count == 1 else f"{count} files"
        answer = QMessageBox.question(
            self, "Download converter?",
            f"To open Word, Excel and PowerPoint files, LMPT! needs a free converter "
            f"(LibreOffice, about {APPROXIMATE_MB} MB). It is downloaded once and then works "
            f"without asking.\n\nDownload it now and open the {files} again?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer == QMessageBox.StandardButton.Yes:
            self.install_converter()

    def install_converter(self):
        from PySide6.QtWidgets import QProgressDialog
        from lmmt.conversion.converter_setup import install, Cancelled
        state = dict(done=0, total=0, cancel=False)
        dialog = QProgressDialog("Preparing the converter...", "Cancel", 0, 100, self)
        dialog.setWindowTitle("Download converter")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.canceled.connect(lambda: state.update(cancel=True))
        timer = QTimer(dialog)

        def show_progress():
            if state["total"]:
                dialog.setValue(min(99, round(state["done"]*100/state["total"])))
                dialog.setLabelText(f"Downloading the converter... "
                                    f"{state['done']//1048576} of {state['total']//1048576} MB")
                if state["done"] >= state["total"]:
                    dialog.setLabelText("Installing the converter...")
        timer.timeout.connect(show_progress)
        timer.start(200)

        def work():
            try:
                install(lambda done, total: state.update(done=done, total=total),
                        lambda: state["cancel"])
            except Cancelled:
                return "cancelled"
            return "installed"

        def finished(token, result, error):
            timer.stop()
            dialog.close()
            dialog.deleteLater()
            self._converter_task = None
            if self.closing or result == "cancelled":
                return
            if error:
                QMessageBox.warning(self, "Could not download the converter", error)
                return
            self.statusBar().showMessage("Converter installed. Opening the files again...")
            retry, self.converter_needed = self.converter_needed, []
            for path, item in retry:
                row = self.sources.row(item)
                if row >= 0:
                    self.sources.takeItem(row)
                    self.failed -= 1
                    self.completed -= 1
                    self.total -= 1
            self.import_files([path for path, _ in retry])

        task = Task("converter", work)
        task.signals.done.connect(finished, Qt.ConnectionType.QueuedConnection)
        self._converter_task = task
        self.export_pool.start(task)

    def _ask_password(self, path, message):
        """Password typed for path, or None if the user cancels."""
        self.asking_password = True
        try:
            text, accepted = QInputDialog.getText(
                self, "Password needed", f"{message}:\n{Path(path).name}",
                QLineEdit.EchoMode.Password)
        finally:
            self.asking_password = False
        return text if accepted and not self.closing else None

    def _show_import_error(self, item):
        error = item.data(Qt.ItemDataRole.UserRole+1)
        if not error:
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Import details")
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setText(item.text())
        dialog.setInformativeText(error.splitlines()[0])
        dialog.setDetailedText(error)
        dialog.exec()

    def _make_canvas(self, page_id):
        canvas = PageCanvas()
        canvas.markup_settings = self.tool_settings
        canvas.fields_editable = self.fields_editable
        canvas.created.connect(self.add_markup)
        canvas.notice.connect(self.statusBar().showMessage)
        canvas.selection_mode_requested.connect(lambda: self.set_edit_mode("select"))
        canvas.changed.connect(self.change_element)
        canvas.delete_requested.connect(self.remove_element)
        canvas.form_changed.connect(self.change_form_value)
        canvas.selection_changed.connect(self._update_context)
        canvas.activated.connect(lambda: self._activate_canvas(page_id))
        return canvas

    def _activate_canvas(self, page_id):
        row = self._row_for_id(page_id)
        if row is not None and self.preview is not self.scroll.canvases.get(page_id):
            self._visible_page_changed(row)

    def _visible_page_changed(self, row):
        if self.closing or row >= len(self.document.pages):
            return
        from PySide6.QtCore import QItemSelectionModel
        self.thumbnails.blockSignals(True)
        self.thumbnails.setCurrentRow(row, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.thumbnails.scrollToItem(self.thumbnails.item(row))
        self.thumbnails.blockSignals(False)
        self.scroll.active_id = self.document.pages[row].id
        self.page_counter.set_state(row, len(self.document.pages))
        self._highlight_sources()
        self._request_preview()

    def _selection_changed(self, row):
        self._request_preview()
        if 0 <= row < len(self.document.pages):
            self.scroll.go_to(self.document.pages[row].id)

    def _page_key(self, page):
        size = self.scroll.viewport().size()
        box = (max(32, size.width()-24), max(32,size.height()-24)) if self.zoom.currentIndex() == 0 else None
        return (page.id, self.zoom.currentText(), box, page.rotation, self.devicePixelRatioF())

    def _request_preview(self, *args):
        self.scroll.configure(self.document.pages, self.page_sizes, self.zoom.currentText())
        row = self.thumbnails.currentRow()
        if row < 0 or row >= len(self.document.pages):
            self.preview = self.empty_preview
            self.empty_preview.hide()
            self.wanted_preview = self.preview_key = None
            return
        self.empty_preview.hide()
        page = self.document.pages[row]
        dpr = self.devicePixelRatioF()
        if dpr != self._last_dpr:
            self._last_dpr = dpr
            self.scroll.signature = None
            self.thumbnail_ids.clear()
            for index in range(self.thumbnails.count()):
                self.thumbnails.item(index).setIcon(QIcon())
        self.scroll.active_id = page.id
        canvas = self.scroll.materialize(page.id)
        if self.preview is not canvas:
            self.preview.cancel_gesture()
        self.preview = canvas
        self.wanted_preview = self._page_key(page)
        self.preview_key = self.scroll.keys.get(page.id)
        self.preview.setEnabled(self.preview_key == self.wanted_preview)
        self.preview.mode = self.edit_mode
        if self.preview_key == self.wanted_preview:
            self.preview.refresh_elements(page)
            self.preview.set_decorations(self.page_decorations.get(page.id, ()))
        if self.edit_mode in ("highlight", "draw"):
            self._markup_cursor()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "zoom"):
            self._request_preview()

    def _visible_rows(self):
        viewport = self.thumbnails.viewport().rect()
        # Derive visible rows without scanning every page.
        top = self.thumbnails.indexAt(QPoint(viewport.center().x(), viewport.top()+4)).row()
        if top < 0:
            top = max(0, self.thumbnails.verticalScrollBar().value() // 170)
        return range(max(0, top - 1),
                     min(self.thumbnails.count(), top + viewport.height() // 170 + 3))

    def _tick(self):
        if self.closing:
            if (self.import_pool.activeThreadCount() == 0
                    and self.render_pool.activeThreadCount() == 0
                    and self.export_pool.activeThreadCount() == 0):
                self.workspace.close()
                if not self.unsaved:
                    self._remove_autosave()
                self.cleaned = True
                self.close()
            return
        self._refresh_contents()
        self._request_preview()
        self._update_controls()
        if self.render_task:
            return
        if self.wanted_preview and self.wanted_preview != self.preview_key:
            self._start_render("preview", self.wanted_preview)
            return
        self.scroll.trim()
        for row in self.scroll.visible_indices():
            page = self.document.pages[row]
            self.scroll.materialize(page.id)
            key = self._page_key(page)
            if self.scroll.keys.get(page.id) != key:
                self._start_render("preview", key)
                return
            self.scroll.canvases[page.id].refresh_elements(page)
            self.scroll.canvases[page.id].set_form_values(self.document.form_values_for(page.source_id))
            self.scroll.canvases[page.id].set_decorations(self.page_decorations.get(page.id, ()))
            self.scroll.canvases[page.id].mode = self.edit_mode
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
                                                  self.document.pages[row].annotations, self.devicePixelRatioF(),
                                                  self.page_decorations.get(page_id, ())))
                break

    def _row_for_id(self, page_id):
        # Stable IDs resolve against the current order; the lookup table is
        # rebuilt only when the immutable page tuple changes.
        pages = self.document.pages
        if getattr(self, "_rows_pages", None) is not pages:
            self._rows_pages = pages
            self._rows = {p.id: i for i, p in enumerate(pages)}
        return self._rows.get(page_id)

    def _start_render(self, kind, key):
        row = self._row_for_id(key[0])
        if row is None:
            return
        page = self.document.pages[row]
        source = next(s for s in self.document.sources if s.id == page.source_id)
        dpr = key[4] if kind == "preview" else (key[5] if len(key) > 5 else self.devicePixelRatioF())
        decorations = self.page_decorations.get(page.id, ())
        def render():
            if key[2] is None:
                # Read PDF dimensions in the same serialized rendering worker.
                from lmmt.rendering.pdfium import render_zoom
                image = render_zoom(source.pdf_path, page.source_page_index,
                                    int(key[1][:-1]) / 100 * dpr, page.rotation)
            else:
                image = render_page(source.pdf_path, page.source_page_index,
                                    round(key[2][0]*dpr), round(key[2][1]*dpr), page.rotation)
            try:
                from lmmt.rendering.pdfium import page_geometry
                geometry = page_geometry(source.pdf_path, page.source_page_index, page.rotation)
                result = QImage(image.tobytes(), image.width, image.height,
                                image.width * 3, QImage.Format.Format_RGB888).copy()
                if kind == "thumbnail" and (page.annotations or decorations):
                    from lmmt.editing.composite import composite_image
                    result = composite_image(result, geometry, page.annotations, decorations)
                result.setDevicePixelRatio(dpr)
                if kind == "preview":
                    from lmmt.rendering.pdfium import source_text
                    from lmmt.rendering.forms import form_fields
                    return (result, geometry, source_text(source.pdf_path, page.source_page_index),
                            form_fields(source.pdf_path, page.source_page_index))
                return result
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
        if kind == "thumbnail" and len(key) > 5 and key[5] != self.devicePixelRatioF():
            return
        if kind == "thumbnail" and len(key) > 6 and key[6] != self.page_decorations.get(key[0], ()):
            return
        if kind == "preview":
            canvas = self.scroll.canvases.get(key[0])
            if canvas is None or key != self._page_key(self.document.pages[row]):
                return
            self.scroll.keys[key[0]] = key
            if error:
                canvas.setText(f"Preview unavailable\n{error}")
            else:
                bitmap, geometry, text_map, fields = image
                page = self.document.pages[row]
                canvas.form_values = self.document.form_values_for(page.source_id)
                canvas.set_page(bitmap, geometry, page, text_map, fields)
                canvas.set_find(self.finder.for_page(key[0]))
                canvas.mode = self.edit_mode
                canvas.setEnabled(True)
            if canvas is self.preview:
                self.preview_key = key
                self._update_controls()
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

    def _can_ask_user(self):
        return QApplication.platformName() not in ("offscreen", "minimal")

    def closeEvent(self, event):
        if (not self.cleaned and not self.closing and self.unsaved and self.document.pages
                and self._can_ask_user()):
            if not self._confirm_close():
                event.ignore()
                return
        if self.cleaned:
            self.timer.stop()
            self.preview.scene().blockSignals(True)
            for canvas in self.scroll.canvases.values():
                canvas.scene().blockSignals(True)
            event.accept()
        else:
            self.closing = True
            if self.output_dialog is not None:
                self.output_dialog.reject()
            self.preview.cancel_gesture()
            self.pending.clear()
            self.setEnabled(False)
            self.statusBar().showMessage("Finishing active work and cleaning temporary files - ")
            event.ignore()

    def _confirm_close(self):
        """Save, discard or keep working. True when the window may close now."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Save changes?")
        box.setText("Do you want to save your changes?")
        box.setInformativeText("If you don't save, your changes will be lost.")
        save = box.addButton("Save...", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Don't Save", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(save)
        box.exec()
        clicked = box.clickedButton()
        if clicked is discard:
            self._remove_autosave()
            return True
        if clicked is save:
            if self.export_task:
                return False
            path = self.home_path or self._ask_save_path("Save PDF")
            if path:
                self.close_after_save = True
                self.export_to(path)
        return False

    def _remove_autosave(self):
        from lmmt.ui.recovery import autosave_path
        autosave_path().unlink(missing_ok=True)

    def autosave(self):
        """Every few minutes, keep a copy of unsaved work for after a crash."""
        if (not self.unsaved or self.autosave_task or self.closing or not self.document.pages):
            return
        from lmmt.ui.recovery import autosave_path
        path = autosave_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        document = self.document
        protected = tuple(self.workspace.protected_paths)
        task = Task(str(path), lambda: export_pdf(document, path, None, protected))
        task.signals.done.connect(self._autosave_done, Qt.ConnectionType.QueuedConnection)
        self.autosave_task = task
        self.export_pool.start(task)

    @Slot(object, object, str)
    def _autosave_done(self, path, result, error):
        self.autosave_task = None
        if self.closing or self.unsaved:
            return
        # Saved for real meanwhile: the autosave is no longer needed.
        self._remove_autosave()

    def offer_recovery(self):
        """After an unexpected exit, offer to reopen what was autosaved."""
        from lmmt.ui.recovery import leftover_autosaves, describe
        found = leftover_autosaves()
        if not found or not self._can_ask_user():
            return
        newest = found[0]
        answer = QMessageBox.question(
            self, "Restore unsaved work?",
            f"LMPT! closed unexpectedly last time. Your unsaved work from "
            f"{describe(newest)} was kept.\n\nDo you want to open it?",
            QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Discard,
            QMessageBox.StandardButton.Open)
        if answer == QMessageBox.StandardButton.Open:
            import os
            # A separate name: the next autosave must not overwrite the file it came from.
            target = newest.with_name(f"restored-{os.getpid()}.pdf")
            newest.replace(target)
            self.unsaved = True
            self.import_files([str(target)])
            for path in found[1:]:
                path.unlink(missing_ok=True)
        else:
            for path in found:
                path.unlink(missing_ok=True)

    def selected_page_ids(self):
        rows = sorted(self.thumbnails.row(item) for item in self.thumbnails.selectedItems())
        return [self.thumbnails.item(row).data(Qt.ItemDataRole.UserRole) for row in rows]

    def _content_key(self, page, decorations=None):
        if decorations is None:
            decorations = self.page_decorations
        return (page.source_id, page.source_page_index, page.rotation, page.annotations,
                self.devicePixelRatioF(), decorations.get(page.id, ()))

    def _remember_view(self):
        item = self.thumbnails.currentItem()
        self.view_states[id(self.document)] = (
            self.document, self.selected_page_ids(),
            item.data(Qt.ItemDataRole.UserRole) if item else None)

    def apply_document(self, document, select_ids=None):
        if document == self.document:
            return
        if not self.importing_quietly:
            self.unsaved = True
        self._remember_view()
        old_row = self.thumbnails.currentRow()
        state = self.view_states[id(self.document)]
        self.history.apply(document)
        self._prune_views()
        self._sync_document(document, select_ids if select_ids is not None else state[1],
                            state[2], old_row)

    def _sync_document(self, document, selected, current, old_row=0):
        old_order = self.document.pages
        old_pages = {p.id: p for p in old_order}
        selected = set(selected)
        self.document = document
        old_decorations = self.page_decorations
        total = len(document.pages)
        self.page_decorations = {} if document.page_numbers is None and document.watermark is None else {
            page.id: document.decorations(index, total) for index, page in enumerate(document.pages)}
        self.sources.blockSignals(True)
        self.thumbnails.blockSignals(True)
        self.thumbnail_errors = {
            p.id for p in document.pages if p.id in self.thumbnail_errors
            and p.id in old_pages
            and self._content_key(p) == self._content_key(old_pages[p.id], old_decorations)
        }
        sources = {s.id: s for s in document.sources}
        same_order = (self.thumbnails.count() == len(document.pages) and all(
            old.id == new.id for old, new in zip(old_order, document.pages)))
        if same_order:
            # Rotation and annotation edits keep the order: update rows in place
            # instead of rebuilding a list that may hold thousands of pages.
            for index, page in enumerate(document.pages):
                old = old_pages[page.id]
                if old is page and old_decorations.get(page.id) == self.page_decorations.get(page.id):
                    continue
                item = self.thumbnails.item(index)
                if self._content_key(old, old_decorations) != self._content_key(page):
                    item.setIcon(self.icon_cache.get(self._content_key(page), QIcon()))
                    self.thumbnail_ids.discard(page.id)
                    if not item.icon().isNull():
                        self.thumbnail_ids.add(page.id)
                self._describe_item(item, index, page, sources, len(document.pages))
            for index in range(self.thumbnails.count()):
                item = self.thumbnails.item(index)
                if item.isSelected() != (item.data(Qt.ItemDataRole.UserRole) in selected):
                    item.setSelected(not item.isSelected())
        else:
            # Reuse actual items so unchanged visible thumbnails never rerender on moves.
            old_items = {}
            while self.thumbnails.count():
                item = self.thumbnails.takeItem(self.thumbnails.count()-1)
                old_items[item.data(Qt.ItemDataRole.UserRole)] = item
            self.thumbnail_ids.clear()
            for index, page in enumerate(document.pages):
                item = old_items.get(page.id, QListWidgetItem())
                old = old_pages.get(page.id)
                if old is None or self._content_key(old, old_decorations) != self._content_key(page):
                    item.setIcon(self.icon_cache.get(self._content_key(page), QIcon()))
                if not item.icon().isNull():
                    self.thumbnail_ids.add(page.id)
                item.setSizeHint(QSize(120, 166))
                item.setData(Qt.ItemDataRole.UserRole, page.id)
                self._describe_item(item, index, page, sources, len(document.pages))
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
        self._update_controls()

    @staticmethod
    def _describe_item(item, index, page, sources, total):
        source = sources[page.source_id]
        item.setText(str(index + 1))
        item.setToolTip(f"{source.original_path.name} | Page {page.source_page_index + 1}")
        rotation = f", rotated {page.rotation} degrees" if page.rotation else ""
        notes = len(page.annotations)
        postits = note_count(page)
        item.setData(NOTE_ROLE, postits)
        edits = f", {notes} edit{'s' if notes != 1 else ''}" if notes else ""
        edits += f", {postits} post-it note{'s' if postits != 1 else ''}" if postits else ""
        item.setData(Qt.ItemDataRole.AccessibleTextRole,
                     f"Page {index + 1} of {total}: {source.original_path.name}, "
                     f"page {page.source_page_index + 1}{rotation}{edits}")

    def undo(self):
        if self.preview.cancel_gesture():
            return
        self._restore_history(False)

    def redo(self):
        self.preview.cancel_gesture()
        self._restore_history(True)

    def _prune_views(self):
        """Drop view state for snapshots the bounded history has released."""
        live = {id(snapshot) for snapshot in self.history.snapshots()}
        for key in [key for key in self.view_states if key not in live]:
            del self.view_states[key]

    def _restore_history(self, redo):
        self.unsaved = True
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
        self._selection_changed(first if first is not None else -1)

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
                ("Print", "Ctrl+P", self.print_pdf),
                ("Undo", "Ctrl+Z", self.undo), ("Redo", "Ctrl+Shift+Z", self.redo),
                ("Redo", "Ctrl+Y", self.redo)):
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

    def _operation_progress(self, operation=None):
        if self.export_task:
            operation = getattr(self.export_task, "operation", "Exporting")
        elif self.import_task or (operation == "Importing"):
            operation = "Importing"
        self.operation_label.setText(operation+"..." if operation else "")
        self.operation_label.setVisible(operation is not None)
        self.progress.setVisible(operation is not None)
        if operation:
            self.progress.setRange(0, 0)
            self.progress.setFormat(operation+"...")
            self.progress.setToolTip(operation+" documents; completion is reported in the status bar")

    def save_pdf(self, extract=False):
        if self.export_task or not self.document.pages:
            return
        ids = tuple(self.selected_page_ids()) if extract else None
        if extract and not ids:
            return
        if not extract and self.home_path is not None:
            self.export_to(self.home_path)  # Save back to the PDF that was opened.
            return
        path = self._ask_save_path("Extract pages" if extract else "Save PDF")
        if path:
            self.export_to(path, ids)

    def save_as(self):
        if self.export_task or not self.document.pages:
            return
        path = self._ask_save_path("Save As")
        if path:
            self.export_to(path)

    @staticmethod
    def _recovery_folder():
        from lmmt.ui.recovery import recovery_dir
        return recovery_dir().resolve()

    def _ask_save_path(self, title):
        path, _ = QFileDialog.getSaveFileName(self, title, "", "PDF (*.pdf)")
        if path and not path.lower().endswith(".pdf"):
            path += ".pdf"
        return path

    def _protected_original(self):
        """The opened PDF that had a password, if any (it is still protected on disk)."""
        locked = self.workspace.encrypted_originals
        return next((s.original_path for s in self.document.sources
                     if s.original_path in locked and s.original_path.exists()), None)

    def remove_password(self):
        original = self._protected_original()
        if self.export_task or original is None:
            QMessageBox.information(self, "Remove password",
                                    "Open a password-protected PDF first. LMPT! asks for its "
                                    "password, then this saves it without one.")
            return
        answer = QMessageBox.question(
            self, "Remove password?",
            f"Save \"{original.name}\" without its password?\n\n"
            "Anyone with the file will then be able to open it.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.workspace.encrypted_originals.discard(original)
        self.home_path = original  # Save the open document over it, without a password.
        self.setWindowFilePath(str(original))
        self.export_to(original)

    def choose_default_app(self):
        """Windows lets only the user pick the default PDF app; open that settings page."""
        import winreg
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\LMPT\Capabilities"))
            scope = "registeredAppUser"
        except OSError:
            scope = "registeredAppMachine"
        QDesktopServices.openUrl(QUrl(f"ms-settings:defaultapps?{scope}=LMPT"))
        self.statusBar().showMessage("In Settings, choose LMPT! for .pdf files")

    def save_protected_pdf(self):
        if self.export_task or not self.document.pages:
            return
        from lmmt.ui.password import NewPasswordDialog
        dialog = NewPasswordDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save password-protected PDF", "", "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        self.export_to(path, password=dialog.password())

    def export_to(self, path, ids=None, password=None):
        if self.export_task:
            return
        document = self.document
        protected = tuple(self.workspace.protected_paths)
        replaceable = self.home_path if ids is None else None
        task = Task(str(path), lambda: export_pdf(document, path, ids, protected, password,
                                                  replaceable))
        task.snapshot = document if ids is None else None  # Only a whole save counts as saved.
        task.password = password
        task.signals.done.connect(self._export_done, Qt.ConnectionType.QueuedConnection)
        self.export_task = task
        task.operation = "Exporting"
        self.save_button.setEnabled(False)
        self._operation_progress("Exporting")
        self.statusBar().showMessage("Exporting PDF...")
        self.export_pool.start(task)

    @Slot(object, object, str)
    def _export_done(self, path, result, error):
        task, self.export_task = self.export_task, None
        self._operation_progress()
        self._update_controls()
        close_after = self.close_after_save
        self.close_after_save = False
        if self.closing:
            return
        if error:
            self.statusBar().showMessage(f"Save failed: {error}")
            QMessageBox.warning(self, "Could not save PDF", error)
        else:
            self.statusBar().showMessage(f"Saved {path}")
            if getattr(task, "snapshot", None) is not None:
                # Save As moves the document to its new file; later saves go there.
                if getattr(task, "password", None) is None:
                    self.home_path = Path(path).resolve()
                    self.setWindowFilePath(str(self.home_path))
            if getattr(task, "snapshot", None) is not None and task.snapshot == self.document:
                self.unsaved = False
                self._remove_autosave()
            if close_after and not self.unsaved:
                self.close()


    def print_pdf(self):
        if self.export_task or not self.document.pages:
            return
        from PySide6.QtPrintSupport import QPrinter, QPrintDialog, QAbstractPrintDialog
        from lmmt.ui.output import PrintOptions
        options = PrintOptions(self)
        if options.exec() != QDialog.DialogCode.Accepted:
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setResolution(300)
        printer.setDocName(f"{APP_NAME} document")
        printer.setFullPage(True)
        dialog = QPrintDialog(printer, self)
        dialog.setMinMax(1, len(self.document.pages))
        dialog.setOption(QAbstractPrintDialog.PrintDialogOption.PrintPageRange, True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._prepare_output("print", (printer, options.scaling.currentText(), options.percent.value()))

    def compress_pdf(self):
        if self.document.pages and not self.export_task:
            self._prepare_output("compress")

    def _prepare_output(self, kind, options=None):
        from uuid import uuid4
        path = self.workspace.path / (uuid4().hex+".pdf")
        document = self.document
        task = Task((kind, path, document, options), lambda: export_pdf(document, path))
        task.operation = "Exporting"
        task.signals.done.connect(self._prepared_output, Qt.ConnectionType.QueuedConnection)
        self.export_task = task
        self._operation_progress("Exporting")
        self.statusBar().showMessage("Preparing PDF with all edits and annotations...")
        self._update_controls()
        self.export_pool.start(task)

    def _prepared_output(self, token, result, error):
        kind, path, document, options = token
        self.export_task = None
        self._operation_progress()
        if self.closing:
            return
        if error:
            path.unlink(missing_ok=True)
            QMessageBox.warning(self, "Could not prepare PDF", error)
            return
        if kind == "print":
            from lmmt.export.printing import print_pdf
            printer, scaling, percent = options
            task = Task("Print job", lambda: print_pdf(path, printer, scaling, percent))
            task.operation = "Printing"
            task.signals.done.connect(lambda token, value, error: self._output_finished(path, "Print job sent", error))
            self.export_task = task
            self._operation_progress("Printing")
            self.export_pool.start(task)
        else:
            from lmmt.ui.output import CompressionDialog
            from lmmt.export.pdf import copy_pdf
            dialog = CompressionDialog(path, self)
            dialog.busy_changed.connect(lambda busy: self._operation_progress("Compressing" if busy else None))
            self._operation_progress("Compressing")
            self.output_dialog = dialog
            accepted = dialog.exec() == QDialog.DialogCode.Accepted and not self.closing
            self.output_dialog = None
            if accepted:
                protected = tuple(self.workspace.protected_paths)
                candidate, destination = dialog.candidate, dialog.destination
                task = Task(destination, lambda: copy_pdf(document, candidate, destination, protected))
                task.operation = "Exporting"
                task.signals.done.connect(lambda token, value, error: self._output_finished(candidate, "Saved "+str(destination), error))
                self.export_task = task
                self._operation_progress("Exporting")
                self.export_pool.start(task)
            else:
                self._operation_progress()
                self.statusBar().showMessage("Compression cancelled")
            path.unlink(missing_ok=True)
        self._update_controls()

    def _output_finished(self, temporary, message, error):
        temporary.unlink(missing_ok=True)
        self.export_task = None
        self._operation_progress()
        self._update_controls()
        if not self.closing:
            self.statusBar().showMessage(error or message)
            if error:
                QMessageBox.warning(self, "Output failed", error)

    def set_edit_mode(self, mode):
        if mode not in ("select", "text", "note", "field", "image", "signature", "highlight", "draw"):
            return
        if mode in ("highlight","draw") and self.edit_mode == mode:
            mode = "select"
        self.preview.cancel_gesture()
        if mode == "select":
            self.edit_mode = "select"
            self.preview.mode = "select"
            self.preview.viewport().unsetCursor()
            for button in self.mode_buttons.values():
                button.setChecked(False)
            self.statusBar().showMessage("Drag selected elements to move; use the corner handle to resize")
            self._update_context()
            return
        if self.preview.geometry is None or not self.preview.isEnabled():
            return
        self.edit_mode = mode
        for key, button in self.mode_buttons.items():
            button.setChecked(key == mode)
        if mode in ("highlight","draw"):
            self.preview.scene().clearSelection()
            self.preview.mode = mode
            self._markup_cursor()
            self.preview.setFocus()
            self._update_context()
            self.statusBar().showMessage(
                "Drag over PDF text; choose Rectangle for scans. Esc returns to selection."
                if mode == "highlight" else "Drag to draw. Esc returns to selection.")
            return
        try:
            if mode in ("image", "signature"):
                path = None
                if mode == "signature":
                    dialog = SignatureDialog(self.signature_store, self)
                    if dialog.exec() != QDialog.DialogCode.Accepted:
                        return
                    path = dialog.path
                    if dialog.original_path:
                        self.workspace.protected_paths.add(Path(dialog.original_path).resolve())
                if path is None:
                    path, _ = QFileDialog.getOpenFileName(
                        self, "Choose image", "", "Images (*.png *.jpg *.jpeg)")
                    if not path:
                        return
                self.pending_asset = image_snapshot(path)
                self.workspace.protected_paths.add(Path(path).resolve())
            self._insert_at_visible_center()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Could not insert element", str(error))
        finally:
            self.set_edit_mode("select")

    def _visible_page_rect(self):
        viewport = self.scroll.viewport()
        origin = self.preview.viewport().mapFromGlobal(viewport.mapToGlobal(QPoint(0, 0)))
        visible = QRect(origin, viewport.size()).intersected(self.preview.viewport().rect())
        return self.preview.mapToScene(visible).boundingRect().intersected(self.preview.sceneRect())

    def _insert_at_visible_center(self):
        if self.preview.geometry is None or not self.preview.page_id:
            self.set_edit_mode("select")
            return
        visible = self._visible_page_rect()
        center = visible.center()
        x, y = self.preview.geometry.to_pdf(center.x(), center.y())
        self.insert_element(self.preview.page_id, x, y, centered=True)

    def insert_element(self, page_id, x, y, centered=False):
        if self.preview.page_id != page_id or self.preview.geometry is None:
            return
        angle = self.preview.geometry.rotation
        placement = self._visible_page_rect()
        if placement.isEmpty() or placement.width() <= 0 or placement.height() <= 0:
            self.scroll.go_to(page_id)
            placement = self.preview.sceneRect()
        if centered:
            x, y = self.preview.geometry.to_pdf(placement.center().x(), placement.center().y())
        # Text and notes are typed straight into the page; there is no dialog.
        typed = self.edit_mode in ("text", "note")
        if self.edit_mode == "text":
            properties = dict(text="Text", font="Helvetica", size=12, color="#000000",
                              align="left", bold=False, italic=False)
            kind, width, height = "text", 180, 60
        elif self.edit_mode == "note":
            properties = dict(text="", font="Helvetica", size=12, color=NOTE_TEXT,
                              align="left", bold=False, italic=False, fill=NOTE_FILL)
            kind, width, height = "text", 170, 150
        elif self.edit_mode == "field":
            self.set_fields_editable(True)  # A new field is placed, so it can be moved.
            taken = {element_data(a).get("name") for p in self.document.pages
                     for a in p.annotations if a.kind == "field"}
            number = 1
            while f"Field {number}" in taken:
                number += 1
            properties = dict(field_type="text", name=f"Field {number}", multiline=False, options=[])
            kind, width, height = "field", 180, 22
        elif self.edit_mode in ("image", "signature") and self.pending_asset:
            encoded, (w, h) = self.pending_asset
            width, height = 180, 180*h/w
            kind, properties = self.edit_mode, dict(image_base64=encoded, opacity=1)
        else:
            return
        if centered:
            width, height = insertion_size(width, height, placement.width(), placement.height())
            x, y = centred_anchor(x, y, width, height, angle)
        if self.closing or self._row_for_id(page_id) is None:
            return
        element = make_element(kind, x, y, width, height, angle, **properties)
        self.apply_document(add_annotation(self.document, page_id, element))
        self.set_edit_mode("select")
        self.preview.refresh_elements(self.document.pages[self._row_for_id(page_id)])
        item = self.preview.elements.get(element.id)
        if item:
            self.preview.scene().clearSelection()
            item.setSelected(True)
            self.preview.setFocus()
            if typed:
                self.preview.start_editing(element.id, new=True, select_all=True)
        self._update_context()

    def _go_to_row(self, row):
        if 0 <= row < len(self.document.pages):
            self.thumbnails.setCurrentRow(row)

    def _arrange_bar(self):
        """Centre the page counter and search; with editing controls shown, move them right."""
        active = self.context.has_controls()
        for index, stretch in enumerate((0 if active else 1, 1 if active else 0, 0, 0 if active else 1, 0)):
            self.bar_layout.setStretch(index, stretch)

    def open_find(self):
        if not self.document.pages:
            self.find_button.setChecked(False)
            return
        self.find_button.setChecked(True)
        self.find_bar.open()
        if self.find_bar.field.text():
            self._run_find()

    def close_find(self):
        self.find_bar.hide()
        self.find_button.setChecked(False)
        self.find_signature = None
        self.finder.clear()
        self.preview.setFocus()

    def _find_pages(self):
        sources = {s.id: s for s in self.document.sources}
        return [(p.id, sources[p.source_id].pdf_path, p.source_page_index) for p in self.document.pages]

    def _run_find(self):
        if not self.find_bar.isVisible():
            return
        self.find_signature = tuple((p.id, p.source_id, p.source_page_index) for p in self.document.pages)
        self.finder.search(self.find_bar.field.text(), self._find_pages(), self.scroll.active_id)

    def _find_changed(self):
        self.find_bar.set_status(self.finder.status())
        enabled = bool(self.finder.matches)
        self.find_bar.previous.setEnabled(enabled)
        self.find_bar.next.setEnabled(enabled)
        for page_id, canvas in self.scroll.canvases.items():
            canvas.set_find(self.finder.for_page(page_id))
        match = self.finder.current_match()
        if match:
            self._reveal_match(match[0], match[1])

    def _reveal_match(self, page_id, rects):
        from lmmt.rendering.pdfium import page_geometry
        row = self._row_for_id(page_id)
        index = self.scroll.index(page_id)
        if row is None or index is None or index >= len(self.scroll.boxes):
            return
        page = self.document.pages[row]
        source = next(s for s in self.document.sources if s.id == page.source_id)
        try:
            geometry = page_geometry(source.pdf_path, page.source_page_index, page.rotation)
        except Exception:
            return
        left, bottom, right, top = rects[0]
        view_y = min(geometry.to_view(left, top)[1], geometry.to_view(right, bottom)[1])
        scale = self.scroll.boxes[index][1]/max(1, geometry.size[1])
        bar = self.scroll.verticalScrollBar()
        bar.setValue(round(self.scroll.positions[index]+view_y*scale-self.scroll.viewport().height()/3))

    @Slot()
    def _update_context(self):
        if not hasattr(self, "context") or not hasattr(self, "preview"):
            return
        element_id = self.preview.selected_element_id()
        row = self._row_for_id(self.preview.page_id)
        annotation = self._shown_element(row, element_id)
        has_fields = row is not None and self.preview.has_fields(self.document.pages[row])
        toggle = has_fields and (annotation is None or annotation.kind == "field")
        state = (self.preview.page_id, annotation, self.preview.geometry, self.edit_mode,
                 tuple((tool,tuple(sorted(values.items()))) for tool,values in self.tool_settings.items()),
                 toggle, self.fields_editable)
        if state != self._context_state:
            self._context_state = state
            self.context.refresh(annotation, element_data(annotation) if annotation else None,
                                 self.preview.geometry, self.edit_mode, self.tool_settings)
            self.context.show_fields_toggle(toggle, self.fields_editable)
            self._arrange_bar()

    def _shown_element(self, row, element_id):
        """The selected element: one in the Document, or a PDF field shown for editing."""
        if row is None or element_id is None:
            return None
        found = next((a for a in self.document.pages[row].annotations if a.id == element_id), None)
        if found is None and element_id in self.preview.virtual_fields:
            item = self.preview.elements.get(element_id)
            found = item.annotation if item is not None else None
        return found

    def set_fields_editable(self, on):
        """Switch every form field between editing its layout and filling it in."""
        on = bool(on)
        if on == self.fields_editable:
            return
        self.fields_editable = on
        for canvas in list(self.scroll.canvases.values()):
            canvas.fields_editable = on
            row = self._row_for_id(canvas.page_id) if canvas.page_id else None
            if row is not None:
                canvas.refresh_elements(self.document.pages[row])
        self.statusBar().showMessage(
            "Editing fields: drag to move, use the corner to resize, Delete removes a field"
            if on else "Filling in: type in the fields, tick boxes and pick from lists")
        self._update_context()

    def _take_over_field(self, document, page_id, element_id):
        """A PDF field shown in edit mode becomes an element the first time it changes."""
        canvas = self.scroll.canvases.get(page_id)
        field = canvas.virtual_fields.get(element_id) if canvas is not None else None
        if field is None:
            return None
        from lmmt.editing.fields import adopt_field
        row = self._row_for_id(page_id)
        value = document.form_values_for(document.pages[row].source_id).get(field["name"])
        return adopt_field(document, page_id, field, value)

    def change_selected_properties(self, changes):
        row = self._row_for_id(self.preview.page_id)
        element_id = self.preview.selected_element_id()
        if row is None or element_id is None:
            return
        annotation = self._shown_element(row, element_id)
        if annotation is None:
            return
        data = element_data(annotation)
        if "view_rotation" in changes:
            changes = rotated_about_center(
                data, self.preview.geometry.rotation-changes["view_rotation"])
        self.change_element(self.preview.page_id, element_id, changes)

    def change_element(self, page_id, element_id, changes):
        row = self._row_for_id(page_id)
        if row is None:
            return
        document = self.document
        if element_id not in {a.id for a in document.pages[row].annotations}:
            document = self._take_over_field(document, page_id, element_id)
            if document is None:
                return
        # Taking a field over and changing it is one step to undo.
        self.apply_document(update_element(document, page_id, element_id, **changes))

    def change_form_value(self, page_id, name, value):
        """A field was typed in, ticked or chosen: record it as an undoable change."""
        row = self._row_for_id(page_id)
        if row is None or self.closing:
            return
        from lmmt.editing.fields import ELEMENT_PREFIX, CHECKED
        if name.startswith(ELEMENT_PREFIX):
            element_id = name[len(ELEMENT_PREFIX):]
            element = next((a for a in self.document.pages[row].annotations if a.id == element_id), None)
            if element is None:
                return
            data = element_data(element)
            if data["field_type"] == "check":
                value = CHECKED if value not in ("", "/Off") else ""
            if data.get("value", "") != value:
                self.apply_document(update_element(self.document, page_id, element_id, value=value))
            return
        source_id = self.document.pages[row].source_id
        if self.document.form_values_for(source_id).get(name) == value:
            return
        from lmmt.rendering.forms import form_fields
        source = next(s for s in self.document.sources if s.id == source_id)
        page = self.document.pages[row]
        original = next((f["value"] for f in form_fields(source.pdf_path, page.source_page_index)
                         if f["name"] == name), None)
        if name not in self.document.form_values_for(source_id) and original == value:
            return  # Leaving a field unchanged is not an edit.
        self.apply_document(self.document.set_form_value(source_id, name, value))
        for canvas in self.scroll.canvases.values():
            if canvas.page_id:
                other = self._row_for_id(canvas.page_id)
                if other is not None and self.document.pages[other].source_id == source_id:
                    canvas.set_form_values(self.document.form_values_for(source_id))

    def remove_element(self, page_id, element_id):
        row = self._row_for_id(page_id)
        if row is not None and element_id in {a.id for a in self.document.pages[row].annotations}:
            self.apply_document(delete_element(self.document, page_id, element_id))
            return
        canvas = self.scroll.canvases.get(page_id)
        field = canvas.virtual_fields.get(element_id) if canvas is not None else None
        if row is not None and field is not None:
            from lmmt.editing.fields import hide_field
            self.apply_document(hide_field(self.document, page_id, field["name"]))


    def edit_decorations(self):
        if not self.document.pages or self.closing:
            return
        from dataclasses import replace
        from lmmt.ui.decorations import DecorationDialog
        self.set_edit_mode("select")
        dialog = DecorationDialog(self.document.page_numbers, self.document.watermark, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and not self.closing:
            numbers, watermark = dialog.values()
            self.apply_document(replace(self.document, page_numbers=numbers, watermark=watermark))

    def _markup_cursor(self):
        self.preview.viewport().setCursor(
            Qt.CursorShape.IBeamCursor if self.edit_mode == "highlight"
            and self.tool_settings["highlight"]["mode"] == "text" else Qt.CursorShape.CrossCursor)

    def change_markup_settings(self, tool, changes):
        self.tool_settings[tool].update(changes)
        if self.edit_mode == tool:
            self._markup_cursor()
        self._update_context()

    def add_markup(self, page_id, annotation):
        if not self.closing and self._row_for_id(page_id) is not None:
            self.apply_document(add_annotation(self.document, page_id, annotation))
