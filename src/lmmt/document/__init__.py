"""Immutable document snapshots with stable identity and no PDF dependencies."""
from dataclasses import dataclass, field, replace, asdict
from pathlib import Path
from uuid import uuid4
import json


def new_id():
    return str(uuid4())


@dataclass(frozen=True)
class SourceReference:
    original_path: Path
    pdf_path: Path
    id: str = field(default_factory=new_id)

    def __post_init__(self):
        if not self.id:
            raise ValueError("Source ID required")
        for name in ("original_path", "pdf_path"):
            object.__setattr__(self, name, Path(getattr(self, name)).resolve())


@dataclass(frozen=True)
class Annotation:
    kind: str
    payload_json: str = "{}"
    id: str = field(default_factory=new_id)

    def __post_init__(self):
        if not self.id or not self.kind:
            raise ValueError("Annotation ID and kind required")
        json.loads(self.payload_json)


@dataclass(frozen=True)
class Page:
    source_id: str
    source_page_index: int
    id: str = field(default_factory=new_id)
    rotation: int = 0
    annotations: tuple[Annotation, ...] = ()
    # Names of the source PDF's own form fields removed from this page: deleted, or taken
    # over by an editable field element.
    hidden_fields: tuple[str, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "hidden_fields", tuple(str(n) for n in self.hidden_fields))
        if not self.id or not self.source_id:
            raise ValueError("Page and source IDs required")
        if type(self.source_page_index) is not int or self.source_page_index < 0:
            raise ValueError("Page index must be a nonnegative integer")
        if type(self.rotation) is not int or self.rotation % 90:
            raise ValueError("Rotation must be an integer multiple of 90")
        object.__setattr__(self, "rotation", self.rotation % 360)
        object.__setattr__(self, "annotations", tuple(self.annotations))
        if len({a.id for a in self.annotations}) != len(self.annotations):
            raise ValueError("Duplicate annotation IDs")


NUMBER_FORMATS = ("{page}", "{page} of {total}", "Page {page}", "Page {page} of {total}")
NUMBER_POSITIONS = ("bottom-center", "bottom-right", "bottom-left",
                    "top-center", "top-right", "top-left")


@dataclass(frozen=True)
class PageNumbers:
    """Numbers follow the exported page order, so they survive reordering."""
    format: str = "{page}"
    position: str = "bottom-center"
    start: int = 1
    skip_first: bool = False
    size: float = 11

    def __post_init__(self):
        if self.format not in NUMBER_FORMATS or self.position not in NUMBER_POSITIONS:
            raise ValueError("Unknown page-number format or position")
        if type(self.start) is not int or not 0 <= self.start <= 999999:
            raise ValueError("Starting number must be 0..999999")
        if type(self.skip_first) is not bool:
            raise ValueError("skip_first must be a boolean")
        if type(self.size) not in (int, float) or not 4 <= self.size <= 72:
            raise ValueError("Page-number size must be 4..72")


@dataclass(frozen=True)
class Watermark:
    text: str
    color: str = "#808080"
    opacity: float = .25
    diagonal: bool = True

    def __post_init__(self):
        if not isinstance(self.text, str) or not self.text.strip() or len(self.text) > 100:
            raise ValueError("Watermark text must have 1..100 characters")
        if not (isinstance(self.color, str) and len(self.color) == 7 and self.color[0] == "#"
                and all(c in "0123456789abcdefABCDEF" for c in self.color[1:])):
            raise ValueError("Invalid watermark colour")
        if type(self.opacity) not in (int, float) or not 0 < self.opacity <= 1:
            raise ValueError("Watermark opacity must be above zero and at most one")
        if type(self.diagonal) is not bool:
            raise ValueError("diagonal must be a boolean")


@dataclass(frozen=True)
class FormValue:
    """The value typed or chosen for one fillable field of a source PDF.

    Text and choice fields hold their text; tick boxes and radio buttons hold the PDF
    state name, such as "/Yes" or "/Off". Values belong to the source, so duplicated
    pages share them, as they would in any PDF viewer."""
    source_id: str
    name: str
    value: str

    def __post_init__(self):
        if not self.source_id or not isinstance(self.name, str) or not self.name:
            raise ValueError("Form values need a source and a field name")
        if not isinstance(self.value, str):
            raise ValueError("Form values are text")


@dataclass(frozen=True)
class Document:
    sources: tuple[SourceReference, ...] = ()
    pages: tuple[Page, ...] = ()
    id: str = field(default_factory=new_id)
    page_numbers: PageNumbers | None = None
    watermark: Watermark | None = None
    form_values: tuple[FormValue, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "form_values", tuple(self.form_values))
        object.__setattr__(self, "sources", tuple(self.sources))
        object.__setattr__(self, "pages", tuple(self.pages))
        source_ids = {s.id for s in self.sources}
        if not self.id or len(source_ids) != len(self.sources):
            raise ValueError("Document ID required; source IDs must be unique")
        if len({p.id for p in self.pages}) != len(self.pages):
            raise ValueError("Page IDs must be unique")
        if any(p.source_id not in source_ids for p in self.pages):
            raise ValueError("Unknown source reference")
        keys = [(v.source_id, v.name) for v in self.form_values]
        if len(set(keys)) != len(keys):
            raise ValueError("One value per form field")

    def form_values_for(self, source_id):
        return {v.name: v.value for v in self.form_values if v.source_id == source_id}

    def set_form_value(self, source_id, name, value):
        if source_id not in {s.id for s in self.sources}:
            raise KeyError(source_id)
        kept = tuple(v for v in self.form_values if (v.source_id, v.name) != (source_id, name))
        return replace(self, form_values=kept + (FormValue(source_id, name, value),))

    def add_source(self, source: SourceReference, page_count: int):
        if type(page_count) is not int or page_count < 0:
            raise ValueError("Page count must be a nonnegative integer")
        return replace(self, sources=self.sources + (source,),
                       pages=self.pages + tuple(Page(source.id, i) for i in range(page_count)))

    def reorder(self, page_ids):
        ids = tuple(page_ids)
        lookup = {p.id: p for p in self.pages}
        if len(ids) != len(lookup) or set(ids) != set(lookup):
            raise ValueError("Order must contain each page ID exactly once")
        return replace(self, pages=tuple(lookup[i] for i in ids))

    def replace_page(self, page: Page):
        if page.id not in {p.id for p in self.pages}:
            raise KeyError(page.id)
        return replace(self, pages=tuple(page if p.id == page.id else p for p in self.pages))

    def rotate(self, page_id: str, degrees: int):
        if type(degrees) is not int or degrees % 90:
            raise ValueError("Rotation must be an integer multiple of 90")
        for page in self.pages:
            if page.id == page_id:
                return self.replace_page(replace(page, rotation=page.rotation + degrees))
        raise KeyError(page_id)

    def number_label(self, index, total):
        """Page-number text for output position index of total, or None."""
        numbers = self.page_numbers
        if numbers is None or (numbers.skip_first and index == 0):
            return None
        skipped = 1 if numbers.skip_first else 0
        return numbers.format.format(page=numbers.start+index-skipped,
                                     total=numbers.start+total-1-skipped)

    def decorations(self, index, total):
        """(page-number label, PageNumbers, Watermark) for one output page, or ()."""
        label = self.number_label(index, total)
        if label is None and self.watermark is None:
            return ()
        return (label, self.page_numbers if label is not None else None, self.watermark)

    def to_dict(self):
        data = asdict(self)
        data["sources"] = [dict(id=s.id, original_path=str(s.original_path),
                                pdf_path=str(s.pdf_path)) for s in self.sources]
        return {"schema_version": 1, **data}

    @classmethod
    def from_dict(cls, data):
        if data.get("schema_version") != 1:
            raise ValueError("Unsupported document schema")
        numbers, watermark = data.get("page_numbers"), data.get("watermark")
        return cls(id=data["id"],
                   page_numbers=PageNumbers(**numbers) if numbers else None,
                   watermark=Watermark(**watermark) if watermark else None,
                   form_values=tuple(FormValue(**v) for v in data.get("form_values", ())),
                   sources=tuple(SourceReference(**s) for s in data["sources"]),
                   pages=tuple(Page(**{**p, "annotations": tuple(Annotation(**a)
                               for a in p["annotations"])}) for p in data["pages"]))


def restore_edits(document, source, edits):
    """Put elements and settings saved by LMPT! back onto a freshly added source.

    edits is (page elements by source page index, settings dict) or None. Document-wide
    page numbers or a watermark are only taken when the document has none yet."""
    if not edits:
        return document
    elements, settings = edits
    pages = tuple(replace(page, annotations=page.annotations + tuple(elements.get(page.source_page_index, ())))
                  if page.source_id == source.id else page for page in document.pages)
    document = replace(document, pages=pages)
    try:
        numbers, watermark = settings.get("page_numbers"), settings.get("watermark")
        if numbers and document.page_numbers is None:
            document = replace(document, page_numbers=PageNumbers(**numbers))
        if watermark and document.watermark is None:
            document = replace(document, watermark=Watermark(**watermark))
    except (TypeError, ValueError, AttributeError):
        pass
    return document
