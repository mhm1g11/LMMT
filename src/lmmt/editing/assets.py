"""Lossless image snapshots and a persistent local reusable signature library."""
import base64
import hashlib
import io
import json
import os
import sys
from dataclasses import dataclass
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


def user_data_dir(app="LMPT"):
    """Per-user data folder for this platform, without needing Qt.

    Windows keeps the existing %LOCALAPPDATA% location so earlier libraries stay
    where they are. macOS uses Application Support, Linux the XDG data folder.
    LMPT_DATA_DIR overrides everything (useful for tests and portable setups).
    """
    override = os.environ.get("LMPT_DATA_DIR")
    if override and app == "LMPT":
        return Path(override)
    if os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / app
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / app
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / app


@dataclass(frozen=True)
class SavedSignature:
    id: str
    name: str
    path: Path


class SignatureStore:
    """Saved signatures as PNG files plus a small JSON index of names.

    Files from earlier library locations are read but never changed: deleting
    one of them only hides it.
    """
    INDEX = "signatures.json"

    def __init__(self, root=None):
        if root is not None:
            self.root = Path(root)
            self.legacy_roots = []
        else:
            self.root = user_data_dir("LMPT") / "signatures"
            # Earlier releases fell back to the home folder outside Windows.
            candidates = [user_data_dir("LMMT") / "signatures",
                          Path.home() / "LMPT" / "signatures",
                          Path.home() / "LMMT" / "signatures"]
            self.legacy_roots = []
            if os.environ.get("LMPT_DATA_DIR"):
                candidates = []
            for path in candidates:
                if path != self.root and path not in self.legacy_roots:
                    self.legacy_roots.append(path)
        self.legacy_root = self.legacy_roots[0] if self.legacy_roots else None

    # -- index -------------------------------------------------------------
    def _read_index(self):
        try:
            data = json.loads((self.root / self.INDEX).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        names = data.get("names") if isinstance(data.get("names"), dict) else {}
        hidden = data.get("hidden") if isinstance(data.get("hidden"), list) else []
        order = data.get("order") if isinstance(data.get("order"), list) else []
        return {"names": {str(k): str(v) for k, v in names.items()},
                "hidden": [str(v) for v in hidden], "order": [str(v) for v in order]}

    def _write_index(self, index):
        self.root.mkdir(parents=True, exist_ok=True)
        _atomic_write(self.root / self.INDEX,
                      json.dumps(index, indent=2, ensure_ascii=False).encode("utf-8"))

    # -- queries -----------------------------------------------------------
    def _files(self, index):
        paths = {}
        for root in reversed(self.legacy_roots):
            paths.update({p.name: p for p in root.glob("*.png")})
        paths.update({p.name: p for p in self.root.glob("*.png")})
        for name in index["hidden"]:
            paths.pop(name, None)
        rank = {name: i for i, name in enumerate(index["order"])}
        return [paths[n] for n in sorted(paths, key=lambda n: (rank.get(n, -1), n))]

    def entries(self):
        index = self._read_index()
        result = []
        for number, path in enumerate(self._files(index), 1):
            name = index["names"].get(path.name) or f"Signature {number}"
            result.append(SavedSignature(path.name, name, path))
        return result

    def list(self):
        return [entry.path for entry in self.entries()]

    # -- changes -----------------------------------------------------------
    def add(self, path, name=None):
        encoded, _ = image_snapshot(path)
        return self.add_png_bytes(base64.b64decode(encoded), name)

    def add_png_bytes(self, data, name=None):
        if not data.startswith(b"\x89PNG"):
            raise ValueError("Signature data must be a PNG image")
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / (hashlib.sha256(data).hexdigest()[:20] + ".png")
        if not target.exists():
            _atomic_write(target, data)
        index = self._read_index()
        if target.name in index["hidden"]:
            index["hidden"].remove(target.name)
        if target.name not in index["order"]:
            index["order"].append(target.name)
        name = (name or "").strip()
        if name:
            index["names"][target.name] = name
        elif target.name not in index["names"]:
            taken = {e.name for e in self.entries() if e.id != target.name} | set(index["names"].values())
            number = len(index["order"])
            while f"Signature {number}" in taken:
                number += 1
            index["names"][target.name] = f"Signature {number}"
        self._write_index(index)
        return target

    def rename(self, signature_id, name):
        signature_id = Path(signature_id).name
        name = (name or "").strip()
        if not name:
            raise ValueError("Enter a name for the signature")
        if signature_id not in {e.id for e in self.entries()}:
            raise KeyError(signature_id)
        index = self._read_index()
        index["names"][signature_id] = name
        self._write_index(index)

    def delete(self, signature_id):
        signature_id = Path(signature_id).name
        if signature_id not in {e.id for e in self.entries()}:
            raise KeyError(signature_id)
        own = self.root / signature_id
        if own.exists():
            own.unlink()
        index = self._read_index()
        index["names"].pop(signature_id, None)
        if signature_id in index["order"]:
            index["order"].remove(signature_id)
        if any((root / signature_id).exists() for root in self.legacy_roots):
            index["hidden"].append(signature_id)  # leave older libraries untouched
        self._write_index(index)


def _atomic_write(target, data):
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, target)
