# LMPT! 2.0 user guide

## Import

Click the Import icon to show or hide the source panel. Drop files onto its drop
zone, click the zone to choose files, or press Ctrl+O. Failed files stay in the
source list, marked **Failed** or **Unsupported format**; double-click one for the
full error. Closing the application cancels queued imports but waits for a running
conversion to finish.

All inputs, including PDFs, are copied or converted into a temporary session folder.

## Organise and save

Drag source files to move their pages as a group. Drag thumbnails to reorder pages;
Ctrl-click or Shift-click selects several. Right-click a source to remove it, or a
thumbnail for page commands. Duplicates appear after each selected page. Blank A4
pages are inserted after the current page.

| Shortcut | Action |
| --- | --- |
| Ctrl+O | Import files |
| Delete | Remove the selection in the focused pane |
| Ctrl+D | Duplicate selected pages |
| Ctrl+R / Ctrl+Shift+R | Rotate selected pages clockwise / counterclockwise |
| Ctrl+Shift+B | Insert a blank page (thumbnail pane) |
| Ctrl+E | Extract selected pages (thumbnail pane) |
| Ctrl+Z | Undo |
| Ctrl+Shift+Z or Ctrl+Y | Redo |
| Ctrl+S | Save PDF |
| Ctrl+P | Print |
| Ctrl++ / Ctrl+- / Ctrl+0 | Zoom in / zoom out / fit page |
| Ctrl+Page Down / Ctrl+Page Up | Next / previous page |
| F6 / Shift+F6 | Move between files, pages, document and tools |
| Arrow keys (Shift for 10 pt) | Move the selected text, image or signature by 1 pt |

On macOS, Ctrl in this table is the Command key. Undo keeps the last 200 steps;
older steps are dropped. Screen readers announce each page thumbnail with its
number, file, original page, rotation and number of edits.

Save and Extract write new PDFs in current document order, keeping original page
content without re-rendering it. Source files cannot be overwritten. Document-level
outlines, existing digital signatures and interactive forms are not guaranteed to
survive export.

## Page numbers and watermark

The # button applies page numbers and/or a text watermark to every page. Choose the
number style, position, starting number and size, and optionally leave the first page
unnumbered. Numbers follow the current page order; an extract is numbered as its own
file. Both appear in the preview and thumbnails, are included when saving, printing
and compressing, can be undone, and are untick-to-remove.

## Light and dark mode

View > Appearance offers **Match system** (the default), **Light** and **Dark**; the
choice is remembered. Only the application around the document changes: pages,
annotations, printing and saved files are identical in both.

## About and updates

Help > About LMPT! (on macOS, the LMPT! application menu) shows the version and
component licences, links to the project and bug reports, and has **Check for
updates**. LMPT! also checks GitHub Releases a few seconds after starting and, if a
newer version exists, offers to open its download page. It never downloads or
installs anything itself. Untick the box in About to stop the startup check.

## Passwords

Importing a protected PDF asks for its password; Cancel marks only that file as
failed. The session works from a decrypted copy in a private temporary folder, which
is deleted when LMPT! closes (a crash can leave it behind). The original file is not
changed.

The lock button saves a copy of the current document protected with AES-256. Type the
password twice; a forgotten password cannot be recovered. Ordinary Save, Extract and
Save compressed write unprotected files, even if the source was protected.

File > Remove password saves the protected PDF you opened back over itself without a
password, after asking. Save never does this silently: for a protected PDF it asks
where to save.

## Open files from the system

PDFs and images can be opened with LMPT! from Finder (Open With) or Explorer (Open
with), by dropping them on the application icon, or as command-line arguments
(`python -m lmmt report.pdf`). LMPT! never makes itself the default viewer by itself:
Windows lets only you choose it. The installer's last page offers to open the right
Settings page, and File > Make LMPT! the default PDF app opens it later. On macOS
opened files are added to the running window; on Windows each launch opens a new
window.

## Contents

The Contents button next to the zoom menu opens a pane on the right listing the PDF's
bookmarks (headings), fully expanded, with their page numbers. When several documents
are combined, each one is listed by name with its own headings beneath it. Click an
entry to go to its page. Bookmarks are kept when you save, except ones that point to
deleted pages.

## Edit

See [editing tools](editing.md) for text, images, signatures, highlighting and
freehand drawing.

## Print

Choose Fit page, Actual size or Custom scaling, then use the system print dialog.
Pages are printed from renderings of up to 300 DPI and include all edits. Actual or
custom scaling may clip content outside the printable area.

## Compress

**Save compressed** assembles the edited document and offers:

| Preset | Image handling |
| --- | --- |
| Lossless | Preserve pixels; optimise streams and duplicate objects |
| Light | Up to 3200 pixels on the long edge; JPEG quality 90 |
| Balanced | Up to 2200 pixels; JPEG quality 80 |
| Maximum | Up to 1400 pixels; JPEG quality 65 |

Lossy presets only re-encode ordinary RGB or greyscale images larger than 512
pixels, and only when the result is smaller. Text, vector graphics, annotations and
transparency are preserved. Compare **Current PDF** and **Compressed PDF** before
saving; an already optimised file may show no reduction.


## Saving, reopening and autosave

Save (Ctrl+S, Cmd+S on a Mac) writes back to the PDF you opened. Save As (Shift+Ctrl+S)
writes a new file, and later saves go there. A document that did not start from a PDF,
or started from a password-protected one, asks where to save the first time.

A PDF saved by LMPT! opens in any PDF app with all additions visible. Opened again in
LMPT!, its text boxes, post-its, pictures, signatures, highlights, drawings, page
numbers and watermark come back as editable elements (the original page underneath is
restored). Filled-in form fields keep their values and stay fillable.

Closing the window with unsaved changes asks whether to save a PDF, discard the
changes, or keep working. While you work, LMPT! keeps an automatic copy of unsaved
changes every two minutes; if it closes unexpectedly, it offers to reopen that copy on
the next start. The copy lives in the LMPT recovery folder and is removed once you save
or discard.
