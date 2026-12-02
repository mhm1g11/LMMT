# Interactive text, images and signatures

Launch with python -m lmmt. Select a page, then use the permanent vertical icon rail.
Hover over an icon for its action and shortcut. The Import icon toggles the source
panel; its centred drop zone accepts dropped files or opens file selection on click. These tools add new elements; existing PDF text and graphics remain
part of the source page.

- **Selection** is the default mode: click an added element, drag it to move, or
  drag its blue lower-right handle to resize. Text boxes resize freely;
  images/signatures keep their aspect ratio.
- **Add text**: enter text and confirm the properties dialog. The text box appears
  centred in the currently visible page area and is selected automatically.
  Double-click an existing text box to edit its content. Its contextual toolbar
  provides font, point size, colour, bold, italic and alignment. Text wraps inside
  the box and clips if its box is too short; enlarge the box to reveal more lines.
- **Add signature**: import a PNG/JPG or choose a saved signature preview, then
  confirm. It is inserted and selected immediately. Imported signatures are saved
  locally for future sessions.
- **Add image**: choose PNG/JPG and confirm to insert immediately. PNG transparency
  is retained, and image orientation metadata is applied on import. The contextual
  toolbar provides opacity, clockwise rotation about the element centre and deletion.
- **Delete element**: use the contextual trash icon to remove the selected added element. Delete/Backspace does the
  same when the preview has focus. Delete in the source/thumbnail panes removes
  sources/pages; in a text/spin control it edits that control instead.
- **Undo / Redo**: use the buttons or Ctrl+Z / Ctrl+Shift+Z (also Ctrl+Y for redo).
  One drag or resize gesture is one history operation; cancelling text properties
  does not add a history entry.

No additional placement click is needed. Confirmation returns to selection mode;
cancelling insertion does not change the document. Newly placed elements are upright in the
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


The left rail uses packaged monochrome Lucide SVGs with hover, pressed and active
states. Unavailable Highlight, Free draw, Print and Save compressed actions are
disabled. The thumbnail panel stays between 130 and 150 logical pixels, with centred
previews/page numbers; right-click for page organisation commands. Source names
truncate in the list and show their full paths on hover. The UI requests Helvetica
with Arial fallback. Vector icons and device-pixel-aware page rendering support
high-DPI displays without changing saved PDF coordinates.
