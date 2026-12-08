# Manual-test refinements

The neutral interface uses **#075965** petrol green for active tools, selections,
drag indicators, element handles, text selection and progress. This is the RGB
7/89/101 sample at 12% of the width and 50% of the height of the LMPT! transparent
logo master. Annotation colours are independent and are never recoloured by theme.

The contextual toolbar shares the rail's #fafafa surface. Relevant controls are
centred, with subtle dividers, Lucide symbols and a 120-logical-pixel zoom selector.
Font size, opacity and stroke width have one slider with a read-only numeric display;
there are no duplicate spinboxes for those values. Arrow keys make precise changes;
slider drags commit on release, preserving a single undo entry. Rotation retains a
numeric angle control because it has no redundant slider. Font enumeration and
text styling widgets are created only when text is selected.

New text is black by default, both in the insertion editor and exported content.
Insertion captures the visible placement area **before** opening the modal editor.
If the page is entirely offscreen, insertion scrolls back to it and uses its scene
bounds. Finite, positive dimensions are enforced before making the annotation;
empty or tiny viewport intersections cannot collapse a box to zero. A completed
insertion is selected, remains attached to its page ID and uses the existing history.

The empty right pane shows a centred, 10%-opacity logo and no welcome message. The
logo scales in logical units, accepts no mouse events and hides when the document
contains pages. Deleting the last page restores it.

## Office imports

Investigation found Word and Excel installed but **pywin32 absent**, including in
the previous frozen build. This prevented every Office COM conversion. Windows
build extras now install pywin32; the release spec checks it and explicitly bundles
pythoncom, pywintypes, win32com.client and win32timezone. Missing COM support fails
the build instead of silently shipping a PDF/image-only executable.

The existing Office and image conversion algorithms are reused. For Word and Excel
the v2 extraction now disables macros and recent-file entries, skips workbook-link
updates and suppresses password/read-only/conversion prompts for unattended imports.
PowerPoint import does not yet have this hardening. Documents open read-only in a dedicated Office instance; source files are never
saved. Failed Office exports remove partial outputs before the existing LibreOffice
fallback. Both backend errors are retained when conversion fails. The packaged check also exposed Excel's blocking Printer Setup dialog when using
the physical default printer. After opening the workbook, the private Excel instance
selects the installed Microsoft PDF/XPS virtual printer using its registry-mapped
port and localised connector. Windows' default printer is unchanged. Missing virtual
printers produce an actionable error and allow the LibreOffice fallback. The legacy
script is intentionally unchanged.

Unsupported extensions show **Unsupported format**, separately from **Failed**
conversions/read errors. Double-click a failed source to expand/copy full details;
the tooltip also retains them. Errors identify the file and backend failures, rather
than hiding the COM error behind a generic conversion message. Other queued files
continue importing. Temporary partial PDFs are removed on failure.

Fresh Word/Excel OOXML fixtures can be generated with
`python tools/office_fixtures.py build/office-fixtures`. The opt-in diagnostic launch
below exercises the actual GUI import queue and exports a validation PDF:

```powershell
& '.\dist\LMPT!.exe' --import-report build/diagnostics/packaged-office.json build/office-fixtures/word.docx build/office-fixtures/excel.xlsx
```

The report contains per-file errors, counts and the assembled PDF path. It closes
the application after workers finish. Use a fresh report destination: the report's
matching `.pdf` is a diagnostic export. Tests do not require Office; the explicit
packaged check requires installed Office or LibreOffice.

## Startup profiling

`python -X importtime -c "import lmmt.__main__"` profiles entry imports. Main loads Qt
and UI inside the launch function; PDFium, pypdf, Pillow and Office initialise only
when needed. Opt-in `--startup-report PATH --quit-after-startup` records first-paint
phases and the heavy engines loaded at that point, then closes/cleans the workspace.
Normal `python -m lmmt` behaviour is unchanged.

`tools/benchmark_startup.py` measures process launch to the first painted workspace,
including one-file bootloader extraction. It runs sequentially with the offscreen
Qt platform, reports every sample and the median, and keeps OS caches intact. The
first sample is reported separately; these are not forced cold-cache measurements.
Desktop compositor, antivirus and storage can change user-visible results.

The default `LMPT!.spec` builds the folder release that the installer wraps. For comparison:

```powershell
python -m PyInstaller --noconfirm 'LMPT!.spec'
python tools/benchmark_startup.py --exe 'dist/LMPT/LMPT!.exe' --runs 3 --output build/diagnostics/folder-startup.json
$env:LMPT_BUILD_MODE = 'onefile'
python -m PyInstaller --noconfirm 'LMPT!.spec'
python tools/benchmark_startup.py --exe 'dist/LMPT!.exe' --runs 3 --output build/diagnostics/onefile-startup.json
Remove-Item Env:LMPT_BUILD_MODE
```

The spec excludes unused Tk, NumPy, test/notebook, Qt WebEngine/QML/Quick/multimedia
modules and the PDFium CLI. Runtime PNG/ICO/SVGs remain bundled; the large artwork
master/documentation logo stay in the repository/wheel rather than the executable.
Required Qt printing/SVG, Pillow codecs, PDFium and Office support remain included.
