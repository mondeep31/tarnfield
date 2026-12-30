"""Opens broker files and answers one question for the checker: do these words appear there?"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook
from pypdf import PdfReader


def squash(text: str) -> str:
    """Ignore spacing and curly quotes, and nothing else, when comparing words."""
    text = text.translate(str.maketrans("\u2018\u2019\u201c\u201d\u2013\u2014\u00a0", "''\"\"-- "))
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class Document:
    name: str
    path: Path
    pages: list[str] = field(default_factory=list)
    sheets: dict[str, dict[str, object]] = field(default_factory=dict)

    def says(self, quote: str, page: int) -> bool:
        return bool(squash(quote)) and 1 <= page <= len(self.pages) and squash(quote) in squash(self.pages[page - 1])

    @property
    def readable(self) -> bool:
        """False for a scan with no text layer. Its quotes can't be checked by code."""
        return bool(self.sheets) or all(p.strip() for p in self.pages)

    def as_text(self) -> str:
        if self.sheets:
            return "\n".join(f'Sheet "{name}"\n' + _grid(cells) for name, cells in self.sheets.items())
        return "\n\n".join(f"[Page {i}]\n{p}" for i, p in enumerate(self.pages, 1))


def _grid(cells: dict[str, object]) -> str:
    rows: dict[int, list[str]] = {}
    for ref, value in cells.items():
        rows.setdefault(int(re.sub(r"\D", "", ref)), []).append(f"{ref}={value}")
    return "\n".join(" | ".join(r) for _, r in sorted(rows.items()))


def open_document(path: Path) -> Document:
    doc = Document(path.name, path)
    match path.suffix.lower():
        case ".xlsx":
            for ws in load_workbook(path, data_only=True):
                doc.sheets[ws.title] = {c.coordinate: c.value for row in ws.iter_rows() for c in row if c.value is not None}
        case ".pdf":
            doc.pages = [p.extract_text() for p in PdfReader(path).pages]
        case ".txt":
            doc.pages = [path.read_text()]
        case other:
            raise ValueError(f"{path.name}: can't open {other or 'a file with no extension'}")
    return doc


def open_folder(folder: Path) -> list[Document]:
    return [open_document(p) for p in sorted(folder.iterdir()) if p.suffix.lower() in {".xlsx", ".pdf", ".txt"}]
