"""Workers return data via queued signals; widgets and pixmaps stay on the UI thread."""
from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class Signals(QObject):
    done = Signal(object, object, str)


class Task(QRunnable):
    def __init__(self, token, function):
        super().__init__()
        self.token = token
        self.function = function
        self.signals = Signals()

    @Slot()
    def run(self):
        try:
            result = self.function()
        except Exception as error:
            self.signals.done.emit(self.token, None, str(error) or type(error).__name__)
        else:
            self.signals.done.emit(self.token, result, "")
