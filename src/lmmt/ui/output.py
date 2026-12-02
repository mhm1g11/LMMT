"""Compact print scaling and asynchronous compression review dialogs."""
from uuid import uuid4
from PySide6.QtCore import Qt, QThreadPool, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                               QSpinBox, QDialogButtonBox, QFileDialog, QMessageBox, QProgressBar)
from lmmt.ui.workers import Task
from lmmt.export.compression import PRESETS, compress_pdf


def size_text(size):
    return f"{size/1024/1024:.2f} MB" if size >= 1024*1024 else f"{size/1024:.1f} KB"


class PrintOptions(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Print scaling")
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Scaling"))
        self.scaling = QComboBox()
        self.scaling.addItems(["Fit page", "Actual size", "Custom"])
        row.addWidget(self.scaling)
        self.percent = QSpinBox()
        self.percent.setRange(10,400)
        self.percent.setValue(100)
        self.percent.setSuffix(" %")
        self.percent.setEnabled(False)
        self.scaling.currentTextChanged.connect(lambda value: self.percent.setEnabled(value == "Custom"))
        row.addWidget(self.percent)
        layout.addLayout(row)
        layout.addWidget(QLabel("Choose paper size, orientation and page range in the system print dialog."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class CompressionDialog(QDialog):
    busy_changed = Signal(bool)

    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.source = source
        self.candidate = source.with_name(f"compressed-{uuid4().hex}.pdf")
        self.original_size = source.stat().st_size
        self.destination = None
        self.pending_close = False
        self.pool = parent.export_pool if parent is not None else QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.task = None
        self.setWindowTitle("Save compressed PDF")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        self.presets = QComboBox()
        self.presets.addItems(list(PRESETS))
        layout.addWidget(self.presets)
        self.description = QLabel()
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        self.summary = QLabel()
        self.summary.setMinimumHeight(65)
        layout.addWidget(self.summary)
        self.progress = QProgressBar()
        self.progress.setRange(0,0)
        self.progress.setFormat("Compressing...")
        layout.addWidget(self.progress)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.choose_destination)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.presets.currentTextChanged.connect(self.recompute)
        self.recompute()

    def recompute(self, *args):
        preset = self.presets.currentText()
        limits = PRESETS[preset]
        self.description.setText("Preserve original image pixels; compress streams and remove duplicate objects."
                                 if limits is None else f"Images up to {limits[0]} pixels on the long edge; JPEG quality {limits[1]}. Text, vectors and annotations stay intact. Images with transparency remain unchanged.")
        self.summary.setText("Compressing PDF...")
        self.presets.setEnabled(False)
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(False)
        self.progress.show()
        self.busy_changed.emit(True)
        self.task = Task(preset, lambda: compress_pdf(self.source, self.candidate, preset))
        self.task.signals.done.connect(self.finished_compression, Qt.ConnectionType.QueuedConnection)
        self.pool.start(self.task)

    def finished_compression(self, preset, size, error):
        self.task = None
        self.busy_changed.emit(False)
        self.presets.setEnabled(True)
        self.progress.hide()
        if self.pending_close:
            self.reject()
            return
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(not error)
        if error:
            self.summary.setText("Compression failed: "+error)
        else:
            reduction = 100*(1-size/self.original_size) if self.original_size else 0
            self.summary.setText(f"Current PDF: {size_text(self.original_size)}\nCompressed PDF: {size_text(size)}\nReduction: {reduction:.1f}%")

    def choose_destination(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save compressed PDF", "", "PDF (*.pdf)")
        if path:
            from lmmt.export.pdf import checked_destination
            if not path.lower().endswith(".pdf"):
                path += ".pdf"
            try:
                checked_destination(self.parent().document, path, self.parent().workspace.protected_paths)
            except ValueError as error:
                QMessageBox.warning(self, "Cannot save here", str(error))
                return
            self.destination = path
            self.accept()

    def reject(self):
        if self.task:
            self.pending_close = True
            self.buttons.setEnabled(False)
            self.summary.setText("Finishing compression and cleaning temporary files...")
            return
        self.candidate.unlink(missing_ok=True)
        super().reject()

    def closeEvent(self, event):
        if self.task:
            self.reject()
            event.ignore()
        else:
            self.candidate.unlink(missing_ok=True)
            super().closeEvent(event)
