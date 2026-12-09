# Repository guidance

- Preserve LMMT!.py, its assets and existing launch behavior.
- Put v2 code under src/lmmt. UI uses PySide6; rendering uses pypdfium2;
  PDF manipulation uses pypdf; image operations use Pillow.
- Keep the document model independent of GUI and PDF libraries.
- Treat original inputs and converted PDF representations as read-only.
  Changes belong to immutable document snapshots; export writes a separate file.
- Preserve IDs through edits, serialization and undo/redo.
- Reuse conversion code; do not introduce a second divergent Office workflow.
- The v2 GUI supports organisation plus text/image/signature overlays, highlights and freehand ink. No redaction.
- Run: python -m unittest discover -s tests -v (with src on PYTHONPATH).
- Use focused tests for state invariants. Never require Office or a GUI in model tests.

- Use vendored monochrome Lucide SVGs for UI icons and preserve their license.
- Keep text/image/signature insertion immediate and centred; markup uses drag gestures. Scope Delete by focus.
- Highlight and Free draw use PDF-coordinate gestures and native vector annotation export.
- Printing and compression consume an exported document snapshot, including all edits.
- Compression must preserve text/vector content and masks; never rasterize pages.
- Guard every save against source/working paths and aliases; write atomically.
  Exception: Save may atomically replace the one opened PDF (MainWindow.home_path,
  passed as replaceable); working copies are never replaceable. Save As moves home.
- Keep continuous-page canvases bounded to the viewport and a small prefetch margin.

- Public v2 branding is Let Me PDF This! (LMPT!). Keep the internal lmmt package,
  distribution name and python -m lmmt launch command unchanged.
- Keep LMMT!.spec, logo.png and logo.ico with the untouched legacy app.
- V2 branding assets belong in src/lmmt/ui/assets; regenerate sizes with
  tools/build_brand_assets.py. Package v2 with LMPT!.spec (Windows) and
  LMPT-macOS.spec via tools/build_macos_app.py (macOS; keep build output out of iCloud).
- Preserve read access to existing LMMT signature libraries; new saves use LMPT.

- Sampled theme accent is #075965; never recolour document annotations as theme.
  Chrome colours go through ui.theme (light values with dark counterparts).
- Capture insertion geometry before modal dialogs; require finite positive boxes.
- Keep the empty workspace font-free and defer PDF/image/COM engines until needed.
- Passwords are never stored in Document, history or logs. Page numbers and watermark
  live in Document; one painter serves preview, thumbnails and export.
- Windows releases must bundle pywin32; retain per-engine import error details.
- The folder build wrapped by the Inno Setup installer (packaging/windows/LMPT.iss,
  tools/build_windows_installer.py) is the Windows release default; one-file
  (LMPT_BUILD_MODE=onefile) stays a portable option. Never change the installer
  AppId. Opt-in JSON probes are for startup benchmarks and packaged import checks;
  close/clean after each probe.
