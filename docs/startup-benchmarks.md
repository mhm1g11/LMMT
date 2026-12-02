# Startup measurements: 2 December 2026

Measured on Windows 11 / Python 3.12.10 / PySide6 6.12.1 / PyInstaller 6.22.3,
from the network-mounted workspace (H: / SMB). Each format was built from the same
source, then launched sequentially three times. Qt used the **offscreen** platform
to measure a painted workspace without opening desktop windows. OS caches were
retained; no cache flush or controlled cold-start environment was used. The first
sample and all repeats are included, rather than discarding slower launches.

| Format | Launch to first paint samples (s) | Median total (s) | Median Python entry to paint (s) | Median before Python entry (s) |
| --- | --- | --- | --- | --- |
| Portable single-file | 40.361, 18.775, 30.727 | 30.727 | 1.766 | 28.961 |
| Folder-based | 8.152, 4.514, 6.945 | 6.945 | 3.971 | 2.899 |

Portable executable size: 57.04 MiB. Full folder payload:
135.99 MiB (its small launcher alone is not the folder's download size).
Raw phases, samples and dependency versions are in
[startup-benchmark-data.json](startup-benchmark-data.json).

The single-file delay is dominated by **pre-entry work**, which includes the
bootloader, archive extraction, native DLL loading and runtime hooks. The probe
does not split those components further. Network I/O, filesystem cache state and
antivirus scanning can affect them; no individual external cause was proven.
Deferring Python imports helps GUI initialisation but cannot remove required
one-file extraction. The **portable single-file executable remains the default**
as requested; folder mode remains an optional build/benchmark path.

These are local observations with substantial variation and only three samples per
format. Offscreen painting excludes the desktop compositor and differs from native
font/platform initialisation. They are not a guarantee of user-visible startup on
other machines, local disks or Windows security configurations.

## Import profile and changes

The baseline `-X importtime` cumulative values included QtWidgets 1.805 s, pypdf
1.055 s and pypdfium2 0.940 s. The old entry module took 6.103 s to import in that
sample. Cumulative values overlap and must not be added together. The new entry
module took 0.111 s to import because GUI/engine imports moved into the launch and
operation paths; this is **not** the complete GUI startup time.

A separate source-GUI sample measured 4.996 s before and
3.313 s after, including construction/first event processing.
These source samples were not collected under forced cold caches. All final frozen
startup reports showed no pypdf, PDFium, Pillow Image or pythoncom modules loaded
at first paint. PDF/image/COM engines are loaded on demand, while the UI and fonts
needed to draw ordinary controls remain necessary.

Text-family enumeration defers to text selection. SVG icons are cached. The spec
uses targeted PDFium data/binary collection, omits development artwork from the
runtime payload, excludes unrelated optional stacks and explicitly includes required
Office COM modules. The previous 57.89 MiB executable lacked both pythoncom and
pywintypes DLLs; required Office support is restored rather than removed for size.

## Reproduction

See [diagnostic/build commands](usability.md#startup-profiling). Normal launch remains
`python -m lmmt`; benchmark probes are opt-in and close/clean after completion.
The report timestamp is first paint, before shutdown cleanup, and total time is
measured from the parent process's launch timestamp, so bootloader extraction is
included. Every probe uses the same system monotonic counter.
