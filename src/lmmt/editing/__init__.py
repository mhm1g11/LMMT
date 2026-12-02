"""Immutable model edits; elements, geometry and painting live in submodules."""
from dataclasses import replace
from lmmt.document import Annotation, Document


def add_annotation(document: Document, page_id: str, annotation: Annotation):
    for page in document.pages:
        if page.id == page_id:
            return document.replace_page(replace(page, annotations=page.annotations + (annotation,)))
    raise KeyError(page_id)
