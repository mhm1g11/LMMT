"""Font-free, scalable empty workspace watermark."""
from PySide6.QtCore import Qt,QRectF,QSize
from PySide6.QtGui import QPainter,QColor
from PySide6.QtWidgets import QWidget
from lmmt.branding import app_icon
from lmmt.ui.theme import color


class EmptyWorkspace(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName("Empty LMPT! workspace")
        self.setAutoFillBackground(False)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.fillRect(self.rect(),QColor(color("#e9eaec")))
        painter.setOpacity(.10)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        side = max(1,min(360,round(min(self.width(),self.height())*.6)))
        rect = QRectF((self.width()-side)/2,(self.height()-side)/2,side,side)
        bitmap = app_icon().pixmap(QSize(side,side),self.devicePixelRatioF())
        painter.drawPixmap(rect,bitmap,QRectF(bitmap.rect()))
        painter.end()
