"""Run LMPT! with python -m lmmt. Diagnostic options are opt-in."""
import sys
from time import perf_counter

ENTRY_TIME = perf_counter()


def _crash_log():
    """Record crashes and unexpected errors in the user's data folder, to report them."""
    try:
        import faulthandler, traceback
        from lmmt.editing.assets import user_data_dir
        folder = user_data_dir() / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        log = open(folder / "crash.log", "a", encoding="utf-8")
        faulthandler.enable(log)

        def record(kind, value, trace):
            from datetime import datetime
            log.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S}\n")
            traceback.print_exception(kind, value, trace, file=log)
            log.flush()
            sys.__excepthook__(kind, value, trace)
        sys.excepthook = record
        return log
    except Exception:
        return None


def main():
    crash_log = _crash_log()
    from lmmt.branding import configure_application,configure_windows_identity
    configure_windows_identity()
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    qt_loaded = perf_counter()
    from lmmt.ui.window import MainWindow
    from lmmt.ui.chrome import ui_font
    ui_loaded = perf_counter()
    # Read arguments before Qt consumes its own options, and listen for macOS
    # open events before anything can process them.
    arguments = list(sys.argv)
    app = QApplication(sys.argv)
    from lmmt.ui.opening import FileOpener,files_from_arguments,DIAGNOSTIC_FLAGS
    opener = FileOpener(app)
    opener.add(files_from_arguments(arguments))
    configure_application(app)
    app.setStyle("Fusion")
    app.setFont(ui_font())
    window = MainWindow()
    if not any(flag in sys.argv for flag in DIAGNOSTIC_FLAGS):
        from lmmt.ui.theme import saved_mode
        window.set_appearance(saved_mode())
    diagnostic = any(flag in sys.argv for flag in DIAGNOSTIC_FLAGS)
    if diagnostic:
        from lmmt.diagnostics import attach_diagnostics
        attach_diagnostics(app,window,sys.argv,dict(entry=ENTRY_TIME,qt_loaded=qt_loaded,ui_loaded=ui_loaded))
    window.show()
    # Take the foreground, so Explorer's tooltip from the double-click goes away.
    window.raise_()
    window.activateWindow()
    opener.attach(window)
    if not diagnostic:
        # Well after the first paint, so startup never waits for the network.
        QTimer.singleShot(3000,window.check_for_updates_quietly)
        QTimer.singleShot(400,window.offer_recovery)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
