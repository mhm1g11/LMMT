"""Compact, resolution-independent UI chrome and vendored Lucide icons."""
from pathlib import Path
from functools import lru_cache
from lmmt.branding import ACCENT,ACCENT_TINT,RAIL_BACKGROUND
from lmmt.ui.theme import color, themed, is_dark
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
        selected = state == QIcon.State.On or mode == QIcon.Mode.Selected
        data = self.data.replace(b"#42474f", color(ACCENT if selected else "#42474f").encode())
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
    _data = (ICON_ROOT / f"{_name}.svg").read_bytes()
    (Path(_STYLE_ASSETS.name) / f"{_name}.svg").write_bytes(_data)
    (Path(_STYLE_ASSETS.name) / f"{_name}-dark.svg").write_bytes(_data.replace(b"#42474f", b"#d3d7dc"))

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
QWidget#contentsPanel { background: #f7f7f8; border-left: 1px solid #e0e2e5; }
QLabel#contentsTitle { color: #666d76; font-weight: 600; padding: 10px 12px 4px 12px; background: transparent; }
QTreeWidget#contents { background: transparent; border: 0; padding: 0 6px 6px 6px; outline: 0; }
QTreeWidget#contents::item { padding: 4px 2px; border-radius: 6px; color: #30343a; }
QTreeWidget#contents::item:hover { background: #e8e9ec; }
QTreeWidget#contents::item:selected { background: #d5e7e9; color: #252a31; }
QTreeWidget#contents::item:disabled { color: #a6a8ad; }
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


def window_style():
    """STYLE in the current theme."""
    style = themed(STYLE)
    if is_dark():
        style = style.replace("chevron-down.svg", "chevron-down-dark.svg")
        style = style.replace("chevron-up.svg", "chevron-up-dark.svg")
        # Fusion outlines tick boxes in a shade of the window colour: invisible when dark.
        style += """
QCheckBox::indicator, QGroupBox::indicator { width: 13px; height: 13px; border-radius: 3px;
    border: 1px solid #8a9199; background: #17191b; }
QCheckBox::indicator:checked, QGroupBox::indicator:checked { border: 1px solid #4fb3c1;
    background: #4fb3c1; }
"""
    return style


NOTE_ROLE = Qt.ItemDataRole.UserRole + 1  # number of post-it notes on the page


class ThumbnailDelegate(QStyledItemDelegate):
    """Fixed logical row, centred icon above its centred page number."""
    WIDTH, HEIGHT = 120, 166

    def sizeHint(self, option, index):
        return QSize(self.WIDTH, self.HEIGHT)

    def paint(self, painter, option, index):
        painter.save()
        rect = option.rect.adjusted(3, 2, -3, -2)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(color("#d5e7e9")))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(rect, QColor(color("#e0e2e5")))
        image = index.data(Qt.ItemDataRole.DecorationRole)
        if image and not image.isNull():
            image.paint(painter, QRect(rect.center().x()-52, rect.top()+5, 104, 132),
                        Qt.AlignmentFlag.AlignCenter)
        notes = index.data(NOTE_ROLE) or 0
        if notes:
            # A small yellow post-it in the corner of pages that carry notes.
            badge = QRect(rect.right()-24, rect.top()+4, 20, 20)
            painter.setPen(QColor("#b8932a"))
            painter.setBrush(QColor("#ffe566"))
            painter.drawRoundedRect(badge, 3, 3)
            painter.setPen(QColor("#4a3b00"))
            font = painter.font()
            font.setPixelSize(12)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(notes))
        painter.setFont(option.font)
        painter.setPen(QColor(color("#4c535d")))
        painter.drawText(QRect(rect.left(), rect.bottom()-23, rect.width(), 20),
                         Qt.AlignmentFlag.AlignCenter, str(index.data()))
        painter.restore()
