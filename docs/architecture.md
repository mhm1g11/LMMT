# Let Me PDF This! (LMPT!) 2.0 architecture

The existing LMMT!.py application and packaging remain unchanged. The new src/lmmt
package includes the PySide6 document workspace launched with python -m lmmt.

## Boundaries

| Component | Responsibility |
| --- | --- |
| ui | PySide6 views/controller; submit state changes, schedule workers |
| document | Immutable Document, Page, SourceReference and Annotation records |
| conversion | Reused Office COM / LibreOffice fallback and Pillow conversion |
| rendering | PDFium rasterization, page geometry and text character boxes |
| editing | PDF-coordinate elements, geometry, paint and immutable edit commands |
| export | Exporter protocol and pypdf assembly to a separate destination |
| history | Immutable document snapshots for undo/redo |

Dependency direction is UI/services -> document. The document package uses only
the standard library. Importing it never loads Qt, Office, Pillow or a PDF engine.
The renderer has a PDFium adapter; export.pdf implements pypdf assembly.

## State and identity

Document.pages is the authoritative output order. UUID strings identify documents,
sources, pages and annotations; source page indices are zero-based. Reordering,
rotation and annotation changes preserve page IDs. Rotation is an additional
clockwise multiple of 90 degrees, normalized to 0/90/180/270, relative to the source
PDF's intrinsic orientation. Repeated references to a source page get distinct
page IDs. Source IDs must exist and IDs are unique within their owning collection.

SourceReference stores an absolute original path and the read-only PDF representation.
The model records references only: it neither opens files nor verifies page counts.
The workspace import service validates existence, PDF readability and page counts.
Office/image inputs convert into a session workspace; PDF inputs are copied into the session workspace. The session owner retains converted files as long as any history
snapshot references them and clean the workspace on close.

Annotation payloads are immutable JSON text. editing.elements defines schema version 1
for added text, images and signatures; unknown schemas are rejected on export.
to_dict/from_dict support schema version 1 and preserve IDs through JSON round trips.
Paths are machine-specific; portable project bundles and migrations are future work.

History stores snapshots. A new edit after undo clears redo; no-op edits do not.
History is single-owner and keeps at most 200 undo steps (lmmt.history.DEFAULT_LIMIT);
the window drops view state for released snapshots; workers should return results to the
controller rather than mutate shared state.

## Source protection and conversion

conversion.legacy started as an extraction of the existing conversion functions and
extension sets, without Tk or PDF merging. The legacy script is deliberately left
unchanged to preserve its standalone deployment. This transitional duplication is
documented: the v2 extraction now has unattended Office-import hardening; the
legacy script stays unchanged at the user's explicit request. The public conversion adapter rejects an existing destination and any
source/destination alias; callers must supply a fresh workspace path.

Export rejects original and representation paths (including aliases), and must
write a temporary destination then replace atomically, and fail explicitly for
unsupported annotation types. Rendering workers should own/close PDFium handles and
cache by source/page/rotation/scale/element payloads, not by current list index. Cancellation, encrypted
PDF handling, cache policy and thread/process boundaries remain future work.

## Large documents

The continuous view computes page positions arithmetically and keeps placeholder
widgets and canvases only for pages near the viewport, so widget count does not grow
with page count. Edits that keep page order update thumbnail rows in place, and
page-ID lookups use tables rebuilt only when the immutable page tuple changes.
Import reads page sizes in the same pypdf pass that validates the PDF.
tools/benchmark_large_document.py measures import, edit, undo and scroll times.

## Development

Install with python -m pip install -e . (or -e ".[office]" on Windows).
Run the test suite with python -m unittest discover -s tests -v.
Office conversion additionally requires installed Microsoft Office or LibreOffice.
The document-model tests (tests/test_document.py) need only the standard library
with src on PYTHONPATH.

## First browser milestone

Run python -m lmmt. ui.window owns a Document and a conversion.Workspace.
A single-worker import pool processes queued files in submitted order, reports each
failure independently, and appends successful imports to the model on the UI thread.
PDFs are copied as well, keeping the session independent of subsequent input changes.
The workspace validates PDF page counts with pypdf and removes partial outputs on failure.

A separate single-worker render pool uses rendering.pdfium. A process-wide lock
serializes PDFium calls, and all document/page/bitmap handles close explicitly.
Workers return detached QImages; only the UI thread creates QPixmaps. Selected
preview requests supersede stale results. A timer requests visible thumbnails
with a small prefetch margin; offscreen icons are evicted. Only one render is
outstanding, limiting stale work during rapid selection/scroll changes.
Fit renders follow viewport size; explicit zoom uses 72 DPI and caps the longest
edge at 4096 pixels to bound memory. This cap can limit zoom on very large pages.

Closing disables the interface and cancels queued imports. The event loop remains
alive until both worker pools are idle, then removes the workspace. Active Office
calls cannot be interrupted safely. Password-protected PDFs requiring a password
are reported as individual import failures. Office integration still depends on
external software and needs manual validation on supported Office installations.


## Organisation and export

document.organisation contains pure commands for page moves, deletion, duplication,
rotation, source moves/removal and blank insertion. Positions refer to insertion
boundaries before removing moved items. Multi-page moves use current document order.
Source moves update the source order, gather only the moved sources' pages in current
internal order, and insert before the next remaining source with pages. Other pages
keep their relative order; an unchanged source order is a no-op.

The UI routes these commands and completed imports through History. Snapshot view
state records selected/current page IDs. List synchronization reuses thumbnail items
by stable ID, restores selection/current page where possible and retains zoom.
A bounded 128-entry content-keyed icon cache (source ID, source index, rotation, elements)
reuses images for duplicates, moves, scrolling and undo. Render tokens include
rotation so stale results cannot overwrite a rotated page's image. List drag/drop
is handled explicitly without allowing Qt to mutate widget order independently.

Blank pages reference one generated A4 PDF retained by Workspace for the session.
All organisation edits are metadata changes; PDF inputs remain untouched.
Removed working files stay until session close because history can reference them.

Save/extraction captures a Document snapshot and runs export.pdf in a separate
single-worker pool. It clones PDF pages in current order and adds model rotation
to intrinsic PDF rotation. Content streams and image encodings are preserved;
there is no rasterization or quality reduction. Page-level source annotations are
copied by pypdf. Added text/image/signature elements use the overlay export contract
below; unknown element kinds or versions fail explicitly. Document-level outlines,
signatures and interactive form behavior are not an export compatibility guarantee.

Export protects both the snapshot source paths and all session-known original and
working paths, including aliases and removed sources. A temporary file beside the
destination is atomically replaced only after successful assembly. Export failure
leaves the destination intact and removes the partial file. Close waits for export
workers too, before cleaning session files. Export writes do not enter undo history.


## Editing coordinate and rendering contract

editing.geometry.PageGeometry uses the intersection of CropBox and MediaBox as
reported by PDFium. It combines source /Rotate with the model's additional rotation.
Its explicit forward/inverse transforms map unrotated PDF user-space (x right, y up)
to the rotated visible crop (origin top-left, x right, y down). Zoom is a separate
view transform; no screen pixels are persisted.

Each Annotation has a stable element ID and belongs to a Page's annotation tuple.
Schema version 1 stores x/y as the element's local top-left anchor in unrotated PDF
user space, width/height in the same units, and angle counterclockwise in PDF axes.
Local content axes are right/down before angle is applied. New element angle equals
the effective page rotation so placement is upright in the current view. This anchor
contract also handles nonzero/negative crop origins. Page rotation does not rewrite
element coordinates. Text adds text/font/size/color/align; images and signatures add
a base64-encoded lossless RGBA PNG. There are no mutable image-file dependencies in
snapshots or JSON round trips. Existing source annotation dictionaries stay separate.

ui.canvas keeps the base raster as a background and transforms selectable scene
items from PDF coordinates over it. Dragging/resizing commits only on release;
text properties commit on dialog acceptance. Annotation changes refresh scene items
without rerendering the PDF background. Thumbnail keys include elements and discard
stale worker results; thumbnails use editing.composite with the shared painter.

editing.painting lays out text in 64 subunits per PDF unit using pixel-size fonts,
then scales back. This prevents screen/printer DPI from changing font metrics,
line breaks or alignment. The same painter is used by scene items, thumbnails and
the PDF overlay. Text boxes clip to their dimensions; image resizing is proportional.

export.overlay uses Qt QPdfWriter to produce a vector text/image PDF for the unrotated
visible crop and pypdf to translate it into the original PDF coordinate space. Source
content remains vector/original encoded image data. Original and model page rotations
are preserved. Alpha images are embedded with soft masks and lossless image rendering;
selection handles are UI-only. Font subsets are embedded; unavailable installed fonts
can fall back. Overlay generation requires a live QGuiApplication and uses isolated
Qt painting/layout objects in the export worker. Pages without edits retain the
existing pypdf-only export path.

SignatureStore persists normalized PNG snapshots separately from session workspace
files; see docs/editing.md for the platform location. Imported image/signature paths
are also registered for export overwrite protection. Highlight and ink support is described below. Redaction and editing of original
PDF text/content remain unimplemented.


## Usability redesign

The main splitter retains its document/controller wiring. A fixed 44-logical-pixel
QToolBar outside the splitter stays visible when the source panel is hidden.
Its Import action toggles that panel; DropZone handles file selection and URL drops.
Source rows use middle elision and full-path tooltips. ThumbnailDelegate centres an
aspect-preserving preview above its page number in compact rows; the pane has
130/150 minimum/maximum logical widths and no horizontal scrollbar. Delete shortcuts
remain scoped to the source/thumbnail widgets; the preview handles element deletion.

Insertion tools run their picker/dialog, calculate the centre of the intersection
between the visible scroll viewport and rendered page, transform it to PDF space,
and create an upright element using centred_anchor. They fit the initial element
within that visible rectangle, select it, focus the preview and return to selection.
No placement-click mode is used by the interface. ContextToolbar listens to scene
selection and commits properties via the existing immutable editing commands.
Image rotation uses rotated_about_center to keep the visual centre fixed.

Optional version-1 payload fields bold/italic (default false) and opacity (default 1)
are backwards compatible with existing elements. Their types/ranges are validated.
The shared painter applies them in interactive rendering, thumbnails and export.
Context controls refresh only when selection/payload changes and use a fixed-height
row, avoiding fit-to-page jumps when selection changes. Highlight/drawing controls,
printing and compressed save are active.

ui.chrome provides Helvetica/Arial font fallback and a neutral shared stylesheet.
Lucide 0.468.0 SVGs and the full upstream license ship as package data. A QIconEngine
renders SVG bytes directly, avoiding platform plugin/path issues on UNC workspaces,
and renders at requested display scale. Preview raster jobs use physical pixel
dimensions; QImages carry their device-pixel ratio while canvas geometry remains in
logical units. DPR participates in preview/thumbnail cache keys and stale-result
validation, supporting moves between displays without changing model coordinates.


## Highlight and ink implementation

Markup uses the existing immutable Annotation tuple on persistent Page IDs.
Version-1 highlight payloads store a PDF-space anchor and local quad coordinates,
colour, opacity, selection mode and selected source text. Ink stores a PDF-space
anchor and local sampled points, colour, opacity and stroke_width. Geometry is
expressed in unrotated PDF user units, never viewport/device pixels. Validation
rejects invalid quad/point arrays, nonfinite coordinates and invalid stroke widths.

rendering.pdfium.source_text extracts detached character text/loose boxes under
the global PDFium lock in the preview worker. Its temporary page handle is set to
canonical rotation zero before extraction so source /Rotate cannot reverse the
reading order. No PDF is saved. A 16-page LRU cache retains only immutable Python
data, not handles. Canvas selection maps both pointer endpoints through PageGeometry
and selects a reading-order character range, merging neighbouring boxes on each
line. Scans require explicit Rectangle mode; no OCR or fabricated text is used.
The renderer now includes source PDF annotations when rasterising the base page.

ui.canvas owns transient gesture/draft state. Draft paths do not alter Document.
A completed drag emits one Annotation and is applied once through History.
Esc, page/tool changes and close cancel drafts. Native markup items have path-aware
hit regions, support selection/deletion/restyling and have no move/resize handles.
Active tool defaults are separate from document edits; selected-markup properties
use the usual editing command path. Widening ink rebases its local box while keeping
its absolute PDF points fixed.

Pure geometry helpers simplify final strokes with iterative RDP filtering in PDF
units, then produce midpoint-quadratic smoothing as cubic Bezier commands. Live
drafts skip simplification. The shared painter uses identical cubic geometry for
interactive items and thumbnails, round caps/joins for ink, and multiply blending
for highlights. Page/content overlays paint first and native markup second, matching
PDF annotation layering. Markup payloads participate in thumbnail cache keys.

export.markup writes native /Highlight (/QuadPoints) and /Ink (/InkList) dictionaries
using pypdf. Each has a stable /NM ID, print flag, colour and opacity, and an /AP /N
Form XObject containing only vector fill/stroke operators and ExtGState resources.
Ink appearances use exact cubic paths; InkList contains a sampled smooth fallback
for readers that regenerate appearances. Appearance coordinates and /Rect are
derived from unrotated PDF geometry, so /Rotate and CropBox apply naturally.
Native-only markup export does not require Qt painting. Duplicate output pages
receive independent /Annots arrays to prevent cross-page annotation leakage.

Regressions cover actual text ranges, reverse/multi-line selection, source-rotation
reading order, scanned-page rectangle mode, gesture cancellation, selection/deletion,
stroke restyling, snapshot/JSON persistence, native structure and rendered comparisons
on eight source/model rotation combinations with offset crops. Original vector
content and text remain intact. Redaction is not implemented.


## Continuous scrolling and output services

`ui.scrolling.DocumentScroll` lays out lightweight placeholders using cropped source
sizes and intrinsic rotations collected in the import worker. Model rotation and
zoom determine logical sizes. A visible-page calculation uses ordered vertical
positions; the page with the largest visible height drives thumbnail selection.
Thumbnail selection scrolls without feeding back into selection. Page IDs anchor
layout changes. Empty state uses a persistent canvas independent of released pages.

Only visible pages, a one-page prefetch margin and the active page retain canvases,
base rasters, scene items and text boxes. Offscreen canvases are released. Render
keys include page ID, zoom/fit box, rotation and DPR; stale jobs cannot replace a
newer page render. Annotation edits update retained scene items without rerendering
the background. The active `MainWindow.preview` aliases the current canvas so the
existing editing controller and contextual toolbar continue to operate on page IDs.
Pointer/focus activation selects the clicked page; gestures are cancelled on changes.
Wheel events propagate to the outer document scroll area. Raster requests remain
serialized and detached from Qt widgets. Logical dimensions remain separate from
physical high-DPI bitmap pixels.

The fixed vertical rail and three-pane splitter share one zero-margin central
layout. QMainWindow's status bar sits below that whole layout. An explicit activity
label accompanies the indeterminate progress bar; no percentage is presented as an
estimate. Idle activity widgets are hidden. Import messages retain per-file counts
and errors. Value sliders commit on release.

Print and compression first export an immutable snapshot into Workspace. Printing
uses `export.printing` and a QPrinter configured by the native QPrintDialog, with a
small preceding scaling dialog. A worker paints the prepared PDF's rotated/cropped
page appearances (including annotations), respects ranges/reverse order and centres
fit/actual/custom output in the chosen printable rectangle. Print rasters are up to
300 DPI with an 8192-pixel edge cap; saved PDF content never passes through this path.
Cleanup waits for the print worker on close. Physical driver behaviour needs manual
verification; tests render into Qt's PDF printer and cover native-dialog cancellation.

`export.compression` clones the assembled PDF with pypdf and operates on image
objects/content streams. Lossless recompresses eligible raw/Flate image bytes;
lossy presets downsample/re-encode eligible DeviceRGB/DeviceGray 8-bit images.
Images with masks, custom decoding/colour spaces and unsupported encodings are
preserved. Indirect image-object replacement keeps all resource references intact,
including nested Forms/annotation appearances. Inline images remain unchanged.
Content streams are Flate-compressed and duplicate/unreferenced objects removed.
Text, fonts, vector operators, annotation dictionaries/appearances, crops and
rotations remain intact. No page is rasterised. If optimisation grows the PDF,
the original assembled snapshot becomes the candidate instead.

`ui.output.CompressionDialog` runs one compression worker at a time, disables Save
until the current preset completes and displays both sizes and reduction before
opening the save dialog. Cancellation defers cleanup asynchronously until completion.
Prepared/candidate files live in Workspace. Final output uses `export.pdf.copy_pdf`,
sharing source/alias validation and atomic replacement with normal export. Export,
print and compression do not enter undo history. pypdf 7.2.x APIs (including its
image conversion/object storage internals) are covered by regression fixtures; the
package declares the supported major version range.


## Product identity and packaging

`lmmt.branding` owns the LMPT! public names, application metadata, multi-resolution
window icon and Windows taskbar identity. `python -m lmmt` configures this metadata
before showing MainWindow. The internal package, distribution name and command do
not change. PNG icons load from package bytes to support UNC paths, installed
wheels and frozen applications. `LMPT!.spec` packages the v2 entry point and assets,
with Windows version properties under `packaging/`. The legacy script, spec and
logo assets are untouched. See [branding](branding.md) for details.


## Startup and manual-test refinements

The launch module defers Qt/UI imports until main. Empty-workspace construction
avoids PDFium, pypdf, Pillow and COM imports; the workspace/export adapters load
engines in their actual operations. Font family enumeration and text controls defer
to first selection. SVG icons share a bounded cache. Context controls use ValueSlider
and commit once on release; text placement is captured before a modal event loop.
EmptyWorkspace paints a DPI-aware, low-opacity logo outside the page canvas stack.

The release spec uses targeted PDFium data/binary collection and explicit COM
modules, with a build-time Office dependency check. The folder build is the
release default and ships inside an Inno Setup installer; one-file remains an option. Opt-in diagnostics measure first paint or
exercise the real asynchronous import queue and assembled export in a frozen app.
See [usability refinements](usability.md) and [benchmarks](startup-benchmarks.md).
