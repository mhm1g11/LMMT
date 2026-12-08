# Let Me PDF This! (LMPT!) branding

The public product is **Let Me PDF This!**, abbreviated **LMPT!**. The window title
is `Let Me PDF This! - 2.0`; application metadata uses the full display name and
LMPT! short name. Print jobs use `LMPT! document`. Windows taskbar grouping uses
`LMPT.DocumentWorkspace.2` so a Python launch has its own identity.

The Python package/distribution remains `lmmt`. Launch remains `python -m lmmt`.
Internal MIME types, workspace prefixes and document schemas stay compatible.

## Artwork and assets

`logo_lmpt.png` is the supplied original and is preserved unchanged. Its black outer
background was removed with imagegen to create `src/lmmt/ui/assets/logo-master.png`,
an RGBA transparent master. The teal rounded badge and white ribbon lettering are
preserved. The master has real alpha transparency outside the badge; it does not
contain a baked checkerboard or a solid background.

`python tools/build_brand_assets.py` reproducibly derives:

- `logo.png`: 1024 x 1024 transparent PNG for documentation and large displays.
- `icon-{size}.png`: 16, 24, 32, 48, 64, 128, 256 and 512-pixel RGBA icons.
- `app.ico`: 16, 24, 32, 48, 64, 128 and 256-pixel icon frames with transparency.

Asset conversion uses Pillow Lanczos resampling; the original supplied image and
the transparent master are never overwritten by the conversion script. The runtime
loads all PNG resolutions into a QIcon from bytes, including on UNC shares. Both
QApplication and MainWindow set that icon; Windows executable resources use the ICO.
Lucide tool icons remain unchanged and retain their existing licence.

## Packaging

Install `.[build]` (or `.[build,office]` on Windows for Office COM support). Build a
wheel with `python -m build --wheel --no-isolation`; branding files are package data.
The Windows build extra also installs required pywin32 COM support. Build the Windows application with
`python -m PyInstaller --clean --noconfirm "LMPT!.spec"`. It emits the folder app
`dist/LMPT/LMPT!.exe` (set `LMPT_BUILD_MODE=onefile` for a portable `dist/LMPT!.exe`)
using `packaging/launch_lmpt.py`, includes the Qt/PDFium dependencies and both UI
asset directories, and embeds `packaging/windows-version.txt` product properties.
Build Windows executables on Windows. `python tools/build_windows_installer.py`
then runs Inno Setup 6 on `packaging/windows/LMPT.iss` to produce
`dist/installer/LMPT-Setup-<version>.exe`, a per-user installer whose Start menu
shortcut carries the same taskbar identity as the running app. Never change the
script's AppId, which Windows uses to recognise upgrades. Code signing is a
separate release step. Generated build/dist output is ignored by git.

The legacy `LMMT!.py`, `LMMT!.spec`, `logo.png` and `logo.ico` remain unchanged and
continue to serve the legacy application. Public documentation may refer to those
exact legacy filenames without implying that the v2 product is still called LMMT.

## Signature compatibility

New signatures use `%LOCALAPPDATA%/LMPT/signatures` on Windows, or
`~/LMPT/signatures` when LOCALAPPDATA is absent. The default library also reads the
former `LMMT/signatures` location, without moving, modifying or deleting existing
files. New-location entries take precedence over identical filenames. An explicit
SignatureStore root stays isolated and does not consult the user's old library.


The petrol accent is sampled from the logo; see [refinements](usability.md).
Only runtime icon sizes/ICO and Lucide SVGs are included in the executable. The
artwork master and 1024-pixel documentation logo remain packaged in the wheel.
