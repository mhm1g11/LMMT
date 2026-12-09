"""Word, Excel and PowerPoint for Mac, driven with AppleScript.

Office for Mac is sandboxed and asks for access to files it has not been given. A copy
of the input is therefore converted under the same names in one LMPT! folder every time,
so that an allowed file stays allowed; the copy is deleted
afterwards. Only that copy is opened and closed; other open documents are left alone, and
the app is quit only if this started it. LibreOffice, which asks nothing, is preferred
(see legacy.convert_to_pdf).
"""
import shutil
import subprocess
import threading
from pathlib import Path

APPLICATIONS = (Path("/Applications"), Path.home() / "Applications")
STAGING_ROOT = Path.home() / "Library" / "Application Support" / "LMPT" / "office"
STAGING_NAME = "LMPT-conversion"
_LOCK = threading.Lock()  # The fixed names allow one conversion at a time.
# Macro-enabled formats are never handed to Office: AppleScript cannot force macros off.
APPS = {
    "Microsoft Word": (".doc", ".docx", ".rtf", ".odt"),
    "Microsoft Excel": (".xls", ".xlsx", ".ods"),
    "Microsoft PowerPoint": (".ppt", ".pptx", ".odp"),
}
MACRO_EXTENSIONS = (".docm", ".xlsm", ".xlsb", ".pptm")

_SCRIPT = """
on run argv
    set sourcePath to item 1 of argv
    set targetPath to item 2 of argv
    set itemName to item 3 of argv
    set sourceFile to POSIX file sourcePath
    set targetFile to POSIX file targetPath
    set wasRunning to application "{app}" is running
    with timeout of 280 seconds
        tell application "{app}"
            try
                close {kind} itemName saving no
            end try
            try
{convert}
            on error failure number code
                try
                    close {kind} itemName saving no
                end try
                if not wasRunning and (count of {kind}s) is 0 then quit
                error failure number code
            end try
            if not wasRunning and (count of {kind}s) is 0 then quit
        end tell
    end timeout
end run
"""

SCRIPTS = {
    "Microsoft Word": _SCRIPT.format(app="Microsoft Word", kind="document", convert="""\
                open file name sourcePath read only true without add to recent files
                set theDocument to document itemName
                save as theDocument file name targetPath file format format PDF
                close theDocument saving no"""),
    "Microsoft Excel": _SCRIPT.format(app="Microsoft Excel", kind="workbook", convert="""\
                open workbook workbook file name sourcePath update links 0 with read only
                set theBook to workbook itemName
                save workbook as theBook filename targetPath file format PDF file format
                close theBook saving no"""),
    # PowerPoint may return from "open" before the presentation exists.
    "Microsoft PowerPoint": _SCRIPT.format(app="Microsoft PowerPoint", kind="presentation",
                                           convert="""\
                open sourceFile
                repeat 120 times
                    if exists presentation itemName then exit repeat
                    delay 0.5
                end repeat
                set theSlides to presentation itemName
                save theSlides in targetFile as save as PDF
                close theSlides saving no"""),
}


def office_app_for(extension):
    """Installed Office app able to convert this extension, or None."""
    for name, extensions in APPS.items():
        if extension.lower() in extensions and any((root / f"{name}.app").is_dir()
                                                   for root in APPLICATIONS):
            return name
    return None


def missing_message(extension):
    """What a Mac without a usable converter needs for this file."""
    extension = extension.lower()
    free = "LibreOffice (free, from libreoffice.org)"
    if extension in MACRO_EXTENSIONS:
        return (f"Files with macros are not opened in Microsoft Office. Install {free}, "
                "or save a copy without macros.")
    for name, extensions in APPS.items():
        if extension in extensions:
            return f"Converting this file needs {name} or {free}."
    return f"Converting this file needs {free}."


def convert(source, target_pdf, app):
    source, target_pdf = Path(source), Path(target_pdf)
    copy = STAGING_ROOT / f"{STAGING_NAME}{source.suffix.lower()}"
    produced = copy.with_suffix(".pdf")
    with _LOCK:
        STAGING_ROOT.mkdir(parents=True, exist_ok=True)
        try:
            produced.unlink(missing_ok=True)  # Never return an earlier file's output.
            shutil.copyfile(source, copy)
            run_script(SCRIPTS[app], [str(copy), str(produced), copy.name], app)
            if not produced.is_file() or not produced.stat().st_size:
                raise RuntimeError(f"{app} did not produce a PDF for {source.name}.")
            shutil.move(str(produced), str(target_pdf))
        finally:
            copy.unlink(missing_ok=True)
            produced.unlink(missing_ok=True)


def run_script(script, arguments, app):
    try:
        result = subprocess.run(["/usr/bin/osascript", "-", *arguments], input=script,
                                capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"{app} did not answer in time. Check {app} for an open "
                           "dialog, close it and try again.") from error
    if result.returncode:
        detail = result.stderr.strip()
        if "-1743" in detail:
            raise RuntimeError(
                f"LMPT! is not allowed to control {app}. Allow it in System Settings > "
                "Privacy & Security > Automation, then import the file again.")
        raise RuntimeError(f"{app} could not convert the file: {detail}")
