"""Print the assembled PDF, including vector annotation appearances, to a Qt device."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter, QImage
from PySide6.QtPrintSupport import QPrinter
from pypdf import PdfReader
from lmmt.rendering.pdfium import render_page, page_geometry


def print_indices(count, first=0, last=0, reverse=False):
    start, stop = max(1, first or 1), min(count, last or count)
    return list(range(start-1, stop))[:: -1 if reverse else 1]


def print_target(page_size, printable, dpi, scaling="Fit page", percent=100):
    """Return a centred destination rectangle in printer pixels."""
    w, h = (value*dpi/72 for value in page_size)
    scale = min(printable.width()/w, printable.height()/h) if scaling == "Fit page" else percent/100 if scaling == "Custom" else 1
    w, h = w*scale, h*scale
    return QRectF(printable.center().x()-w/2, printable.center().y()-h/2, w, h)


def print_pdf(path, printer, scaling="Fit page", percent=100):
    with open(path, "rb") as stream:
        count = len(PdfReader(stream).pages)
    ranged = printer.printRange() == QPrinter.PrintRange.PageRange
    indices = print_indices(count, printer.fromPage() if ranged else 0, printer.toPage() if ranged else 0,
                            printer.pageOrder() == QPrinter.PageOrder.LastPageFirst)
    if not indices:
        raise ValueError("The print range contains no pages")
    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError("The printer could not start the job")
    try:
        for number, index in enumerate(indices):
            if printer.printerState() == QPrinter.PrinterState.Aborted:
                raise RuntimeError("Printing cancelled")
            if number and not printer.newPage():
                raise RuntimeError("The printer could not create a page")
            bounds = printer.pageLayout().paintRectPixels(printer.resolution())
            # PDFium applies source CropBox, rotation and annotation appearances.
            geometry = page_geometry(path, index)
            target = print_target(geometry.size, QRectF(bounds), printer.resolution(), scaling, percent)
            scale = min(300,printer.resolution())/72
            scale = min(scale,8192/max(geometry.size))
            with render_page(path, index, *(max(1,round(value*scale)) for value in geometry.size)) as bitmap:
                image = QImage(bitmap.tobytes(), bitmap.width, bitmap.height,
                               bitmap.width*3, QImage.Format.Format_RGB888).copy()
            painter.save()
            painter.setClipRect(QRectF(bounds))
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(target, image)
            painter.restore()
    finally:
        painter.end()
