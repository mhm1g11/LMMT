# Development roadmap

1. Foundation (this milestone): package boundaries, reused conversion, immutable
   document state, stable IDs, JSON round trips, snapshot history and focused tests.
2. Import/workspace service: validate page counts and encrypted documents, own
   temporary files, cancellation and errors; integration tests for conversions.
3. Rendering: pypdfium2 adapter, Pillow thumbnails, bounded cache and worker lifetime;
   verify rotation and resource cleanup against fixture PDFs.
4. PySide6 shell: document/controller wiring, page list, previews, import and reorder.
   Keep the existing application usable throughout migration.
5. Export: pypdf assembly, source-path protection, atomic output, page order/rotation
   fixture tests and explicit unsupported-annotation errors.
6. Editing: define annotation coordinates/schema, then selection and editing commands;
   test exported appearance and undo/redo before exposing each feature.
7. Release: bounded history, project portability, performance, accessibility,
   packaging and migration. Retire duplicated legacy conversion only after approval.

The first browser milestone now implements basic import/workspace management,
PDFium rendering and a PySide6 shell (steps 2–4). Cancellation of active Office
automation, password entry, advanced caching and editing remain future work.


The organisation milestone implements source/page drag-and-drop, deletion,
duplication, rotation, blank insertion, snapshot undo/redo and pypdf save/extraction.
Content editing and annotation tools remain future work. The next export work is
compatibility validation for outlines, interactive forms and signed inputs, plus
large-document performance and bounded history.


The first editing milestone implements selectable text boxes, image/signature
placement, PDF-coordinate dragging/resizing, shared undo/redo, a local signature
library and vector overlay export. Coordinate and rendered-export tests cover crop
offsets and combined rotations. Highlighting, freehand drawing and redaction remain
unimplemented. Future editing work includes project save/open, richer typography,
library management and broader document compatibility fixtures.


The first usability redesign replaces the button grid with a permanent Lucide icon
rail, collapsible imports, compact centred thumbnails, immediate centred insertion
and selection-specific styling controls. High-DPI rendering and focus-sensitive
Delete have regression coverage. Highlight, drawing, printing and compressed save
are visible disabled placeholders rather than partially implemented actions.


Highlight and freehand ink are now implemented with contextual controls, real
PDF text selection, explicit scanned-page rectangles, PDF-coordinate gestures,
shared undo/redo and native vector annotation export. Future work includes OCR,
advanced text-layout selection, editing imported native annotations, printing,
compressed save and project persistence. Redaction remains unimplemented.
