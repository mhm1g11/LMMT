# LMMT 2.0 architecture

The existing LMMT!.py application and packaging remain unchanged. The new src/lmmt
package includes the read-only PySide6 browser launched with python -m lmmt.

## Boundaries

| Component | Responsibility |
| --- | --- |
| ui | PySide6 views/controller; submit state changes, schedule workers |
| document | Immutable Document, Page, SourceReference and Annotation records |
| conversion | Reused Office COM / LibreOffice fallback and Pillow conversion |
| rendering | Renderer protocol; future pypdfium2 rasterization to Pillow images |
| editing | Model edits now; future pypdf operations on working copies |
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
Office/image inputs convert into a session workspace; PDF inputs may be referenced
directly. The session owner retains converted files as long as any history
snapshot references them and clean the workspace on close.

Annotation payloads are immutable JSON text, intentionally opaque pending a defined
coordinate/schema contract. Annotation tools and PDF annotation output are deferred.
to_dict/from_dict support schema version 1 and preserve IDs through JSON round trips.
Paths are machine-specific; portable project bundles and migrations are future work.

History stores snapshots. A new edit after undo clears redo; no-op edits do not.
History is single-owner and unbounded for now; workers should return results to the
controller rather than mutate shared state.

## Source protection and conversion

conversion.legacy is a verbatim extraction of the existing conversion functions and
extension sets, without Tk or PDF merging. The legacy script is deliberately left
unchanged to preserve its standalone deployment. This transitional duplication is
documented: conversion fixes must be mirrored until legacy migration is explicitly
authorized. The public conversion adapter rejects an existing destination and any
source/destination alias; callers must supply a fresh workspace path.

Export rejects original and representation paths (including aliases), and must
write a temporary destination then replace atomically, and fail explicitly for
unsupported annotation types. Rendering workers should own/close PDFium handles and
cache by source/page/rotation/scale, not by current list index. Cancellation, encrypted
PDF handling, cache policy and thread/process boundaries remain future work.

## Development

Install with python -m pip install -e . (or -e ".[office]" on Windows).
Run model tests with src on PYTHONPATH:
python -m unittest discover -s tests -v
Office conversion additionally requires installed Microsoft Office or LibreOffice.
No dependency installation or GUI launch is needed for the model tests.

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
A bounded 128-entry content-keyed icon cache (source ID, source index, rotation)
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
copied by pypdf. No new annotation tools are provided, and nonempty model annotation
payloads fail explicitly until their export contract exists. Document-level outlines,
signatures and interactive form behavior are not an export compatibility guarantee.

Export protects both the snapshot source paths and all session-known original and
working paths, including aliases and removed sources. A temporary file beside the
destination is atomically replaced only after successful assembly. Export failure
leaves the destination intact and removes the partial file. Close waits for export
workers too, before cleaning session files. Export writes do not enter undo history.
