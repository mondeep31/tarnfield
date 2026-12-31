"""Opens broker files and finds words in them. Everything arrives as PDF, XLSX or plain text."""
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pypdfium2
from openpyxl import load_workbook
from pypdf import PdfReader

from .contract import DocKind, Source

NAMES: dict[str, str] = {"application": "Application", "schedule": "Schedule", "loss_runs": "Loss runs", "covering_note": "Covering note"}
FEW_LETTERS = 40  # A page with fewer is a picture, perhaps with a stamp or page number typed on it
CELL = re.compile(r"\b[A-Z]{1,3}\d+=")


def squash(text: str) -> str:
    """Ignore spacing and curly quotes, and nothing else, when comparing words."""
    text = text.translate(str.maketrans("\u2018\u2019\u201c\u201d\u2013\u2014\u00a0", "''\"\"-- "))
    return re.sub(r"\s+", " ", text).strip()


def windows(text: str, size: int) -> list[str]:
    """Every run of `size` lines, as one line each."""
    lines = [line for line in text.splitlines() if line.strip()]
    return [squash(" ".join(lines[i:i + size])) for i in range(len(lines) - size + 1)]


@dataclass
class Document:
    name: str
    path: Path
    pages: list[str] = field(default_factory=list)  # A spreadsheet has one page for each sheet
    layouts: list[str] = field(default_factory=list)  # The same PDF pages with words kept in line across the page
    sheets: dict[str, dict[str, object]] = field(default_factory=dict)
    second_readings: dict[int, list[str]] = field(default_factory=dict)  # What OCR read on each scanned page
    kind: DocKind = "other"
    title: str = ""
    arrived: date | None = None  # Set when it came with a later reply from the broker

    def __post_init__(self) -> None:
        self.title = self.title or self.name

    def texts(self, page: int) -> list[str]:
        return [pages[page - 1] for pages in (self.pages, self.layouts) if 1 <= page <= len(pages)]

    def says(self, quote: str, page: int) -> bool:
        return bool(squash(quote)) and any(squash(quote) in squash(t) for t in self.texts(page))

    def line(self, quote: str, page: int) -> str:
        """The whole printed line around a quote, so that a clipped quote can't hide the rest of an answer."""
        return next((w for t in self.texts(page) for w in windows(t, 1) if squash(quote) in w), quote)

    def wrapped(self, quote: str, page: int) -> str:
        """The quote and the printed line after it, for an answer that runs on to a second line."""
        return next((w for t in self.texts(page) for w in reversed(windows(t, 2)) if squash(quote) in w), quote)

    @property
    def scans(self) -> list[int]:
        """Pages with little or no text of their own."""
        if self.path.suffix.lower() != ".pdf":
            return []
        return [n for n, text in enumerate(self.pages, 1) if len(re.findall(r"\w", text)) < FEW_LETTERS]

    def as_text(self) -> str:
        names = list(self.sheets) or [None] * len(self.pages)
        return "\n\n".join(f"[Page {n}{f', sheet "{name}"' if name else ''}]\n{text}" for n, (name, text) in enumerate(zip(names, self.pages), 1))

    def at(self, page: int, quote: str = "") -> Source:
        if self.sheets:
            names = list(self.sheets)
            return self.cells(names[page - 1] if 1 <= page <= len(names) else names[0], [ref[:-1] for ref in CELL.findall(quote)])
        where = f", p. {page}" if self.path.suffix.lower() == ".pdf" else ""
        return Source(file=self.name, label=self.title + where, page=page, quote=quote)

    def cells(self, sheet: str, refs: list[str]) -> Source:
        shown = ", ".join(refs) if len(refs) <= 3 else f"{refs[0]} to {refs[-1]}"
        return Source(file=self.name, label=f"{self.title}, {shown}" if refs else self.title, sheet=sheet, cells=refs)


def name_them(docs: list[Document]) -> None:
    """"Schedule" is enough when there is one. Two of a kind are told apart by file name."""
    for d in docs:
        note = d.kind == "covering_note"  # A reply is not a second covering note
        alone = sum(x.kind == d.kind and (not note or bool(x.arrived) == bool(d.arrived)) for x in docs) == 1
        d.title = ("Broker's reply" if note and d.arrived else NAMES[d.kind]) if d.kind in NAMES and alone else d.name


def _grid(cells: dict[str, object]) -> str:
    rows: dict[int, list[str]] = {}
    for ref, value in cells.items():
        rows.setdefault(int(re.sub(r"\D", "", ref)), []).append(f"{ref}={value}")
    return "\n".join(" | ".join(r) for _, r in sorted(rows.items()))


def _open_pdf(doc: Document) -> None:
    reader = PdfReader(doc.path)
    if reader.get_fields():  # Typed answers in a form are not part of the page's text until the form is flattened.
        doc.pages = _flattened(doc.path)
        return
    doc.pages = [p.extract_text() for p in reader.pages]
    for page in reader.pages:
        try:
            doc.layouts.append(page.extract_text(extraction_mode="layout"))
        except Exception:  # pypdf's layout mode fails in many ways on unusual fonts. The plain text is enough to go on.
            doc.layouts.append("")


def _flattened(path: Path) -> list[str]:
    pdf = pypdfium2.PdfDocument(path)
    try:
        pdf.init_forms()
        texts = []
        for n in range(len(pdf)):
            pdf[n].flatten()
            texts.append(pdf[n].get_textpage().get_text_range())
        return texts
    finally:
        pdf.close()


def open_document(path: Path) -> Document:
    doc = Document(path.name, path)
    match path.suffix.lower():
        case ".xlsx":
            for ws in load_workbook(path, data_only=True).worksheets:
                doc.sheets[ws.title] = {c.coordinate: c.value for row in ws.iter_rows() for c in row if c.value is not None}
            doc.pages = [_grid(cells) for cells in doc.sheets.values()]
        case ".pdf":
            _open_pdf(doc)
        case ".txt":
            doc.pages = [path.read_text(errors="replace")]
        case other:
            raise ValueError(f"{path.name}: can't open {other or 'a file with no extension'}")
    return doc


def open_folder(folder: Path) -> list[Document]:
    return [open_document(p) for p in sorted(folder.iterdir()) if p.suffix.lower() in {".xlsx", ".pdf", ".txt"}]
