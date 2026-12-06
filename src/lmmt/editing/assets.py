"""Lossless image snapshots and a persistent, per-user named signature library."""
import base64
import hashlib
import io
import json
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

INDEX_NAME = "index.json"
MAX_NAME_LENGTH = 80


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


def _normalized_png(data):
    """Re-encode image bytes as a lossless RGBA PNG; reject anything unreadable or empty."""
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(data)) as original:
            image = original.convert("RGBA")
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("The signature is not a readable image") from error
    try:
        if not image.width or not image.height:
            raise ValueError("The signature image is empty")
        output = io.BytesIO()
        image.save(output, "PNG")
        return output.getvalue()
    finally:
        image.close()


def data_location():
    """Per-user writable data folder from Qt (AppData/Local on Windows,
    ~/Library/Application Support on macOS, XDG data home on Linux)."""
    from PySide6.QtCore import QStandardPaths
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return Path(location) if location else Path.home()


def clean_name(name):
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("Enter a name for the signature")
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f"Signature names can have at most {MAX_NAME_LENGTH} characters")
    return name


@dataclass(frozen=True)
class SavedSignature:
    id: str          # PNG file name; stable content hash
    name: str
    path: Path
    legacy: bool     # read-only file from an earlier library location


class SignatureStore:
    """Named PNG signatures in one writable folder.

    Images are stored as <sha256>.png; names and hidden legacy entries live in
    index.json, written atomically. Default stores also read earlier library
    folders without moving, modifying or deleting their files.
    """

    def __init__(self, root=None):
        if root is None:
            base = data_location()
            self.root = base / "LMPT" / "signatures"
            # Earlier v2 builds used LOCALAPPDATA (or the home folder) and the LMMT name.
            old_bases = [Path(os.environ["LOCALAPPDATA"])] if os.environ.get("LOCALAPPDATA") else []
            old_bases += [base, Path.home()]
            legacy = []
            for old in old_bases:
                for candidate in (old / "LMPT" / "signatures", old / "LMMT" / "signatures"):
                    if candidate != self.root and candidate not in legacy:
                        legacy.append(candidate)
            self.legacy_roots = tuple(legacy)
        else:
            self.root = Path(root)
            self.legacy_roots = ()

    # -- index ------------------------------------------------------------------
    def _read_index(self):
        try:
            data = json.loads((self.root / INDEX_NAME).read_text("utf-8"))
        except (OSError, ValueError):
            return {"names": {}, "hidden": []}
        names = data.get("names") if isinstance(data, dict) else None
        hidden = data.get("hidden") if isinstance(data, dict) else None
        return {"names": {str(k): str(v) for k, v in names.items()} if isinstance(names, dict) else {},
                "hidden": [str(h) for h in hidden] if isinstance(hidden, list) else []}

    def _write_index(self, index):
        self.root.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(index, indent=2, ensure_ascii=False, sort_keys=True)
        self._write_atomic(self.root / INDEX_NAME, payload.encode("utf-8"))

    @staticmethod
    def _write_atomic(target, data):
        with NamedTemporaryFile(dir=target.parent, prefix=".tmp-", suffix=target.suffix,
                                delete=False) as handle:
            handle.write(data)
            temporary = Path(handle.name)
        try:
            os.replace(temporary, target)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise

    # -- queries ----------------------------------------------------------------
    def entries(self):
        index = self._read_index()
        hidden = set(index["hidden"])
        files = {}
        for root in reversed(self.legacy_roots):
            files.update({p.name: (p, True) for p in sorted(root.glob("*.png")) if p.name not in hidden})
        files.update({p.name: (p, False) for p in sorted(self.root.glob("*.png"))})
        result, used, counter = [], {n.casefold() for n in index["names"].values()}, 0
        for key in sorted(files):
            path, legacy = files[key]
            name = index["names"].get(key)
            if name is None:
                counter += 1
                while f"Signature {counter}".casefold() in used:
                    counter += 1
                name = f"Signature {counter}"
                used.add(name.casefold())
            result.append(SavedSignature(key, name, path, legacy))
        return sorted(result, key=lambda entry: (entry.name.casefold(), entry.id))

    def list(self):
        return [entry.path for entry in self.entries()]

    def get(self, signature_id):
        for entry in self.entries():
            if entry.id == signature_id:
                return entry
        raise KeyError(signature_id)

    def default_name(self):
        used = {entry.name.casefold() for entry in self.entries()}
        number = 1
        while f"Signature {number}".casefold() in used:
            number += 1
        return f"Signature {number}"

    def _check_unique(self, name, ignore_id=None):
        for entry in self.entries():
            if entry.id != ignore_id and entry.name.casefold() == name.casefold():
                raise ValueError(f'A signature named "{entry.name}" already exists')

    # -- changes ----------------------------------------------------------------
    def add(self, path, name=None):
        """Import a PNG/JPG file; returns the stored PNG path."""
        encoded, _ = image_snapshot(path)
        return self.add_png(base64.b64decode(encoded), name)

    def add_png(self, data, name=None):
        """Store image bytes under a name; identical images are stored once."""
        data = _normalized_png(data)
        key = hashlib.sha256(data).hexdigest()[:20] + ".png"
        target = self.root / key
        existing = next((e for e in self.entries() if e.id == key), None)
        if name is not None:
            name = clean_name(name)
            self._check_unique(name, ignore_id=key)
        elif existing is None:
            name = self.default_name()
        self.root.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            self._write_atomic(target, data)
        index = self._read_index()
        if name is not None:
            index["names"][key] = name
        elif existing is not None and existing.legacy:
            index["names"][key] = existing.name
        if key in index["hidden"]:
            index["hidden"].remove(key)
        self._write_index(index)
        return target

    def rename(self, signature_id, name):
        name = clean_name(name)
        entry = self.get(signature_id)
        self._check_unique(name, ignore_id=signature_id)
        if entry.legacy:
            # Copy into the current library; the earlier file stays untouched.
            self.root.mkdir(parents=True, exist_ok=True)
            target = self.root / entry.id
            if not target.exists():
                self._write_atomic(target, entry.path.read_bytes())
        index = self._read_index()
        index["names"][signature_id] = name
        self._write_index(index)
        return self.get(signature_id)

    def delete(self, signature_id):
        entry = self.get(signature_id)
        index = self._read_index()
        index["names"].pop(signature_id, None)
        own = self.root / signature_id
        if own.exists():
            own.unlink()
        if any((root / signature_id).exists() for root in self.legacy_roots):
            # Earlier libraries are read-only: hide the entry instead of deleting it.
            if signature_id not in index["hidden"]:
                index["hidden"].append(signature_id)
        self._write_index(index)
        return entry
