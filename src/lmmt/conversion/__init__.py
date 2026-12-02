"""Source-preserving adapter around the existing conversion workflow."""
from pathlib import Path


def convert_to_pdf(source: Path, target_pdf: Path) -> None:
    source, target_pdf = Path(source).resolve(), Path(target_pdf).resolve()
    if source == target_pdf or target_pdf.exists():
        raise ValueError("Conversion requires a fresh destination separate from the source")
    from .legacy import convert_to_pdf as convert
    convert(source, target_pdf)
