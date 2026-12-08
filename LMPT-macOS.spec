# -*- mode: python ; coding: utf-8 -*-
# macOS application bundle: dist/LMPT!.app. Build on a Mac with
#   python -m PyInstaller --noconfirm LMPT-macOS.spec
# or python tools/build_macos_app.py (which also makes the .dmg).
# Optional: LMPT_CODESIGN_IDENTITY="Developer ID Application: ..." signs the bundle;
# see docs/macos.md for signing and notarization.
import os
import re
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files,collect_dynamic_libs

root = Path(SPECPATH)
assets = root / "src/lmmt/ui/assets"
version = re.search(r'^version\s*=\s*"([^"]+)"',(root/"pyproject.toml").read_text(),re.M).group(1)
short_version = ".".join(re.findall(r"\d+",version)[:3])
a = Analysis(
    [str(root / "packaging/launch_lmpt.py")], pathex=[str(root / "src")],
    binaries=collect_dynamic_libs("pypdfium2_raw"),
    datas=collect_data_files("pypdfium2")+collect_data_files("pypdfium2_raw")+
          [(str(p),"lmmt/ui/assets") for p in assets.glob("icon-*.png")]+
          [(str(root / "src/lmmt/ui/icons"),"lmmt/ui/icons")],
    hiddenimports=[],
    hookspath=[],hooksconfig={},runtime_hooks=[],
    excludes=["tkinter","_tkinter","numpy","pytest","IPython","pypdfium2.__main__",
              "PySide6.QtQml","PySide6.QtQuick","PySide6.QtWebEngineCore",
              "PySide6.QtWebEngineWidgets","PySide6.QtMultimedia",
              "pythoncom","pywintypes","win32com"],
    noarchive=False,optimize=0,
)
pyz = PYZ(a.pure)
identity = os.environ.get("LMPT_CODESIGN_IDENTITY") or None
exe = EXE(pyz,a.scripts,[],exclude_binaries=True,name="LMPT",debug=False,
          bootloader_ignore_signals=False,strip=False,upx=False,console=False,
          argv_emulation=False,target_arch=None,codesign_identity=identity,
          entitlements_file=str(root/"packaging/macos/entitlements.plist"))
collect = COLLECT(exe,a.binaries,a.datas,name="LMPT",strip=False,upx=False)
app = BUNDLE(
    collect, name="LMPT!.app", icon=str(assets/"app.icns"),
    bundle_identifier="io.github.mhm1g11.lmpt", version=short_version,
    info_plist={
        "CFBundleName": "LMPT!",
        "CFBundleDisplayName": "Let Me PDF This!",
        "CFBundleShortVersionString": short_version,
        "CFBundleVersion": short_version,
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "Let Me PDF This! (LMPT!)",
        "LSApplicationCategoryType": "public.app-category.productivity",
        # Shown once by macOS before LMPT! converts a file with Microsoft Office.
        "NSAppleEventsUsageDescription":
            "LMPT! asks Word, Excel or PowerPoint to save your document as a PDF.",
        # Offered under "Open With"; "Alternate" never takes over the default viewer.
        "CFBundleDocumentTypes": [
            {"CFBundleTypeName": "PDF document", "CFBundleTypeRole": "Editor",
             "LSHandlerRank": "Alternate", "LSItemContentTypes": ["com.adobe.pdf"]},
            {"CFBundleTypeName": "Image", "CFBundleTypeRole": "Editor",
             "LSHandlerRank": "Alternate",
             "LSItemContentTypes": ["public.jpeg", "public.png", "public.tiff", "com.microsoft.bmp"]},
        ],
    },
)
