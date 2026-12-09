"""About box: version, licences, project links and the manual update check."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
                               QDialogButtonBox)

from lmmt.branding import APP_NAME, APP_DISPLAY_NAME, APP_VERSION, app_icon
from lmmt.updates import REPOSITORY_URL, ISSUES_URL
from lmmt.ui.updates import UpdateChecker, offer_download, check_at_start, set_check_at_start

COMPONENTS = ("Built with Qt for Python (PySide6, LGPL-3.0), PDFium via pypdfium2 "
              "(Apache-2.0 / BSD-3-Clause), pypdf (BSD-3-Clause), Pillow (MIT-CMU), "
              "cryptography (Apache-2.0 / BSD) and Lucide icons (ISC).")


class AboutDialog(QDialog):
    def __init__(self, parent=None, checker=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(QSize(72, 72), self.devicePixelRatioF()))
        header.addWidget(logo)
        title = QLabel(f"<h2>{APP_DISPLAY_NAME} ({APP_NAME})</h2>Version {APP_VERSION}")
        title.setWordWrap(True)
        header.addWidget(title, 1)
        layout.addLayout(header)
        self.tagline = QLabel("<i>Built out of hatred for Adobe Acrobat.</i>")
        self.tagline.setWordWrap(True)
        layout.addWidget(self.tagline)
        self.licence = QLabel("© Mats Marquardt. Released under the MIT licence.\n" + COMPONENTS)
        self.licence.setWordWrap(True)
        layout.addWidget(self.licence)
        self.links = QLabel(f'<a href="{REPOSITORY_URL}">Project page</a> &nbsp; '
                            f'<a href="{ISSUES_URL}">Report a bug</a>')
        self.links.setOpenExternalLinks(True)
        self.links.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        layout.addWidget(self.links)
        self.check_button = QPushButton("Check for updates")
        self.check_button.clicked.connect(self.check)
        layout.addWidget(self.check_button)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.at_start = QCheckBox("Check for updates when LMPT! starts (contacts github.com)")
        self.at_start.setChecked(check_at_start())
        self.at_start.toggled.connect(set_check_at_start)
        layout.addWidget(self.at_start)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.checker = checker or UpdateChecker(self)
        self.checker.finished.connect(self.show_result)

    def check(self):
        self.status.setText("Checking...")
        self.check_button.setEnabled(False)
        self.checker.check()

    def show_result(self, release, error):
        self.check_button.setEnabled(True)
        if error:
            self.status.setText("Could not check for updates: " + error)
        elif release:
            self.status.setText(f"Version {release[0]} is available.")
            offer_download(self, release)
        else:
            self.status.setText("You have the latest version.")
