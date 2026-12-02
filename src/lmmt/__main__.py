"""Run the v2 browser with python -m lmmt."""
import sys
from PySide6.QtWidgets import QApplication
from lmmt.ui.window import MainWindow
from lmmt.ui.chrome import ui_font


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(ui_font())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
