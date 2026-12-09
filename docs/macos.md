# LMPT! on macOS

## Build

On a Mac with Python 3.12 or newer:

```bash
python3 -m venv .venv.nosync && ln -s .venv.nosync .venv   # .nosync keeps iCloud out
.venv/bin/pip install -e ".[build]"
.venv/bin/python tools/build_macos_app.py --dist ~/LMPT-build/dist --work ~/LMPT-build/work
```

This writes `LMPT!.app` and `LMPT-<version>-macOS-arm64.dmg`. The disk image holds
the app and an Applications shortcut, so people install by dragging one onto the
other. Without `--dist`/`--work` the output goes to `dist/` and `build/macos/` in the
repository. **Keep build output outside iCloud Drive**: iCloud marks synced files as
hidden, and Qt then cannot find its plugins, so the app crashes on start. The same
applies to the Python environment, which is why it lives in `.venv.nosync`.

`LMPT-macOS.spec` reuses the Windows launcher and assets, excludes the Windows-only
Office COM modules and adds `src/lmmt/ui/assets/app.icns` (regenerate with
`python tools/build_brand_assets.py --icns-only`). Word, Excel and
PowerPoint files are converted with LibreOffice, which asks no permissions. Without
an installed copy, LMPT! offers once to download it (about 300 MB) from The Document
Foundation into `~/Library/Application Support/LMPT/LibreOffice.app`; the download is
checked against the published SHA-256 and the app's Developer ID signature. Microsoft Office for Mac is not driven, because macOS
and Office would ask for permissions on every conversion. PDFs and
images need nothing extra. The build targets the Mac it runs on: Apple silicon (arm64) in CI. Intel Macs
need a build made on an Intel Mac (or under Rosetta with an x86_64 Python).

The GitHub workflow `.github/workflows/macos.yml` runs the tests on macOS, builds the
app and disk image, checks that the app starts and can import and export a PDF and an
image, verifies the bundle and image, and keeps the `.dmg` as a 14-day artifact.

To check that a built app can reach GitHub for update notices, run
`"LMPT!.app/Contents/MacOS/LMPT" --update-report report.json`; `error` must be empty.

## Opening an unsigned build

CI builds are only ad-hoc signed. macOS blocks them the first time with "Apple could
not verify LMPT! is free of malware". To open one anyway, open the app once, then go
to System Settings > Privacy & Security, scroll to the LMPT! message and choose
**Open Anyway**. Alternatively, run once in Terminal:

```bash
xattr -dr com.apple.quarantine "/Applications/LMPT!.app"
```

## Signing and notarization (needs an Apple Developer account)

Distributing to other people without that warning needs Mats's paid Apple Developer
Program membership. These steps cannot be automated without those credentials.

1. In Xcode (Settings > Accounts > Manage Certificates) or at developer.apple.com,
   create a **Developer ID Application** certificate and install it in the keychain.
   Check it with `security find-identity -v -p codesigning`.
2. Create an app-specific password at appleid.apple.com and store notarization
   credentials once:

   ```bash
   xcrun notarytool store-credentials lmpt-notary \
     --apple-id "<Apple ID email>" --team-id "<TEAM ID>" --password "<app-specific password>"
   ```

3. Build with the signing identity. PyInstaller signs every library and the bundle
   with the hardened runtime and `packaging/macos/entitlements.plist`:

   ```bash
   export LMPT_CODESIGN_IDENTITY="Developer ID Application: <Name> (<TEAM ID>)"
   .venv/bin/python tools/build_macos_app.py --dist ~/LMPT-build/dist --work ~/LMPT-build/work
   codesign --verify --deep --strict --verbose=2 ~/LMPT-build/dist/LMPT!.app
   ```

4. Sign, notarize and staple the disk image:

   ```bash
   DMG=~/LMPT-build/dist/LMPT-2.0.0.dev0-macOS-arm64.dmg
   codesign --sign "$LMPT_CODESIGN_IDENTITY" --timestamp "$DMG"
   xcrun notarytool submit "$DMG" --keychain-profile lmpt-notary --wait
   xcrun stapler staple "$DMG"
   spctl --assess --type open --context context:primary-signature --verbose "$DMG"
   ```

   If notarization fails, `xcrun notarytool log <submission id> --keychain-profile
   lmpt-notary` lists the files Apple rejected.

To sign in CI later, store the certificate (.p12, base64), its password and the
notarization credentials as GitHub repository secrets and import them into a
temporary keychain before the build step. This is not set up yet.

## Known limitations

- LMPT! is offered under Finder's Open With for PDFs and images but does not make
  itself the default; use Get Info > Open with > Change All for that.
- No Intel or universal build in CI.
