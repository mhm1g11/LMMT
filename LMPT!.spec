# -*- mode: python ; coding: utf-8 -*-
# Release build: a folder (dist/LMPT) that packaging/windows/LMPT.iss turns into an
# installer. LMPT_BUILD_MODE=onefile builds the slower-starting portable dist/LMPT!.exe.
import os
import importlib.util
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files,collect_dynamic_libs

root = Path(SPECPATH)
for dependency in ("pythoncom","pywintypes","win32com.client"):
    if importlib.util.find_spec(dependency) is None:
        raise SystemExit("Windows builds require Office integration: pip install -e .[build,office]")
assets = root / "src/lmmt/ui/assets"
a = Analysis(
    [str(root / "packaging/launch_lmpt.py")], pathex=[str(root / "src")],
    binaries=collect_dynamic_libs("pypdfium2_raw"),
    datas=collect_data_files("pypdfium2")+collect_data_files("pypdfium2_raw")+
          [(str(p),"lmmt/ui/assets") for p in assets.glob("icon-*.png")]+
          [(str(assets/"app.ico"),"lmmt/ui/assets"),
           (str(root / "src/lmmt/ui/icons"),"lmmt/ui/icons")],
    hiddenimports=["pythoncom","pywintypes","win32com.client","win32timezone"],
    hookspath=[],hooksconfig={},runtime_hooks=[],
    excludes=["tkinter","_tkinter","numpy","pytest","IPython","pypdfium2.__main__",
              "PySide6.QtQml","PySide6.QtQuick","PySide6.QtWebEngineCore",
              "PySide6.QtWebEngineWidgets","PySide6.QtMultimedia"],
    noarchive=False,optimize=0,
)
pyz = PYZ(a.pure)
options = dict(name="LMPT!",icon=str(assets/"app.ico"),
               version=str(root/"packaging/windows-version.txt"),debug=False,
               bootloader_ignore_signals=False,strip=False,upx=False,
               console=False,disable_windowed_traceback=False)
mode = os.environ.get("LMPT_BUILD_MODE","folder").lower()
if mode not in ("folder","onefile"):
    raise SystemExit("LMPT_BUILD_MODE must be folder or onefile")
if mode == "onefile":
    exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],**options)
else:
    exe = EXE(pyz,a.scripts,[],exclude_binaries=True,**options)
    collect = COLLECT(exe,a.binaries,a.datas,name="LMPT",strip=False,upx=False)
