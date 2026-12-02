"""Run the v2 browser with python -m lmmt."""
import sys
from PySide6.QtWidgets import QApplication
from lmmt.ui.window import MainWindow
from lmmt.ui.chrome import ui_font
from lmmt.branding import configure_application, configure_windows_identity


def main():
    configure_windows_identity()
    app = QApplication(sys.argv)
    configure_application(app)
    app.setStyle("Fusion")
    app.setFont(ui_font())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
