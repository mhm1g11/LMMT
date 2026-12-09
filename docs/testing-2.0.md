# Manual testing before publishing 2.0

Tick each item. Note anything odd with the file type and what you did.

## Both Mac and Windows

- [ ] On a Mac, allow LMPT! to control Word, Excel and PowerPoint when asked. Note every pop-up you see.
- [ ] Import a real PDF, a Word file, an Excel file and a photo. Reorder, rotate, delete, undo.
- [ ] Add text, an image, a signature, a highlight and a drawing. Save and open the result
      in another PDF viewer.
- [ ] Add page numbers (try "Page 3 of 12", skip first page) and a watermark. Check the
      saved file, including a landscape or rotated page. Untick both to remove them.
- [ ] Lock button: save a protected copy. Open it in another viewer; it must ask for the password.
- [ ] Import that protected copy back: wrong password, right password, and Cancel.
- [ ] Print a page. Save compressed and compare quality.
- [ ] Scroll a long PDF (100+ pages) and zoom.
- [ ] View > Appearance: try Dark, Light and Match system (switch the system theme while
      open). Check every dialog is readable; the choice should survive a restart.
- [ ] About LMPT!: check the version, both links and "Check for updates".

## Mac (Apple silicon)

- [ ] Install from the .dmg and open it (see docs/macos.md for the first-open warning).
- [ ] Right-click a PDF > Open With > LMPT!, with the app closed and again while it is open.
- [ ] Select two PDFs and open them together. Drag one onto the Dock icon.
- [ ] Quit with Cmd+Q.
- [ ] Optional: turn on VoiceOver and move through the page list.

## Windows

- [ ] Run LMPT-Setup (SmartScreen warns: More info > Run anyway). No admin prompt expected.
- [ ] Start from the Start menu; check the icon on the taskbar.
- [ ] Right-click a PDF > Open with > LMPT!. Your default PDF viewer must not change.
- [ ] Open several PDFs at once with LMPT!. Each is expected to open its own window.
- [ ] Import Word and Excel files in the installed app.
- [ ] PowerPoint import has never been verified; try one and note the result.
- [ ] Uninstall from Settings > Apps; LMPT! should disappear from "Open with".
