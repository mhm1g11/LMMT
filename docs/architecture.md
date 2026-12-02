# LMMT 2.0 architecture

The existing LMMT!.py application and packaging remain unchanged. The new src/lmmt
package is an independent foundation, with no executable v2 GUI entry point.

## Boundaries

| Component | Responsibility |
| --- | --- |
| ui | Future PySide6 views/controller; submit state changes, schedule workers |
| document | Immutable Document, Page, SourceReference and Annotation records |
| conversion | Reused Office COM / LibreOffice fallback and Pillow conversion |
| rendering | Renderer protocol; future pypdfium2 rasterization to Pillow images |
| editing | Model edits now; future pypdf operations on working copies |
| export | Exporter protocol; future pypdf assembly to a separate destination |
| history | Immutable document snapshots for undo/redo |

Dependency direction is UI/services -> document. The document package uses only
the standard library. Importing it never loads Qt, Office, Pillow or a PDF engine.
Renderer and exporter are contracts, not implementations.

## State and identity

Document.pages is the authoritative output order. UUID strings identify documents,
sources, pages and annotations; source page indices are zero-based. Reordering,
rotation and annotation changes preserve page IDs. Rotation is an additional
clockwise multiple of 90 degrees, normalized to 0/90/180/270, relative to the source
PDF's intrinsic orientation. Repeated references to a source page get distinct
page IDs. Source IDs must exist and IDs are unique within their owning collection.

SourceReference stores an absolute original path and the read-only PDF representation.
The model records references only: it neither opens files nor verifies page counts.
The future import service must validate existence, PDF readability and page bounds.
Office/image inputs convert into a session workspace; PDF inputs may be referenced
directly. The session owner must retain converted files as long as any history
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

Future export must also reject original and representation paths (including aliases),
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
