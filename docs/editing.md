# Interactive text, images and signatures

Launch with python -m lmmt. Select a page, then use the compact tools below the
source list. These tools add new elements; existing PDF text and graphics remain
part of the source page.

- **Select**: click an added element, drag it to move, or drag its blue lower-right
  handle to resize. Text boxes resize freely; images/signatures keep their aspect ratio.
- **Add text**: click on the visible page. Enter text and choose an installed font,
  point size, colour and alignment in the properties dialog. Double-click an existing
  text box to edit these properties. Text wraps inside the box and clips if its box
  is too short; enlarge the box to reveal additional lines.
- **Add signature**: import a PNG/JPG or choose a saved signature by its preview,
  then click on the page. Imported signatures are saved locally for future sessions.
- **Insert image**: choose PNG/JPG and click on the page. PNG transparency is retained.
  Image orientation metadata is applied on import.
- **Delete element**: remove the selected added element. Delete/Backspace does the
  same when the preview has focus. Delete in the source/thumbnail panes still removes
  sources/pages.
- **Undo / Redo**: use the buttons or Ctrl+Z / Ctrl+Shift+Z (also Ctrl+Y for redo).
  One drag or resize gesture is one history operation; cancelling text properties
  does not add a history entry.

Placing an element returns to Select. Newly placed elements are upright in the
current page view; subsequent page rotation rotates them with the page. Zoom and
fit-to-page do not alter saved positions, font sizes or element dimensions.
Elements remain attached to persistent page IDs through reordering. Duplicating
a page copies its elements; edits to the copy do not affect the original.

Save PDF and Extract include added elements. The base PDF is never rasterised.
Text is embedded as searchable PDF text with font subsets; images use lossless
embedding with transparency. Editing selection borders and handles are excluded.
Fonts are selected from the current computer; unavailable families may fall back
to another installed font.

Signatures are stored as lossless PNG files in %LOCALAPPDATA%/LMMT/signatures on
Windows, or ~/LMMT/signatures when LOCALAPPDATA is absent. Identical images share
one stored file. The library persists after the temporary document workspace closes;
remove unwanted library PNG files locally. Each placed element contains its own
image snapshot, so modifying or removing its imported image/library file does not
change elements already in the document.

The document JSON representation preserves all element data, but the application
does not yet have a project save/open interface. Save PDF embeds elements into page
content; reimporting that PDF treats them as source content, rather than editable
LMMT elements. Highlighting, drawing and redaction are not implemented.
