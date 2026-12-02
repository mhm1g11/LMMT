"""Lossless image snapshots and a persistent local reusable signature library."""
import base64
import hashlib
import io
import os
from pathlib import Path


def image_snapshot(path):
    from PIL import Image, ImageOps
    path = Path(path)
    if path.suffix.lower() not in (".png", ".jpg", ".jpeg"):
        raise ValueError("Choose a PNG or JPG image")
    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
        try:
            output = io.BytesIO()
            image.save(output, "PNG")
            return base64.b64encode(output.getvalue()).decode("ascii"), image.size
        finally:
            image.close()


class SignatureStore:
    def __init__(self, root=None):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        self.root = Path(root) if root is not None else base / "LMPT" / "signatures"
        # Read the former v2 location without moving or changing existing files.
        self.legacy_root = base / "LMMT" / "signatures" if root is None else None

    def list(self):
        paths = {p.name:p for p in self.legacy_root.glob("*.png")} if self.legacy_root else {}
        paths.update({p.name:p for p in self.root.glob("*.png")})
        return [paths[name] for name in sorted(paths)]

    def add(self, path):
        encoded, _ = image_snapshot(path)
        data = base64.b64decode(encoded)
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / (hashlib.sha256(data).hexdigest()[:20] + ".png")
        if not target.exists():
            target.write_bytes(data)
        return target
