"""Opt-in JSON startup/import probes used by packaged integration checks."""
import json
from pathlib import Path
from time import perf_counter
from PySide6.QtCore import QObject,QEvent,QTimer


def attach_diagnostics(app,window,argv,phases):
    def argument(flag):
        return Path(argv[argv.index(flag)+1]).resolve() if flag in argv else None
    startup_path,import_path = argument("--startup-report"),argument("--import-report")
    update_path = argument("--update-report")
    def write(path,data):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(data,indent=2),encoding="utf-8")
    class Probe(QObject):
        painted = False
        def eventFilter(self,target,event):
            if event.type() == QEvent.Type.Paint and not self.painted:
                self.painted = True
                QTimer.singleShot(0,self.ready)
            return False
        def ready(self):
            ready = perf_counter()
            if startup_path:
                write(startup_path,dict(ready_counter=ready,entry_to_ready=ready-phases["entry"],
                      qt_import=phases["qt_loaded"]-phases["entry"],ui_import=phases["ui_loaded"]-phases["qt_loaded"],
                      construction_and_paint=ready-phases["ui_loaded"],title=window.windowTitle(),
                      engines_loaded=[name for name in ("pypdf","pypdfium2","PIL.Image","pythoncom") if name in __import__("sys").modules]))
            if update_path:
                # Proves a packaged build can reach GitHub over TLS.
                from lmmt.ui.updates import UpdateChecker
                self.checker = UpdateChecker(self)
                self.checker.finished.connect(self.update_done)
                self.checker.check()
            elif import_path:
                inputs = argv[argv.index("--import-report")+2:]
                window.import_files(inputs)
                self.poll = QTimer(self)
                self.poll.setInterval(50)
                self.poll.timeout.connect(self.imports_done)
                self.poll.start()
            elif "--quit-after-startup" in argv:
                window.close()
        def update_done(self,release,error):
            write(update_path,dict(release=release,error=error))
            window.close()
        def imports_done(self):
            if window.import_task or window.pending:
                return
            self.poll.stop()
            from PySide6.QtCore import Qt
            sources = []
            for i in range(window.sources.count()):
                item = window.sources.item(i)
                sources.append(dict(name=item.text(),error=item.data(Qt.ItemDataRole.UserRole+1)))
            # Assemble and validate current order/edits using the same export pipeline.
            from lmmt.export.pdf import export_pdf
            output = import_path.with_suffix(".pdf")
            if window.document.pages:
                export_pdf(window.document,output,protected_paths=window.workspace.protected_paths)
            write(import_path,dict(completed=window.completed,failed=window.failed,
                 pages=len(window.document.pages),files=sources,export=str(output) if output.exists() else None))
            window.close()
    probe = Probe(window)
    window.installEventFilter(probe)
    window._diagnostic_probe = probe
