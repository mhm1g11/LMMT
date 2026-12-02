"""Object-level PDF optimisation. Page content, fonts and annotations stay vectors."""
from io import BytesIO
from pathlib import Path
import zlib
from PIL import Image
from pypdf import PdfWriter
from pypdf.errors import PdfReadError
from pypdf.generic import NameObject, NumberObject, DecodedStreamObject, DictionaryObject

# Long-edge limits avoid assumptions about image placement or scanned-page DPI.
PRESETS = {"Lossless": None, "Light": (3200, 90), "Balanced": (2200, 80), "Maximum": (1400, 65)}


def compress_pdf(source, destination, preset="Lossless"):
    if preset not in PRESETS:
        raise ValueError("Unknown compression preset")
    if Path(source).resolve() == Path(destination).resolve() or (Path(destination).exists() and Path(source).samefile(destination)):
        raise ValueError("Compression requires a separate temporary destination")
    writer = PdfWriter(clone_from=str(source))
    try:
        # Includes images in nested form resources and annotation appearances.
        # Replacing an indirect object preserves every existing reference to it.
        for index, obj in enumerate(list(writer._objects)):
            if not isinstance(obj, DictionaryObject) or obj.get("/Subtype") != "/Image":
                continue
            if (obj.get("/ImageMask") or obj.get("/SMask") or obj.get("/Mask")
                    or obj.get("/Decode") or obj.get("/DecodeParms")):
                continue  # Keep alpha masks, unusual decoding and colour spaces intact.
            colors = obj.get("/ColorSpace")
            mode = {"/DeviceRGB": "RGB", "/DeviceGray": "L"}.get(str(colors))
            if not mode or obj.get("/BitsPerComponent") != 8:
                continue
            width, height = int(obj["/Width"]), int(obj["/Height"])
            if width*height > 100_000_000:
                continue
            old_data = obj._data
            data, filter_name, new_size = old_data, obj.get("/Filter"), (width,height)
            if PRESETS[preset] and max(width,height) > 512:
                try:
                    from pypdf.generic._image_xobject import _xobj_to_image
                    _, _, image = _xobj_to_image(obj)
                    if image is None:
                        continue
                    with image:
                        if image.mode not in ("RGB", "L"):
                            continue
                        limit, quality = PRESETS[preset]
                        image.thumbnail((limit,limit), Image.Resampling.LANCZOS)
                        output = BytesIO()
                        image.save(output, "JPEG", quality=quality, optimize=True)
                        candidate = output.getvalue()
                        if len(candidate) < len(old_data):
                            data, filter_name, new_size = candidate, "/DCTDecode", image.size
                except (ValueError, OSError, NotImplementedError, PdfReadError):
                    continue  # Unsupported embedded encoding remains unchanged.
            elif filter_name in (None, "/FlateDecode"):
                candidate = zlib.compress(obj.get_data(), 9)
                if len(candidate) < len(old_data):
                    data, filter_name = candidate, "/FlateDecode"
            if data is old_data:
                continue
            replacement = DecodedStreamObject()
            replacement.update({k:v for k,v in obj.items() if k not in ("/Filter","/Length","/DecodeParms")})
            replacement.set_data(data)
            if filter_name:
                replacement[NameObject("/Filter")] = NameObject(filter_name)
            replacement[NameObject("/Width")] = NumberObject(new_size[0])
            replacement[NameObject("/Height")] = NumberObject(new_size[1])
            replacement.indirect_reference = obj.indirect_reference
            writer._objects[index] = replacement
        for page in writer.pages:
            page.compress_content_streams(level=9)
        writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
        writer.write(str(destination))
    finally:
        writer.close()
    # Never offer a larger file as a successful compression result.
    if Path(destination).stat().st_size >= Path(source).stat().st_size:
        import shutil
        shutil.copyfile(source, destination)
    return Path(destination).stat().st_size
