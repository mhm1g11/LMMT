"""Light and dark chrome. Pages, annotations and signature paper never change colour."""
import re

from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import QColor, QGuiApplication, QPalette

from lmmt.branding import ACCENT

MODES = ("system", "light", "dark")
SETTING = "appearance/mode"
# Dark counterpart of every light chrome colour.
DARK = {
    "#f5f5f5": "#1e2023", "#fafafa": "#26292d", "#30343a": "#e4e6e9", "#252a31": "#f2f4f6",
    "#42474f": "#d3d7dc", "#4c535d": "#c3c8ce", "#666d76": "#a8afb8", "#a6a8ad": "#62676e",
    "#dedfe1": "#3b3f45", "#d7dfe0": "#3b3f45", "#e7e8eb": "#34383d", "#e0e2e5": "#3b3f45",
    "#e5e6e9": "#3b3f45", "#c9cdd2": "#4a5058", "#c8cdd4": "#80868e", "#d5d9de": "#44494f",
    "#e9eaec": "#17191b", "#e8e9ec": "#33373c", "#e0e2e6": "#3c4147", "#e1e3e6": "#34383d",
    "#f7f7f8": "#222427", "#d6d9dd": "#454a51", "#b7bbc1": "#53585f", "#8c939d": "#767d86",
    "#d5e7e9": "#17444b", ACCENT: "#4fb3c1",
}
_dark = False


def is_dark():
    return _dark


def color(light):
    """The current theme's version of a light chrome colour."""
    return DARK.get(light.lower(), light) if _dark else light


def themed(style):
    """Translate a light style sheet in one pass, so mappings never chain."""
    if not _dark:
        return style
    return re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: color(m.group(0)), style)


def settings():
    return QSettings("LMPT", "LMPT")


def saved_mode():
    value = settings().value(SETTING, "system", type=str)
    return value if value in MODES else "system"


def save_mode(mode):
    if mode not in MODES:
        raise ValueError("Unknown appearance")
    settings().setValue(SETTING, mode)


def system_is_dark():
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def apply_mode(app, mode):
    """Set the application palette for mode; windows then restyle themselves."""
    global _dark
    hints = QGuiApplication.styleHints()
    # Qt 6.8+ can also match native title bars and menus to an explicit choice.
    if hasattr(hints, "setColorScheme"):
        if mode == "system":
            hints.unsetColorScheme()
        else:
            hints.setColorScheme(Qt.ColorScheme.Dark if mode == "dark" else Qt.ColorScheme.Light)
    _dark = system_is_dark() if mode == "system" else mode == "dark"
    app.setPalette(palette())


def palette():
    result = QPalette()
    roles = QPalette.ColorRole
    for role, light in ((roles.Window, "#f5f5f5"), (roles.WindowText, "#30343a"),
                        (roles.Base, "#fafafa"), (roles.AlternateBase, "#f5f5f5"),
                        (roles.Text, "#30343a"), (roles.Button, "#fafafa"),
                        (roles.ButtonText, "#30343a"), (roles.ToolTipBase, "#30343a"),
                        (roles.ToolTipText, "#fafafa"), (roles.PlaceholderText, "#666d76"),
                        (roles.Highlight, ACCENT), (roles.Link, ACCENT), (roles.LinkVisited, ACCENT)):
        result.setColor(role, QColor(color(light)))
    result.setColor(roles.HighlightedText, QColor("#10262a" if _dark else "#ffffff"))
    for role in (roles.Text, roles.ButtonText, roles.WindowText):
        result.setColor(QPalette.ColorGroup.Disabled, role, QColor(color("#a6a8ad")))
    return result
