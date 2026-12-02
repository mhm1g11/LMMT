# LMMT
Let Me Merge This! A light-weight PDF converter and merger.

The v2 foundation lives in src/lmmt; the existing application remains LMMT!.py.
See [architecture](docs/architecture.md) and [roadmap](docs/roadmap.md).
Install development dependencies with python -m pip install -e ".[office]" on Windows.
Run tests with src on PYTHONPATH: python -m unittest discover -s tests -v.

## Launch LMMT 2.0

Use Python 3.10+ and install the package from this directory:

    python -m pip install -e .
    python -m lmmt

On Windows, install optional Microsoft Office automation support with
python -m pip install -e ".[office]". Office documents require Microsoft Office
or LibreOffice installed. The original LMMT!.py application still launches as before.

Drop files into the left pane or use Import (Ctrl+O). Select a page in the middle
pane; use the preview dropdown for fit-to-page or zoom. Drag the pane dividers to resize.
Failed files remain in the source list; hover over them for the individual error.
Import progress reports completed files; an active conversion uses an indeterminate bar.
The blank area below the source list is reserved for future tools and export.
There are no page editing, reordering, annotation or export controls in this browser.

All inputs, including PDFs, are copied/converted into a session temporary directory.
Close waits for active conversion/rendering before cleanup; queued imports are cancelled.
An Office conversion already in progress must finish before the application exits.

Run tests (GUI tests use Qt's offscreen platform):

    python -m unittest discover -s tests -v
