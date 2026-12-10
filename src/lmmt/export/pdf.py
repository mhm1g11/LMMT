"""PDF page assembly without rasterization or image recompression."""
import os
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile


def export_pdf(document, destination, page_ids=None, protected_paths=(), password=None,
               replaceable=None):
    from pypdf import PdfReader, PdfWriter
    from lmmt.document.organisation import selected_pages

    if password is not None and not password:
        raise ValueError("A password cannot be empty")
    destination = checked_destination(document, destination, protected_paths, replaceable)
    pages = document.pages if page_ids is None else selected_pages(document, page_ids)
    if not pages:
        raise ValueError("Select at least one page to export")
    sources = {s.id: s for s in document.sources}
    temporary = None
    try:
        with ExitStack() as stack:
            writer = PdfWriter()
            stack.callback(writer.close)
            readers = {}
            outputs, parents, added = [], {}, []
            for number, page in enumerate(pages):
                if page.source_id not in readers:
                    stream = stack.enter_context(sources[page.source_id].pdf_path.open("rb"))
                    reader = PdfReader(stream)
                    if reader.is_encrypted and not reader.decrypt(""):
                        raise ValueError("Password-protected PDF is not supported")
                    readers[page.source_id] = reader
                # add_page clones the dictionary for each occurrence, including duplicates.
                output = writer.add_page(readers[page.source_id].pages[page.source_page_index])
                outputs.append((output, page))
                from lmmt.export.forms import restore_parents
                restore_parents(writer, output,
                                readers[page.source_id].pages[page.source_page_index], parents)
                if page.hidden_fields:
                    from lmmt.export.forms import drop_fields
                    drop_fields(output, page.hidden_fields)
                if page.annotations:
                    # Alpha and blend modes require PDF 1.4 or newer.
                    writer.pdf_header = max(writer.pdf_header, "%PDF-1.4")
                    from lmmt.export.overlay import embed_elements
                    from lmmt.editing.elements import element_data
                    for annotation in page.annotations:
                        element_data(annotation)
                    overlays = tuple(a for a in page.annotations if a.kind not in ("highlight","ink","field"))
                    added_fields = tuple(a for a in page.annotations if a.kind == "field")
                    if added_fields:
                        from lmmt.export.forms import add_fields
                        added.extend(add_fields(output, added_fields))
                    markup = tuple(a for a in page.annotations if a.kind in ("highlight","ink"))
                    if overlays:
                        embed_elements(output, overlays)
                    if markup:
                        from lmmt.export.markup import add_markup
                        add_markup(writer, output, markup)
                    from lmmt.export.editable import store_page_elements
                    store_page_elements(output, page.annotations)
                if page.rotation:
                    output.rotate(page.rotation)
                # Numbering follows the written file, including extracted subsets.
                decorations = document.decorations(number, len(pages))
                if decorations:
                    writer.pdf_header = max(writer.pdf_header, "%PDF-1.4")
                    from lmmt.export.overlay import embed_decorations
                    embed_decorations(output, decorations)
            from lmmt.export.editable import store_document_settings
            store_document_settings(writer, document)
            from lmmt.export.forms import rebuild_form
            rebuild_form(writer, outputs, readers, document, added)
            from lmmt.export.outline import copy_outlines
            copy_outlines(writer, outputs, readers)
            if password is not None:
                writer.encrypt(password, algorithm="AES-256")
            with NamedTemporaryFile(dir=destination.parent, prefix=".lmmt-", suffix=".pdf",
                                    delete=False) as handle:
                temporary = Path(handle.name)
                writer.write(handle)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def checked_destination(document, destination, protected_paths=(), replaceable=None):
    """Shared source/alias guard for every save workflow.

    replaceable is the one opened PDF the user chose to save back to ("Save"). It may be
    overwritten, because export reads only the session's working copies; working copies
    themselves are never replaceable."""
    destination = Path(destination).resolve()
    protected = set(Path(p).resolve() for p in protected_paths)
    protected.update(p for s in document.sources for p in (s.original_path, s.pdf_path))
    if replaceable is not None:
        replaceable = Path(replaceable).resolve()
        working = {s.pdf_path for s in document.sources}
        if replaceable not in working and not any(
                replaceable.exists() and w.exists() and replaceable.samefile(w) for w in working):
            protected.discard(replaceable)
    for path in protected:
        if destination == path or (destination.exists() and path.exists()
                                   and destination.samefile(path)):
            raise ValueError("Cannot overwrite a source or working PDF")
    return destination


def copy_pdf(document, source, destination, protected_paths=()):
    """Atomically save a prepared PDF with the same source protection as export."""
    import shutil
    destination = checked_destination(document, destination, protected_paths)
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix=".lmmt-", suffix=".pdf", delete=False) as handle:
            temporary = Path(handle.name)
            with Path(source).open("rb") as stream:
                shutil.copyfileobj(stream, handle)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
