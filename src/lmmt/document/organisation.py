"""Pure organisation commands. Selection IDs are resolved in document order."""
from dataclasses import replace
from lmmt.document import Document, Page, new_id


def selected_pages(document, ids):
    ids = set(ids)
    if ids - {p.id for p in document.pages}:
        raise ValueError("Unknown page ID")
    return tuple(p for p in document.pages if p.id in ids)


def move_pages(document, ids, index):
    if not 0 <= index <= len(document.pages):
        raise ValueError("Invalid insertion position")
    moving = selected_pages(document, ids)
    selected = {p.id for p in moving}
    insertion = sum(p.id not in selected for p in document.pages[:index])
    remaining = tuple(p for p in document.pages if p.id not in selected)
    return replace(document, pages=remaining[:insertion] + moving + remaining[insertion:])


def delete_pages(document, ids):
    selected = {p.id for p in selected_pages(document, ids)}
    return replace(document, pages=tuple(p for p in document.pages if p.id not in selected))


def duplicate_pages(document, ids):
    selected = {p.id for p in selected_pages(document, ids)}
    pages = []
    for page in document.pages:
        pages.append(page)
        if page.id in selected:
            pages.append(replace(page, id=new_id()))
    return replace(document, pages=tuple(pages))


def rotate_pages(document, ids, degrees=90):
    selected = {p.id for p in selected_pages(document, ids)}
    if type(degrees) is not int or degrees % 90:
        raise ValueError("Rotation must be an integer multiple of 90")
    return replace(document, pages=tuple(
        replace(p, rotation=p.rotation + degrees) if p.id in selected else p
        for p in document.pages))


def remove_sources(document, ids):
    ids = set(ids)
    if ids - {s.id for s in document.sources}:
        raise ValueError("Unknown source ID")
    return replace(document, sources=tuple(s for s in document.sources if s.id not in ids),
                   pages=tuple(p for p in document.pages if p.source_id not in ids))


def move_sources(document, ids, index):
    """Move source blocks to a source-list insertion boundary.

    Only moved sources' pages are gathered. All other pages retain relative order.
    Within each moved source, use current document order, not original page indices.
    """
    ids = set(ids)
    if ids - {s.id for s in document.sources} or not 0 <= index <= len(document.sources):
        raise ValueError("Invalid source move")
    moving = tuple(s for s in document.sources if s.id in ids)
    remaining = tuple(s for s in document.sources if s.id not in ids)
    insertion = sum(s.id not in ids for s in document.sources[:index])
    sources = remaining[:insertion] + moving + remaining[insertion:]
    if sources == document.sources:
        return document
    pages = tuple(p for p in document.pages if p.source_id not in ids)
    # Anchor before the next remaining source with pages; otherwise append.
    following = {s.id for s in remaining[insertion:]}
    boundary = next((i for i, p in enumerate(pages) if p.source_id in following), len(pages))
    gathered = tuple(p for s in moving for p in document.pages if p.source_id == s.id)
    return replace(document, sources=sources,
                   pages=pages[:boundary] + gathered + pages[boundary:])


def insert_blank(document, source, index):
    if not 0 <= index <= len(document.pages):
        raise ValueError("Invalid insertion position")
    sources = document.sources
    if source.id not in {s.id for s in sources}:
        sources += (source,)
    page = Page(source.id, 0)
    return replace(document, sources=sources,
                   pages=document.pages[:index] + (page,) + document.pages[index:])
