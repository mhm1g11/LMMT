"""Measure UI responsiveness with a very large document (default 2000 pages).

Run with src on PYTHONPATH, for example:
    QT_QPA_PLATFORM=offscreen PYTHONPATH=src python tools/benchmark_large_document.py --pages 2000

Prints one JSON object: import, idle tick, edit, undo and scroll timings in
milliseconds plus the number of page widgets alive. No files outside a
temporary directory are written.
"""
import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def make_pdf(path, pages):
    from pypdf import PdfWriter
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    with open(path, "wb") as stream:
        writer.write(stream)
    writer.close()


def timed(function, repeat=1):
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        function()
        samples.append((time.perf_counter()-start)*1000)
    return round(statistics.median(samples), 2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=2000)
    args = parser.parse_args(argv)
    from PySide6.QtWidgets import QApplication
    from lmmt.ui.window import MainWindow
    from lmmt.document.organisation import rotate_pages
    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "large.pdf"
        make_pdf(source, args.pages)
        window = MainWindow()
        window.resize(1280, 820)
        window.show()
        app.processEvents()
        start = time.perf_counter()
        window.import_files([str(source)])
        while window.import_task or not window.document.pages:
            app.processEvents()
            time.sleep(.005)
        app.processEvents()
        result = {"pages": args.pages, "import_ms": round((time.perf_counter()-start)*1000)}
        result["tick_ms"] = timed(window._tick, 20)
        first = window.document.pages[0].id
        result["rotate_one_ms"] = timed(lambda: window.apply_document(
            rotate_pages(window.document, [first], 90)), 10)
        result["undo_ms"] = timed(window.undo, 5)
        result["redo_ms"] = timed(window.redo, 5)
        bar = window.scroll.verticalScrollBar()
        def scroll():
            bar.setValue(bar.value()+bar.pageStep()*25)
            window._tick()
        result["scroll_jump_ms"] = timed(scroll, 10)
        result["page_widgets"] = len(window.scroll.slots)
        result["live_canvases"] = len(window.scroll.canvases)
        result["undo_snapshots"] = len(window.history._undo)
        window.closing = True
        while not window.cleaned:
            window._tick()
            app.processEvents()
    print(json.dumps(result))
    return result


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
