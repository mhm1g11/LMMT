# Let Me PDF This! (LMPT!)

**A lightweight, local desktop application for creating, organising, editing and compressing PDFs.**

LMPT! brings everyday PDF tools together in one workspace. Convert documents, rearrange pages, add signatures and annotations, and export a finished PDF without uploading your files or paying for a subscription.

> **Version status:** LMPT! 2.0 is under development. The original LMMT 1.0 is available as a standalone Windows executable on the [Releases page](https://github.com/mhm1g11/LMMT/releases).

## From LMMT! to LMPT!

The project began as **Let Me Merge This! (LMMT!)**, a small Python application for converting documents to PDF and merging them into a single file.

Version 2.0 expands that idea into a visual PDF workspace. The new name, **Let Me PDF This!**, reflects the broader range of tools. The original application remains available.

## Features in version 2.0

| Tool | What it does |
| --- | --- |
| Import and convert | Drag and drop PDFs, Word documents, Excel spreadsheets, PowerPoint presentations and images into the workspace. |
| Organise documents | Rearrange source files and their pages. |
| Organise pages | Reorder, rotate, duplicate, delete, extract and insert blank pages. |
| View PDFs | Browse page thumbnails and scroll through the document with adjustable zoom. |
| Add text | Insert editable text boxes with formatting and colour controls. |
| Insert images | Place and resize images on any page. |
| Sign | Insert handwritten signature images and reuse locally stored signatures. |
| Highlight | Highlight selectable PDF text or mark rectangular areas on scanned pages. |
| Draw | Add freehand annotations with adjustable colour, opacity and stroke width. |
| Undo and redo | Reverse or restore changes during editing. |
| Print | Print the assembled document with its edits and annotations. |
| Save PDF | Export the document while preserving its original content quality wherever possible. |
| Compress PDF | Reduce file size using adjustable compression presets while retaining searchable text and vector graphics. |

Signature insertion is intended for visual signing. It is not a cryptographic digital-signature or certificate-validation tool.

## One workspace

LMPT! uses three synchronised panes.

- **Source files:** Import documents and arrange them in the desired order. Collapse the panel to make more room for editing.
- **Page thumbnails:** Manage individual pages, regardless of which source file they came from.
- **Document editor:** Scroll through the assembled PDF, add text, images, signatures and annotations, and adjust their appearance.

A vertical toolbar provides access to the main tools. A contextual toolbar displays the settings relevant to the selected editing tool.

## Download and use

### Windows

The latest published release is [LMMT 1.0](https://github.com/mhm1g11/LMMT/releases/tag/v1.0.0).

LMPT! 2.0 is being developed as a portable Windows executable. Once released, users will be able to download and launch it without installing Python or the application itself.

Microsoft Office or LibreOffice is required to convert Office documents. Existing PDFs and supported images do not require Office.

### macOS

A macOS build is planned. It is not currently available.

## Privacy and document quality

PDF processing takes place locally on your computer. LMPT! does not require an online account or a cloud conversion service.

Original documents remain untouched. Reordering and editing take place in the working document, and the result is written to a separate PDF on export. Normal PDF export avoids rasterising entire pages. Compression can reduce image quality depending on the selected preset.

## Under the hood

LMPT! 2.0 is written in Python and builds on established libraries:

| Component | Purpose |
| --- | --- |
| PySide6 (Qt) | Desktop interface and interactive editing |
| pypdf | PDF manipulation and export |
| pypdfium2 | PDF rendering and text extraction |
| Pillow | Image processing |
| Lucide | Interface icons |
| PyInstaller | Standalone Windows executable |

The conversion engine uses Microsoft Office on Windows, with LibreOffice as a fallback.

## Development

The original application is maintained on `main`. Version 2.0 is being developed on `v2-development`.

Once the version 2.0 source is available on GitHub, it can be run from the project directory using:

```bash
python -m pip install -e .
python -m lmmt
```

The internal Python package retains the original `lmmt` name.

## Roadmap

The current focus is on stabilising version 2.0, improving Office conversion reliability and reducing startup time. Potential future additions include OCR, page cropping, redaction, password protection and a macOS release.

## Feedback

Found a bug or have an idea for a useful PDF tool? Open an [issue](https://github.com/mhm1g11/LMMT/issues). Please avoid attaching confidential documents to public bug reports.

---

Created by Mats Marquardt.
