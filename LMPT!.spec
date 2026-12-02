# -*- mode: python ; coding: utf-8 -*-
# Independent v2 packaging. LMMT!.spec and its assets remain unchanged.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH)
pdfium_data, pdfium_binaries, pdfium_imports = collect_all("pypdfium2")
raw_data, raw_binaries, raw_imports = collect_all("pypdfium2_raw")
a = Analysis(
    [str(root / "packaging" / "launch_lmpt.py")],
    pathex=[str(root / "src")],
    binaries=pdfium_binaries + raw_binaries,
    datas=pdfium_data + raw_data + [
        (str(root / "src/lmmt/ui/assets"), "lmmt/ui/assets"),
        (str(root / "src/lmmt/ui/icons"), "lmmt/ui/icons"),
    ],
    hiddenimports=pdfium_imports + raw_imports,
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[],
    noarchive=False, optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="LMPT!", icon=str(root / "src/lmmt/ui/assets/app.ico"),
    version=str(root / "packaging/windows-version.txt"),
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False,
)
