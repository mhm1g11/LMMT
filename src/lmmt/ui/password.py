"""Choose a new password for a protected copy; never stored or logged."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QLineEdit, QLabel,
                               QDialogButtonBox)


class NewPasswordDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Protect with a password")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.first = QLineEdit()
        self.second = QLineEdit()
        for field, name in ((self.first, "Password"), (self.second, "Repeat password")):
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setAccessibleName(name)
            field.textChanged.connect(self._check)
            form.addRow(name, field)
        layout.addLayout(form)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                        | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self._check()

    def _check(self):
        matching = bool(self.first.text()) and self.first.text() == self.second.text()
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(matching)
        if self.second.text() and not matching:
            self.hint.setText("The passwords do not match yet.")
        else:
            self.hint.setText("The PDF cannot be opened without this password, "
                              "and it cannot be recovered if you forget it.")

    def password(self):
        return self.first.text()
