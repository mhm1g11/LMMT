# Startup measurements: 2 December 2026

## Release build: local and network drive

Taken later the same day from a clean rebuild that includes the Excel printer fix,
using the same machine, tool and offscreen method as the earlier run below.

| Format | Drive | Launch to first paint samples (s) | Median (s) |
| --- | --- | --- | --- |
| Portable single-file | Local | 4.29, 5.37, 5.79, 3.99, 3.97 | **4.29** |
| Folder-based | Local | 1.29, 0.67, 0.63, 0.71, 0.71 | **0.71** |
| Portable single-file | Network | 10.68, 6.35, 6.29 | **6.35** |
| Folder-based | Network | 8.65, 3.84, 3.24 | **3.84** |

On a local drive the single-file build spends a median 3.96 s before Python starts.
Network single-file results are far below the earlier 30.73 s with no change aimed
at that phase, so treat network timings as highly variable. OS caches were retained,
so none of these are cold-start figures. The single-file build remains the default
for portability. Raw data:
[startup-benchmark-release.json](startup-benchmark-release.json).

## Earlier run: network drive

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
one-file extraction. Following these results and the GitHub CI
measurement (folder 0.20 s against single-file 1.82 s median), the **folder build is
now the release default**, distributed with an Inno Setup installer. The portable
single-file executable remains available with `LMPT_BUILD_MODE=onefile`.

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
