"""Compact, resolution-independent UI chrome and vendored Lucide icons."""
from pathlib import Path
from functools import lru_cache
from lmmt.branding import ACCENT,ACCENT_TINT,RAIL_BACKGROUND
from tempfile import TemporaryDirectory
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
        data = self.data.replace(b"#42474f",ACCENT.encode()) if state == QIcon.State.On or mode == QIcon.Mode.Selected else self.data
        QSvgRenderer(data).render(painter, QRectF(rect))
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


@lru_cache(maxsize=64)
def icon(name):
    return QIcon(SvgIconEngine((ICON_ROOT / f"{name}.svg").read_bytes()))


def ui_font():
    font = QFont()
    font.setFamilies(["Helvetica", "Arial"])
    font.setPointSizeF(10)
    return font


# QSS image loading cannot use our byte-based QIconEngine. Local SVG copies
# also work when the installed package lives on a UNC share. Kept until exit.
_STYLE_ASSETS = TemporaryDirectory(prefix="lmmt-theme-")
for _name in ("chevron-down", "chevron-up"):
    (Path(_STYLE_ASSETS.name) / f"{_name}.svg").write_bytes((ICON_ROOT / f"{_name}.svg").read_bytes())

STYLE = """
QMainWindow, QWidget { background: #f5f5f5; color: #30343a; }
QToolBar { border: 0; spacing: 3px; background: #fafafa; padding: 4px; }
QToolBar::separator { background: #dedfe1; width: 1px; height: 1px; margin: 7px 4px; }
QToolButton { border: 1px solid transparent; border-radius: 4px; padding: 5px;
              background: transparent; }
QToolButton:hover { background: #e9eaec; }
QToolButton:pressed { background: #d6d9dd; }
QToolButton:checked { background: #d5e7e9; border-left: 3px solid #075965; }
QToolButton:disabled { background: transparent; color: #a6a8ad; }
QListWidget, QScrollArea, QGraphicsView { background: #e9eaec; border: 0; }
QListWidget::item { padding: 3px; border-radius: 4px; }
QListWidget::item:selected { background: #d5e7e9; color: #252a31; }
QComboBox, QDoubleSpinBox, QSpinBox { background: #fafafa; border: 1px solid #dedfe1;
                                   border-radius: 3px; padding: 3px; }
QPushButton { background: #fafafa; border: 1px solid #dedfe1; border-radius: 4px; padding: 5px; }
QPushButton:hover { background: #e9eaec; }
QSplitter::handle { background: #dedfe1; width: 2px; }
QProgressBar { border: 0; border-radius: 3px; background: #e1e3e6; color: #30343a;
               text-align: center; max-height: 16px; }
QProgressBar::chunk { background: #075965; border-radius: 3px; }
QScrollBar:vertical { width: 7px; background: transparent; margin: 2px; }
QScrollBar:horizontal { height: 7px; background: transparent; margin: 2px; }
QScrollBar::handle { background: #b7bbc1; border-radius: 2px; min-height: 28px; min-width: 28px; }
QScrollBar::handle:hover { background: #8c939d; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QComboBox, QDoubleSpinBox, QSpinBox { border: 0; border-radius: 5px; background: #e8e9ec; min-height: 22px; padding: 2px 6px; }
QComboBox:hover, QDoubleSpinBox:hover, QSpinBox:hover { background: #e0e2e6; }
QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus { background: #d5e7e9; }
QComboBox { padding-right: 20px; }
QComboBox::down-arrow { image: url("$ASSETS/chevron-down.svg"); width: 12px; height: 12px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url("$ASSETS/chevron-up.svg"); width: 10px; height: 9px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url("$ASSETS/chevron-down.svg"); width: 10px; height: 9px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 18px; border: 0; }
QComboBox QAbstractItemView { background: #fafafa; border: 1px solid #e0e2e5; border-radius: 6px; padding: 4px; selection-background-color: #d5e7e9; selection-color: #30343a; outline: 0; }
QSpinBox::up-button, QDoubleSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 16px; border: 0; background: transparent; }
QSpinBox::down-button, QDoubleSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 16px; border: 0; background: transparent; }
QMenu { background: #fafafa; border: 1px solid #e0e2e5; border-radius: 7px; padding: 5px; }
QMenu::item { padding: 6px 22px; border-radius: 4px; }
QMenu::item:selected { background: #d5e7e9; }
QMenu::item:disabled { color: #a6a8ad; }
QMenu::separator { height: 1px; background: #e5e6e9; margin: 4px 8px; }
QSlider::groove:horizontal { height: 4px; background: #d5d9de; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #075965; border-radius: 2px; }
QSlider::handle:horizontal { background: #fafafa; border: 1px solid #c8cdd4; width: 12px; margin: -5px 0; border-radius: 6px; }
QSlider::handle:horizontal:hover { background: #d5e7e9; border: 1px solid #075965; }
QStatusBar { background: #fafafa; border-top: 1px solid #e7e8eb; }
QStatusBar::item { border: 0; }
QToolBar#toolRail { padding-top: 6px; padding-bottom: 6px; }

QWidget#contextSurface, QWidget#contextToolbar, QWidget#contextGroup { background: #fafafa; }
QFrame#toolbarDivider { background: #d7dfe0; border: 0; }
QSlider { background: transparent; }
QTextEdit, QLineEdit { selection-background-color: #075965; selection-color: white; }
QToolTip { background: #30343a; color: #fafafa; border: 0; padding: 5px; }
QLabel#dropZone { background: #f7f7f8; border: 1px dashed #c9cdd2; border-radius: 5px;
                 color: #666d76; padding: 10px; }
""".replace("$ASSETS", Path(_STYLE_ASSETS.name).as_posix())


class ThumbnailDelegate(QStyledItemDelegate):
    """Fixed logical row, centred icon above its centred page number."""
    WIDTH, HEIGHT = 120, 166

    def sizeHint(self, option, index):
        return QSize(self.WIDTH, self.HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        rect = option.rect.adjusted(3, 2, -3, -2)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor("#d5e7e9"))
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
