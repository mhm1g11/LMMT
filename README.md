# Let Me PDF This! (LMPT!)
A compact PDF workspace for importing, organising, editing and exporting documents.

The v2 application is branded **Let Me PDF This! (LMPT!)**. Its internal package
remains `lmmt`, and its launch command remains `python -m lmmt`. The legacy
`LMMT!.py` application, packaging and logo files remain unchanged.

<img src="src/lmmt/ui/assets/logo.png" alt="LMPT! application logo" width="160">
See [architecture](docs/architecture.md) and [roadmap](docs/roadmap.md).
Install development dependencies with python -m pip install -e ".[office]" on Windows.
Run tests with src on PYTHONPATH: python -m unittest discover -s tests -v.

## Launch LMPT! 2.0

Use Python 3.10+ and install the package from this directory:

    python -m pip install -e .
    python -m lmmt

On Windows, install optional Microsoft Office automation support with
python -m pip install -e ".[office]". Office documents require Microsoft Office
or LibreOffice installed. The original LMMT!.py application still launches as before.

Click the Import icon to show or hide the source panel. Drop files onto its
centred drop zone, click the zone to choose files, or use Ctrl+O. Select a page in the middle
pane; use the preview dropdown for fit-to-page or zoom. Drag the pane dividers to resize.
Failed files remain in the source list; hover over them for the individual error.
Import progress reports completed files; an active conversion uses an indeterminate bar.
The permanent left icon rail contains import, editing, history and save actions.
Organisation and export controls are described below. See [editing tools](docs/editing.md) for text, images and signatures.

All inputs, including PDFs, are copied/converted into a session temporary directory.
Close waits for active conversion/rendering before cleanup; queued imports are cancelled.
An Office conversion already in progress must finish before the application exits.

Run tests (GUI tests use Qt's offscreen platform):

    python -m unittest discover -s tests -v


## Organise and save

Drag source files to move their remaining pages as a group. Drag thumbnails to
reorder pages; Ctrl-click or Shift-click selects multiple pages. Source rows show
the original file type and the current number of pages, including duplicates.
Selecting source files selects their pages; page selection highlights its sources.

Right-click a source to remove it and its pages. Right-click thumbnails for page
commands. Duplicates appear after each selected page. Blank A4 pages insert after
the current page (or at the end if no page is current). Blank pages share a generated
session source, shown as Blank pages in the source list.

| Shortcut | Action |
| --- | --- |
| Delete | Remove selected sources or pages in the focused pane |
| Ctrl+D | Duplicate selected pages |
| Ctrl+R / Ctrl+Shift+R | Rotate selected pages clockwise / counterclockwise |
| Ctrl+Shift+B | Insert a blank page (thumbnail pane) |
| Ctrl+E | Extract selected pages (thumbnail pane) |
| Ctrl+Z | Undo |
| Ctrl+Shift+Z or Ctrl+Y | Redo |
| Ctrl+S | Save PDF |

Save PDF is also available on the left icon rail. Extraction uses current document
order, regardless of selection click order. Save and extraction write new PDFs
using original PDF page content and rotations, without rendering or recompressing
page images. Output replaces an existing destination only after a successful write.
Original and session source PDFs cannot be overwritten, including removed sources
still retained for undo. Export does not change organisation history.

Undo/redo covers imports and all organisation operations. Page IDs, annotations
already stored in the model, selection and zoom survive moves and history changes;
duplicating a page assigns a new page ID and copies its stored annotation data.
Text, image, signature, highlight and ink elements are supported; export rejects unknown element
schemas rather than discarding them. Temporary files remain available until close so undo can restore
removed pages.


## Add text, images and signatures

Use the left icon rail to add text, images or signatures. Confirmation immediately
inserts and selects the element at the centre of the visible page area. Drag to
reposition or use the lower-right handle to resize. The contextual bar above the
preview edits text style or image opacity/rotation. Double-click text to edit its
content. Images and signatures resize proportionally and preserve transparency.
Undo/redo includes all edits. Highlight and Free draw provide PDF-coordinate gestures and contextual settings.
Print and Save compressed are available on the icon rail; see below.

See [editing tools and signature storage](docs/editing.md) for details.


## Highlight and draw

Click Highlight and drag over selectable PDF text, or choose Rectangle in the
contextual bar for scans and images. Click Free draw to create smooth strokes.
Both tools provide colour and opacity; drawing also provides stroke width.

Click the active tool again or press Esc to select existing markup. Use contextual
controls to restyle it, or Delete/the trash icon to remove it. Each completed drag
is one undo operation. Save and Extract preserve highlights and ink as native
vector PDF annotations. See [editing guide](docs/editing.md) for details.


## Scroll, print and compress

Launch the current interface with `python -m lmmt` after `python -m pip install -e .`
(or `-e ".[office]"` for Windows Office support). The legacy `LMMT!.py` entry point
is preserved.

Scroll vertically through the complete document in the right pane. The most visible
page selects its thumbnail; clicking a thumbnail scrolls to that page. Background
rendering retains interactive canvases only near the viewport. Fit page and explicit
zoom apply across the document; edits remain attached to their page IDs.

Import progress is labelled **Importing** and the status text identifies the file and
queue position. **Exporting**, **Compressing** and **Printing** have their own activity
labels. The activity bar is hidden when idle; it represents activity rather than an
estimated percentage of work.

**Print** (`Ctrl+P`) offers Fit page, Actual size or Custom scaling, followed by the
native system print dialog for printer, page range, paper size and orientation.
The job includes all edits and annotations. Printing uses PDFium page appearances
at up to 300 DPI (8192-pixel edge limit), centred within the selected printable area.
Actual size/custom scaling may clip content outside that area. Physical printer
output depends on the selected driver; automated checks use Qt's PDF print device.
This print-device rendering does not affect saved PDFs.

**Save compressed** assembles the current edited PDF, then offers:

| Preset | Image handling |
| --- | --- |
| Lossless | Preserve pixels; optimise streams and duplicate objects |
| Light | Up to 3200 pixels on the long edge; JPEG quality 90 |
| Balanced | Up to 2200 pixels; JPEG quality 80 |
| Maximum | Up to 1400 pixels; JPEG quality 65 |

Lossy presets optimise ordinary RGB/greyscale images larger than 512 pixels only
when their new encoding is smaller. Transparency/masks, unusual colour spaces,
inline images and unsupported encodings remain intact. All presets compress page
streams and remove duplicate/unreferenced objects. Searchable text, vector graphics
and annotations remain PDF objects; complete pages are never rasterised.

Review **Current PDF**, **Compressed PDF** and **Reduction** before choosing Save.
Current PDF means the assembled edited document, not the sum of input file sizes.
Already optimised PDFs may show 0% reduction; a larger result is never offered.
Save writes a separate destination atomically. Original files, session PDFs and
source aliases remain protected. Temporary print/compression files are removed after
use or when the session closes; closing a compression dialog waits asynchronously
for its active worker before cleanup.

The shared Helvetica/Arial interface uses compact controls, opacity sliders, thin
scrollbars and neutral rounded surfaces. The rail and three document panes share
one workspace; the status bar sits underneath all four sections. High-DPI tests
exercise scrolling, coordinates, editing and export at 200% display scaling.


## Branding and Windows packaging

The supplied `logo_lmpt.png` is retained as the original artwork. The transparent
master and all release PNG/ICO assets are in `src/lmmt/ui/assets`; the window,
taskbar and Windows executable use these assets. PNG sizes cover 16 through 512
pixels, plus a 1024-pixel logo; the ICO contains 16, 24, 32, 48, 64, 128 and 256-pixel
images with alpha transparency. Rebuild derived assets with:

```powershell
python tools/build_brand_assets.py
```

Install build tools and package v2 on Windows:

```powershell
python -m pip install -e ".[build,office]"
python -m build --wheel --no-isolation
python -m PyInstaller --clean --noconfirm "LMPT!.spec"
```

The executable is `dist/LMPT!.exe`; its display name, file properties and icon use
the LMPT! branding. The wheel retains the distribution/import name `lmmt` and ships
the same branding assets. `LMMT!.spec` continues to package the unchanged legacy app.
See [branding and packaging](docs/branding.md) for asset provenance and storage
compatibility.


## Manual-test refinements and diagnostics

The interface uses the logo's petrol-green accent, a centred logo in the empty
workspace and a centred contextual toolbar with compact value sliders. Text defaults
to black; insertion remains valid across modal-dialog and scrolling changes.
Double-click failed imports for backend error details; unsupported formats are
identified separately. Windows builds require and bundle Office COM support.

See [refinements and diagnostic commands](docs/usability.md) and
[startup benchmark results](docs/startup-benchmarks.md) for profiling, build comparison
and packaged DOCX/XLSX verification. The portable single-file release remains
`dist/LMPT!.exe`.
