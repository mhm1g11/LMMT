"""Autosave of unsaved work, and finding it again after LMPT! closed unexpectedly."""
import os
import time
from pathlib import Path

AUTOSAVE_SECONDS = 120


def recovery_dir():
    from lmmt.editing.assets import user_data_dir
    return user_data_dir() / "recovery"


def autosave_path(pid=None):
    return recovery_dir() / f"unsaved-work-{pid or os.getpid()}.pdf"


def _running(pid):
    if pid == os.getpid():
        return True
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def leftover_autosaves():
    """Autosaves of LMPT! sessions that are no longer running, newest first."""
    folder = recovery_dir()
    if not folder.is_dir():
        return []
    for path in folder.glob("restored-*.pdf"):
        try:
            if not _running(int(path.stem.rsplit("-", 1)[1])):
                path.unlink(missing_ok=True)  # Already reopened by an earlier session.
        except (ValueError, OSError):
            pass
    found = []
    for path in folder.glob("unsaved-work-*.pdf"):
        try:
            pid = int(path.stem.rsplit("-", 1)[1])
        except ValueError:
            continue
        if not _running(pid):
            found.append(path)
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def describe(path):
    return time.strftime("%d %b %Y, %H:%M", time.localtime(path.stat().st_mtime))
