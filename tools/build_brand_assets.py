"""Derive release PNG/ICO/ICNS assets from the transparent LMPT! master.

Run from the repository root: python tools/build_brand_assets.py
Background extraction is already captured in logo-master.png; this step only
converts/resamples that approved transparent artwork, without regenerating it.
"""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "src" / "lmmt" / "ui" / "assets"
PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def main():
    with Image.open(ASSETS / "logo-master.png") as source:
        master = source.convert("RGBA")
        if master.width != master.height or master.getextrema()[3] != (0,255):
            raise ValueError("The master must be square with real transparency")
        with master:
            master.resize((1024,1024), Image.Resampling.LANCZOS).save(ASSETS / "logo.png", optimize=True)
            for size in PNG_SIZES:
                with master.resize((size,size), Image.Resampling.LANCZOS) as image:
                    image.save(ASSETS / f"icon-{size}.png", optimize=True)
            master.save(ASSETS / "app.ico", sizes=[(size,size) for size in ICO_SIZES])
    build_icns()


def build_icns():
    """macOS application icon (16-1024 px) for LMPT-macOS.spec."""
    with Image.open(ASSETS / "logo-master.png") as source:
        with source.convert("RGBA").resize((1024,1024), Image.Resampling.LANCZOS) as image:
            image.save(ASSETS / "app.icns")


if __name__ == "__main__":
    import sys
    build_icns() if "--icns-only" in sys.argv else main()
