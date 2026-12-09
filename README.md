<p align="center">
  <img src="src/lmmt/ui/assets/logo.png" alt="LMPT! logo" width="200">
</p>

<h1 align="center">Let Me PDF This! (LMPT!)</h1>

**A lightweight, local desktop application for creating, organising, editing and compressing PDFs.**

LMPT! brings everyday PDF tools together in one workspace. Convert documents, rearrange pages, add signatures and annotations, and export a finished PDF without uploading your files or paying for a subscription.

> **Version status:** LMPT! 2.0 is under development (`2.0.0.dev0`) on the `v2-development` branch and has no published release yet. The original LMMT 1.0 is available as a standalone Windows executable on the [Releases page](https://github.com/mhm1g11/LMMT/releases).

## From LMMT! to LMPT!

The project began as **Let Me Merge This! (LMMT!)**, a small Python application for converting documents to PDF and merging them into a single file.

Version 2.0 expands that idea into a visual PDF workspace. The new name, **Let Me PDF This!**, reflects the broader range of tools. The original application remains available.

## Features in version 2.0

| Tool | What it does |
| --- | --- |
| Import and convert | Drag and drop PDFs, Word, Excel, PowerPoint and OpenDocument files, and JPEG, PNG, BMP or TIFF images. |
| Organise | Reorder source files and pages; rotate, duplicate, delete and extract pages; insert blank pages. |
| View | Browse page thumbnails and scroll through the document with adjustable zoom. |
| Add text | Insert editable text boxes with formatting and colour controls. |
| Fill in forms | Type into fillable PDF fields, tick boxes, pick radio buttons and drop-down entries; the saved PDF stays fillable. Add your own text, tick-box and drop-down fields to any PDF. |
| Insert images | Place and resize PNG or JPEG images on any page. |
| Sign | Insert signature images and reuse them from a local library. |
| Highlight | Highlight selectable PDF text, or mark rectangular areas on scanned pages. |
| Draw | Add freehand strokes with adjustable colour, opacity and width. |
| Undo and redo | Reverse or restore changes. |
| Page numbers and watermark | Number every page or stamp text such as DRAFT across it. |
| Passwords | Open protected PDFs and save AES-256 protected copies. |
| Light and dark mode | Follows your system, or choose under View > Appearance. |
| Open with | Open PDFs and images from Finder or Explorer. |
| Print | Print the assembled document with its edits and annotations. |
| Save PDF | Export to a new PDF without rasterising pages. Reopened in LMPT!, your additions are editable again. |
| Unsaved work | Asks before closing with unsaved changes and autosaves a recovery copy every two minutes. |
| Compress PDF | Choose one of four presets and review the size reduction before saving. |

Signature insertion is for visual signing. It is not a cryptographic digital signature or certificate validation.

### Not yet available

OCR, redaction, page cropping, editing existing PDF text, and saving and reopening a working project. See the [roadmap](docs/roadmap.md).

## One workspace

- **Source files:** import documents and arrange them. The panel can be collapsed.
- **Page thumbnails:** manage individual pages, whichever file they came from.
- **Document editor:** scroll through the assembled PDF and add text, images, signatures and annotations.

A vertical toolbar holds the main tools; a contextual toolbar shows the settings for the selected tool or element.

## Download and run

The latest published release is [LMMT 1.0](https://github.com/mhm1g11/LMMT/releases/tag/v1.0.0). To try LMPT! 2.0, run it from source (Python 3.10 or later). The commands below are for Windows:

```bash
git clone -b v2-development https://github.com/mhm1g11/LMMT.git
cd LMMT
python -m pip install -e ".[office]"
python -m lmmt
```

Converting Office documents uses the free [LibreOffice](https://www.libreoffice.org). On a Mac without it, LMPT! offers to download it once with one click; on Windows, Microsoft Office also works. PDFs and images need neither. The internal Python package keeps the original `lmmt` name.

## Build and test

```powershell
python -m pip install -e ".[build,office]"
python -m unittest discover -s tests -v
python -m PyInstaller --clean --noconfirm "LMPT!.spec"
python tools/build_windows_installer.py
```

Build from PowerShell or Command Prompt: from Git Bash, PyInstaller can bundle unrelated DLLs from Git's folder. PyInstaller produces the release folder app, `dist/LMPT/LMPT!.exe`. The second command needs [Inno Setup 6](https://jrsoftware.org/isinfo.php) and wraps that folder into `dist/installer/LMPT-Setup-<version>.exe`. The installer needs no administrator rights: it installs into `%LOCALAPPDATA%\Programs\LMPT`, adds a Start menu entry (and optionally a desktop icon) and registers an uninstaller. The folder app starts about nine times faster than the old single-file build; see the [startup benchmarks](docs/startup-benchmarks.md). A portable single-file `dist/LMPT!.exe` is still available with `$env:LMPT_BUILD_MODE = 'onefile'` before the PyInstaller command. Every CI run on GitHub builds, installs, starts and uninstalls the installer and keeps it as a downloadable artifact for 14 days. `LMMT!.py` and `LMMT!.spec` remain the unchanged 1.0 application and packaging.

## Privacy and document quality

PDF processing takes place on your computer. LMPT! needs no online account or cloud conversion service. The only network request it makes itself is the update check, which asks github.com for the latest release when the app starts; no document or personal data is sent, and you can turn it off under About LMPT!.

Original documents are never modified. Edits live in a working copy and are written to a separate PDF on export. Compression never rasterises pages, but lossy presets reduce image quality.

## Under the hood

| Component | Purpose |
| --- | --- |
| PySide6 (Qt) | Desktop interface and interactive editing |
| pypdf | PDF manipulation and export |
| pypdfium2 | PDF rendering and text extraction |
| Pillow | Image processing |
| cryptography | AES encryption for protected PDFs |
| Lucide | Interface icons |
| PyInstaller | Standalone Windows executable and macOS app |

## Documentation

- [User guide](docs/guide.md): workspace, shortcuts, printing and compression
- [Editing tools](docs/editing.md): text, images, signatures, highlighting and drawing
- [Refinements and diagnostics](docs/usability.md) and [startup benchmarks](docs/startup-benchmarks.md)
- [Architecture](docs/architecture.md), [branding and packaging](docs/branding.md) and [roadmap](docs/roadmap.md)
- [macOS app](docs/macos.md): building `LMPT!.app`, opening unsigned builds, signing and notarization
- [Manual testing checklist](docs/testing-2.0.md)

## Feedback

Found a bug or have an idea for a useful PDF tool? Open an [issue](https://github.com/mhm1g11/LMMT/issues). Please avoid attaching confidential documents to public bug reports.

---

Created by Mats Marquardt.
