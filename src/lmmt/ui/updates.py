"""Ask GitHub for the latest release without blocking; never downloads or installs."""
from PySide6.QtCore import QObject, Signal, QUrl, QSettings
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from lmmt.branding import APP_NAME, APP_VERSION
from lmmt.updates import LATEST_API_URL, newer_release

SETTING = "updates/check_at_start"


def settings():
    return QSettings("LMPT", "LMPT")


def check_at_start():
    return settings().value(SETTING, True, type=bool)


def set_check_at_start(enabled):
    settings().setValue(SETTING, bool(enabled))


class UpdateChecker(QObject):
    """finished(release, error): release is (version, url) or None when up to date."""
    finished = Signal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = None
        self.reply = None

    def check(self):
        if self.reply is not None:
            return
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
        if self.manager is None:
            self.manager = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(LATEST_API_URL))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", f"LMPT/{APP_VERSION}".encode())
        request.setTransferTimeout(10000)
        self.reply = self.manager.get(request)
        self.reply.finished.connect(self._finished)

    def _finished(self):
        from PySide6.QtNetwork import QNetworkReply
        reply, self.reply = self.reply, None
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.finished.emit(None, reply.errorString())
            return
        try:
            release = newer_release(bytes(reply.readAll()))
        except ValueError as error:
            self.finished.emit(None, str(error))
        else:
            self.finished.emit(release, "")


def offer_download(parent, release):
    """Non-blocking notice; the browser opens only if the user asks."""
    version, url = release
    box = QMessageBox(parent)
    box.setWindowTitle("Update available")
    box.setIcon(QMessageBox.Icon.Information)
    box.setText(f"{APP_NAME} {version} is available.")
    box.setInformativeText(f"You have {APP_VERSION}. Open the download page?")
    download = box.addButton("Open download page", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
    box.buttonClicked.connect(
        lambda button: button is download and QDesktopServices.openUrl(QUrl(url)))
    box.open()
    return box
