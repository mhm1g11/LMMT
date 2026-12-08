# Let Me PDF This! (LMPT!) development roadmap

Implemented on v2-development:

1. Modular package, immutable document/page models, stable IDs, JSON persistence
   contracts and snapshot history; legacy launch and conversion logic preserved.
2. Asynchronous import with session-owned copies, Office/image conversion, per-file
   errors, PDFium rendering and lazy thumbnails.
3. Source/page organisation, multi-selection, drag/drop, blanks, duplicate/delete,
   rotation, extraction, undo/redo and protected atomic PDF assembly.
4. Interactive text, images and reusable signatures in PDF coordinates; contextual
   styling and vector overlay export with crop/rotation regression fixtures.
5. Compact Lucide icon rail, collapsible imports, immediate centred insertion,
   Helvetica/Arial styling and focus-sensitive keyboard commands.
6. Actual PDF text highlighting, scanned-page rectangles and smooth freehand ink;
   colour/opacity/width controls and native vector annotation export.
7. Continuous lazy page scrolling with thumbnail synchronisation, aligned workspace,
   explicit operation activity, native printing and four compression presets with
   size review. High-DPI, rendered output and source-protection tests included.

8. LMPT! public branding, transparent logo/PNG/ICO assets, application/taskbar icons
   and separate Windows packaging; internal `lmmt` imports and legacy app preserved.
   Windows now ships as the faster-starting folder build inside a per-user Inno
   Setup installer, which CI builds, installs, starts and uninstalls on every run.
9. Manual-test refinements: accent colour, compact toolbar, text-insertion fix,
   Word/Excel import in the packaged app, detailed import errors and deferred
   engine loading.
10. Saved signatures: draw or import a signature once, then pick, rename or delete
    it later. Stored per user (Windows %LOCALAPPDATA%, macOS Application Support,
    Linux XDG data); older LMMT libraries are still read and never changed.

11. Large documents and accessibility: bounded undo (200 steps), widgets limited to
    pages near the viewport, in-place edits for thousands of pages, single-pass import,
    screen-reader names, F6 area cycling, zoom/page shortcuts and arrow-key nudging.

12. Open files from Finder/Explorer and the command line; document-wide page numbers
    and watermark with preview, undo and vector export; opening password-protected
    PDFs and saving AES-256 protected copies.
13. About box and update notice from GitHub Releases (no automatic installation).
14. Light and dark appearance, following the system by default.

Outstanding (not implemented):

- PowerPoint import verification, and macro disabling to match Word/Excel.
- Manual printer-driver, Office and cross-monitor DPI compatibility testing on
  supported Windows installations; broader real-world PDF fixtures.
- Outline/form/signed-document compatibility, advanced colour management and more
  image encodings for compression; placement-aware image DPI optimisation.
- Screen-reader testing with VoiceOver and Windows Narrator on real installations.
- Portable project save/open (deferred), richer typography and packaging/migration.
- OCR and advanced text-layout selection, editing imported native annotations.
- Page cropping and a published 2.0 release.
- macOS: Developer ID signing and notarization (needs an Apple Developer account),
  and Intel or universal builds. The Apple silicon
  `LMPT!.app` and `.dmg` are built in CI; see [macOS](macos.md).

Redaction is not implemented. Retire duplicated legacy conversion only after
explicit approval and compatibility validation.
