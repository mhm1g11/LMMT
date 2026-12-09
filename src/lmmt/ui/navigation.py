"""Page counter and in-document search, shown above the pages."""
from PySide6.QtCore import QObject, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QToolButton, QWidget

from lmmt.ui.chrome import icon
from lmmt.ui.workers import Task


class PageCounter(QWidget):
    """'3 / 12': type a number and press Enter to jump to that page."""
    go_to = Signal(int)  # zero-based

    def __init__(self):
        super().__init__()
        self.setObjectName("contextGroup")
        self.total = 0
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.field = QLineEdit()
        self.field.setFixedWidth(44)
        self.field.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.field.setValidator(QIntValidator(1, 999999, self.field))
        self.field.setToolTip("Current page; type a number and press Enter to go there")
        self.field.setAccessibleName("Current page")
        self.field.returnPressed.connect(self._submit)
        self.label = QLabel("/ 0")
        self.label.setObjectName("valueDisplay")
        self.label.setStyleSheet("background: transparent;")
        self.label.setToolTip("Number of pages")
        row.addWidget(self.field)
        row.addWidget(self.label)
        self.setFocusProxy(self.field)
        self.set_state(None, 0)

    def set_state(self, current, total):
        """current is a zero-based row, or None."""
        self.total = total
        self.setEnabled(total > 0)
        self.label.setText(f"/ {total}")
        self.label.setAccessibleName(f"of {total} pages")
        if not self.field.hasFocus():
            self.field.setText("" if current is None or not total else str(current+1))

    def _submit(self):
        if self.total and self.field.text().isdigit():
            self.go_to.emit(min(max(int(self.field.text()), 1), self.total)-1)
        self.field.clearFocus()


class FindField(QLineEdit):
    submitted = Signal(bool)  # True with Shift held
    escaped = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.submitted.emit(bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        elif event.key() == Qt.Key.Key_Escape:
            self.escaped.emit()
        else:
            super().keyPressEvent(event)


class FindBar(QWidget):
    """Search field with previous / next and a match count."""
    query_changed = Signal(str)
    next_requested = Signal()
    previous_requested = Signal()
    closed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("contextSurface")
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 0, 6, 0)
        row.setSpacing(6)
        row.addStretch(1)
        self.field = FindField()
        self.field.setPlaceholderText("Find in document")
        self.field.setClearButtonEnabled(True)
        self.field.setFixedWidth(220)
        self.field.setAccessibleName("Find in document")
        self.status = QLabel()
        self.status.setObjectName("valueDisplay")
        self.status.setStyleSheet("background: transparent;")
        self.status.setMinimumWidth(78)
        self.previous = self._button("chevron-up", "Previous match (Shift+Enter)")
        self.next = self._button("chevron-down", "Next match (Enter)")
        self.close_button = self._button("x", "Close search (Esc)")
        for widget in (self.field, self.status, self.previous, self.next, self.close_button):
            row.addWidget(widget)
        row.addStretch(1)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(250)
        self.timer.timeout.connect(lambda: self.query_changed.emit(self.field.text()))
        self.field.textChanged.connect(lambda _: self.timer.start())
        self.field.submitted.connect(self._submit)
        self.field.escaped.connect(self.closed)
        self.previous.clicked.connect(self.previous_requested)
        self.next.clicked.connect(self.next_requested)
        self.close_button.clicked.connect(self.closed)
        self.setFixedHeight(34)

    @staticmethod
    def _button(name, tooltip):
        button = QToolButton()
        button.setIcon(icon(name))
        button.setIconSize(QSize(16, 16))
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        return button

    def _submit(self, backwards):
        if self.timer.isActive():
            self.timer.stop()
            self.query_changed.emit(self.field.text())
        elif backwards:
            self.previous_requested.emit()
        else:
            self.next_requested.emit()

    def set_status(self, text):
        self.status.setText(text)
        self.status.setAccessibleName(text)

    def open(self):
        self.show()
        self.field.setFocus()
        self.field.selectAll()


class Finder(QObject):
    """Runs the search off the UI thread and tracks the current match."""
    changed = Signal()

    def __init__(self, pool):
        super().__init__()
        self.pool = pool
        self.query = ""
        self.token = 0
        self.cancelled = None
        self.matches = []  # (page_id, rects) in page order
        self.current = -1
        self.busy = False
        self.by_page = {}

    def clear(self):
        self._cancel()
        self.query, self.matches, self.current, self.busy, self.by_page = "", [], -1, False, {}
        self.changed.emit()

    def _cancel(self):
        self.token += 1
        if self.cancelled is not None:
            self.cancelled["stop"] = True
            self.cancelled = None

    def search(self, query, pages, start_page_id=None):
        """pages: (page_id, pdf_path, page_index) in display order."""
        self._cancel()
        self.query = query.strip()
        self.matches, self.current, self.by_page = [], -1, {}
        if not self.query:
            self.busy = False
            self.changed.emit()
            return
        self.busy = True
        flag = self.cancelled = {"stop": False}
        needle = self.query

        def work():
            from lmmt.rendering.pdfium import find_text  # Load the PDF engine only when searching.
            found = []
            for page_id, path, index in pages:
                if flag["stop"]:
                    return None
                found.extend((page_id, rects) for rects in find_text(str(path), index, needle))
            return found

        task = Task((self.token, start_page_id), work)
        task.signals.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self.pool.start(task)
        self.changed.emit()

    def _done(self, token, result, error):
        if token[0] != self.token or result is None:
            return
        self.busy = False
        self.matches = result if not error else []
        order = {}
        self.by_page = {}
        for number, (page_id, _) in enumerate(self.matches):
            order.setdefault(page_id, number)
            self.by_page.setdefault(page_id, []).append(number)
        start = order.get(token[1])
        self.current = start if start is not None else (0 if self.matches else -1)
        self.changed.emit()

    def step(self, direction):
        if self.matches:
            self.current = (self.current+direction) % len(self.matches)
            self.changed.emit()

    def current_match(self):
        return self.matches[self.current] if 0 <= self.current < len(self.matches) else None

    def for_page(self, page_id):
        """Highlights on one page: ((rects, is_current), ...)."""
        return tuple((self.matches[n][1], n == self.current) for n in self.by_page.get(page_id, ()))

    def status(self):
        if not self.query:
            return ""
        if self.busy:
            return "Searching..."
        if not self.matches:
            return "No matches"
        return f"{self.current+1} of {len(self.matches)}"
