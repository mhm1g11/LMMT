# Interactive text, images and signatures

Launch with python -m lmmt. Select a page, then use the permanent vertical icon rail.
Hover over an icon for its action and shortcut. The Import icon toggles the source
panel; its centred drop zone accepts dropped files or opens file selection on click. These tools add new elements; existing PDF text and graphics remain
part of the source page.

- **Selection** is the default mode: click an added element, drag it to move, or
  drag its lower-right handle to resize. Text boxes resize freely;
  images/signatures keep their aspect ratio.
- **Add text**: the text box appears centred in the currently visible page area and
  you type straight into it. Esc, Ctrl+Enter or clicking elsewhere finishes; Esc on
  a new box you have not typed in takes it away again. Double-click an existing text box to edit it
  in place. While typing, drag the box's frame to move it. Its contextual toolbar
  provides font, point size, colour, bold, italic and alignment. Text wraps inside
  the box, which grows to hold long text.
- **Add post-it note**: the same, on a soft yellow sticky note with rounded corners.
  Pages that carry notes show a yellow badge with the note count in the thumbnail
  pane. A note is saved as part of the page like any text box.
- **Search and page counter**: the page counter above the document shows the current
  page; type a number and press Enter to jump. Ctrl+F (Cmd+F on a Mac) opens search,
  which highlights every match in the PDF's own text; Enter goes to the next match.
- **Fill in forms**: PDFs with fillable fields show them in pale blue. Click a text
  field and type (Enter or clicking elsewhere confirms), click tick boxes and radio
  buttons, and pick drop-down entries. Every change can be undone. Saving writes the
  values into the PDF and keeps the fields fillable; the original file is unchanged.
  Flat (scanned or printed) forms have no fields: use Add text to type onto them,
  or add real fields to them.
- **Add form field**: places a fillable field in the middle of the visible page. Drag
  to move, drag the corner to resize, and choose Text, Multi-line text, Tick box or
  Drop-down (with comma-separated choices) and a name in the toolbar. The saved PDF has
  real form fields anyone can fill in. Reopened in LMPT!, added fields can be moved
  and changed again and keep their answers.
- **Edit fields** (top bar, shown on pages with form fields): switched on, every field,
  including the PDF's own, can be moved, resized, renamed, retyped or deleted;
  switched off, all of them are filled in. A PDF field takes LMPT!'s plain look once it
  is changed. Radio buttons and fields shown in more than one place can be filled but
  not moved. Adding a field switches editing on.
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

Signatures are stored as lossless PNG files in %LOCALAPPDATA%/LMPT/signatures on
Windows, or ~/LMPT/signatures when LOCALAPPDATA is absent. Existing signatures in
the former LMMT/signatures location remain available without moving or changing
those files. New signatures use LMPT/signatures; duplicate filenames prefer that
new location. Identical images share
one stored file. The library persists after the temporary document workspace closes;
remove unwanted library PNG files locally. Each placed element contains its own
image snapshot, so modifying or removing its imported image/library file does not
change elements already in the document.

The document JSON representation preserves all element data, but the application
does not yet have a project save/open interface. Save PDF embeds elements into page
content; reimporting that PDF treats them as source content, rather than editable
LMPT! elements. Highlighting and freehand drawing are described below. Redaction is not implemented.


The left rail uses packaged monochrome Lucide SVGs with hover, pressed and active
states. Print and Save compressed include all edits; see the README for output
options and compression presets. Highlight and Free draw are enabled
when a page preview is ready. The thumbnail panel stays between 130 and 150 logical pixels, with centred
previews/page numbers; right-click for page organisation commands. Source names
truncate in the list and show their full paths on hover. The UI requests Helvetica
with Arial fallback. Vector icons and device-pixel-aware page rendering support
high-DPI displays without changing saved PDF coordinates.


## Highlight PDF text or a rectangle

Click Highlight, then choose Text or Rectangle in the contextual bar. Colour and
opacity settings apply to new highlights. In Text mode, drag from the first desired
character to the last. Selection follows actual source-PDF character boxes and
reading order, including multi-line selections; it is not an image-colouring proxy.
Reverse-direction drags select the same range. Text extraction runs off the GUI
thread and is cached in memory.

Use Rectangle for scanned pages, images or any area without selectable PDF text.
Drag opposite corners of the desired region. Text mode does not silently substitute
a rectangle or perform OCR when no text is selectable. Highlights use translucent
multiply blending so the underlying text remains readable.

Highlight remains active for successive drags. Click the active icon again or press
Esc to return to selection mode. Click an added highlight to select it; use its
contextual colour/opacity controls to restyle it, or Delete/the trash icon to remove
it. A multi-line highlight is one selectable annotation and one undo operation.

## Draw freehand

Click Free draw and drag on the page. Choose colour, stroke width (in PDF units)
and opacity in the contextual bar. Lines have round caps/joins and are smoothed
with cubic curves derived from the sampled pointer path. Each completed stroke
is one annotation and one undo operation. A click makes a round dot.

Free draw remains active for additional strokes. Click the icon again or press
Esc to select an existing stroke. Its colour, width and opacity can then be edited
in the contextual bar; Delete or the trash icon removes it. Highlights and ink have
shape-aware selection without move/resize handles so text highlights keep their
alignment with the underlying content. Changing ink width retains every point's
PDF position and expands its bounds to avoid clipping.

Esc cancels an unfinished gesture. Switching tools/pages or closing also cancels
it. Ctrl+Z during a gesture cancels the draft without undoing a previously completed
operation. Zoom and display scaling do not change stored annotation coordinates.

## Vector annotation export

Save PDF and Extract write highlights as native PDF Highlight annotations
(QuadPoints) and freehand strokes as native Ink annotations (InkList), with colour,
opacity and vector appearance streams. Curves remain vector paths; the original
document is not rasterised. Source content/text remains searchable. PDF page
rotation/cropping and persistent page IDs keep the markup aligned through page
organisation and undo/redo.

Native markup appears above page content, including inserted text/images; the
preview uses the same layer order. Original PDF annotations remain part of the
source document. Added LMPT! markup retains its editable state in the document JSON
representation; the application still has no project save/open interface.
