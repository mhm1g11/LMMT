"""Compact, resolution-independent UI chrome and vendored Lucide icons."""
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QRect, QRectF
from PySide6.QtGui import QIcon, QFont, QColor, QPixmap, QPainter, QIconEngine
from PySide6.QtWidgets import QStyledItemDelegate, QStyle
from PySide6.QtSvg import QSvgRenderer

ICON_ROOT = Path(__file__).with_name("icons")


class SvgIconEngine(QIconEngine):
    """Render SVG bytes directly, including on UNC workspaces and high-DPI screens."""
    def __init__(self, data):
        super().__init__()
        self.data = data

    def clone(self):
        return SvgIconEngine(self.data)

    def isNull(self):
        return False

    def paint(self, painter, rect, mode, state):
        painter.save()
        if mode == QIcon.Mode.Disabled:
            painter.setOpacity(.3)
        QSvgRenderer(self.data).render(painter, QRectF(rect))
        painter.restore()

    def pixmap(self, size, mode, state):
        result = QPixmap(size)
        result.fill(Qt.GlobalColor.transparent)
        painter = QPainter(result)
        self.paint(painter, QRect(0, 0, size.width(), size.height()), mode, state)
        painter.end()
        return result

    def scaledPixmap(self, size, mode, state, scale):
        result = self.pixmap(QSize(round(size.width()*scale), round(size.height()*scale)), mode, state)
        result.setDevicePixelRatio(scale)
        return result


def icon(name):
    return QIcon(SvgIconEngine((ICON_ROOT / f"{name}.svg").read_bytes()))


def ui_font():
    font = QFont()
    font.setFamilies(["Helvetica", "Arial"])
    font.setPointSizeF(10)
    return font


STYLE = """
QMainWindow, QWidget { background: #f5f5f5; color: #30343a; }
QToolBar { border: 0; spacing: 3px; background: #fafafa; padding: 4px; }
QToolBar::separator { background: #dedfe1; width: 1px; height: 1px; margin: 7px 4px; }
QToolButton { border: 1px solid transparent; border-radius: 4px; padding: 5px;
              background: transparent; }
QToolButton:hover { background: #e9eaec; }
QToolButton:pressed { background: #d6d9dd; }
QToolButton:checked { background: #e0e3e7; border-left: 3px solid #525b66; }
QToolButton:disabled { background: transparent; color: #a6a8ad; }
QListWidget, QScrollArea, QGraphicsView { background: #e9eaec; border: 0; }
QListWidget::item { padding: 3px; border-radius: 4px; }
QListWidget::item:selected { background: #d6dbe1; color: #252a31; }
QComboBox, QDoubleSpinBox, QSpinBox { background: #fafafa; border: 1px solid #dedfe1;
                                   border-radius: 3px; padding: 3px; }
QPushButton { background: #fafafa; border: 1px solid #dedfe1; border-radius: 4px; padding: 5px; }
QPushButton:hover { background: #e9eaec; }
QSplitter::handle { background: #dedfe1; width: 2px; }
QProgressBar { border: 0; border-radius: 3px; background: #e1e3e6; color: #30343a;
               text-align: center; max-height: 16px; }
QProgressBar::chunk { background: #b5bcc4; border-radius: 3px; }
QToolTip { background: #30343a; color: #fafafa; border: 0; padding: 5px; }
QLabel#dropZone { background: #f7f7f8; border: 1px dashed #c9cdd2; border-radius: 5px;
                 color: #666d76; padding: 10px; }
"""


class ThumbnailDelegate(QStyledItemDelegate):
    """Fixed logical row, centred icon above its centred page number."""
    WIDTH, HEIGHT = 120, 166

    def sizeHint(self, option, index):
        return QSize(self.WIDTH, self.HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        rect = option.rect.adjusted(3, 2, -3, -2)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor("#d6dbe1"))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(rect, QColor("#e0e2e5"))
        image = index.data(Qt.ItemDataRole.DecorationRole)
        if image and not image.isNull():
            image.paint(painter, QRect(rect.center().x()-52, rect.top()+5, 104, 132),
                        Qt.AlignmentFlag.AlignCenter)
        painter.setFont(option.font)
        painter.setPen(QColor("#4c535d"))
        painter.drawText(QRect(rect.left(), rect.bottom()-23, rect.width(), 20),
                         Qt.AlignmentFlag.AlignCenter, str(index.data()))
        painter.restore()
