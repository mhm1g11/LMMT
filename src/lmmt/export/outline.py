"""Carry each source PDF's bookmarks into the saved file, pointing at the pages kept."""


def copy_outlines(writer, outputs, readers):
    """outputs: [(written page, Page)]. Bookmarks to removed pages are left out; their
    children move up so nothing below them is lost."""
    first, order = {}, []
    for number, (_, page) in enumerate(outputs):
        first.setdefault((page.source_id, page.source_page_index), number)
        if page.source_id not in order:
            order.append(page.source_id)

    for source_id in order:
        reader = readers[source_id]
        try:
            entries = reader.outline
        except Exception:
            continue  # A damaged outline must never stop a save.

        def add(items, parent):
            last = parent
            for entry in items:
                if isinstance(entry, list):
                    add(entry, last)
                    continue
                try:
                    index = reader.get_destination_page_number(entry)
                    title = str(entry.title or "").strip()
                except Exception:
                    continue
                target = first.get((source_id, index))
                if target is None or not title:
                    last = parent
                    continue
                last = writer.add_outline_item(title=title, page_number=target, parent=parent)
        try:
            add(entries, None)
        except Exception:
            continue
