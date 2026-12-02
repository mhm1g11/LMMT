"""Public product identity; the internal package and launch command stay lmmt."""
from functools import lru_cache
from importlib.resources import files

APP_NAME = "LMPT!"
APP_DISPLAY_NAME = "Let Me PDF This!"
APP_VERSION = "2.0.0.dev0"
WINDOW_TITLE = f"{APP_DISPLAY_NAME} - 2.0"
WINDOWS_APP_ID = "LMPT.DocumentWorkspace.2"
# Sampled at (12% width, 50% height) in the transparent logo master: RGB 7/89/101.
ACCENT = "#075965"
ACCENT_TINT = "#d5e7e9"
RAIL_BACKGROUND = "#fafafa"
ASSET_SIZES = (16,24,32,48,64,128,256,512)


@lru_cache(maxsize=1)
def app_icon():
    """Load PNG bytes so icons also work on network shares and in frozen builds."""
    from PySide6.QtGui import QIcon, QPixmap
    result = QIcon()
    root = files("lmmt.ui").joinpath("assets")
    for size in ASSET_SIZES:
        bitmap = QPixmap()
        if not bitmap.loadFromData(root.joinpath(f"icon-{size}.png").read_bytes(), "PNG"):
            raise RuntimeError("Could not load the LMPT! application icon")
        result.addPixmap(bitmap)
    return result


def configure_application(app):
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(app_icon())


def configure_windows_identity():
    """Group the running Python launch under LMPT! in the Windows taskbar."""
    import sys
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(WINDOWS_APP_ID)
