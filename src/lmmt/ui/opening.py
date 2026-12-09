"""Files handed over by the operating system: command line and macOS open events."""
from pathlib import Path

from PySide6.QtCore import QObject, QEvent, QTimer

DIAGNOSTIC_FLAGS = ("--startup-report", "--import-report", "--update-report")


def files_from_arguments(argv):
    """Existing files named after the program; option-like arguments are ignored.

    Diagnostic runs consume their own file arguments, so they open nothing here.
    """
    if any(flag in argv for flag in DIAGNOSTIC_FLAGS):
        return []
    return [str(Path(value).resolve()) for value in argv[1:]
            if value and not value.startswith("-") and Path(value).is_file()]


class FileOpener(QObject):
    """Collect open requests until a window exists, then import them in batches.

    macOS delivers one FileOpen event per double-clicked document, possibly
    before the window is built and possibly repeating a command-line argument.
    """

    def __init__(self, app):
        super().__init__(app)
        self.window = None
        self.pending = []
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.flush)
        app.installEventFilter(self)

    def eventFilter(self, target, event):
        if event.type() == QEvent.Type.FileOpen:
            path = event.file()
            if path:
                self.add([path])
            return True
        return False

    def add(self, paths):
        for path in paths:
            resolved = str(Path(path).resolve())
            if resolved not in self.pending:
                self.pending.append(resolved)
        if self.pending:
            self.timer.start()

    def attach(self, window):
        self.window = window
        if self.pending:
            self.timer.start()

    def flush(self):
        if self.window is None or self.window.closing or not self.pending:
            return
        paths, self.pending = self.pending, []
        if all(Path(path).suffix.lower() == ".pdf" for path in paths):
            # Opening PDFs from the system is a viewing task; the import pane would only
            # take room. Other formats keep it open so a failed conversion stays visible.
            self.window.collapse_sources()
        self.window.import_files(paths)
        if self.window.isMinimized():
            self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()
