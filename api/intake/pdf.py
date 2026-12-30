"""Rebuilds PDFs page by page. Scripts, attached files, links and anything hidden after the end don't come along."""
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader
from pypdfium2 import raw

from . import limits
from .problems import DAMAGED, PASSWORD, Problem

TOO_MANY_PAGES = f"This submission has more than {limits.MAX_PAGES} pages. Send only the pages an underwriter needs."


def rebuild(source: Path, target: Path) -> int:
    """Writes a clean copy and returns its number of pages. Filled-in form fields become ordinary text on the page."""
    with source.open("rb") as f:
        f.seek(max(0, source.stat().st_size - 4096))
        if b"%%EOF" not in f.read():
            raise Problem(DAMAGED)
    try:
        old = pdfium.PdfDocument(source)
    except pdfium.PdfiumError as e:
        raise Problem(PASSWORD if raw.FPDF_GetLastError() == raw.FPDF_ERR_PASSWORD or "password" in str(e).lower() else DAMAGED) from e
    try:
        if not len(old):
            raise Problem(DAMAGED)
        if len(old) > limits.MAX_PAGES:
            raise Problem(TOO_MANY_PAGES)
        if old.get_formtype():
            old.init_forms()
        for page in old:
            raw.FPDFPage_Flatten(page, raw.FLAT_NORMALDISPLAY)
            while (count := raw.FPDFPage_GetAnnotCount(page)) > 0:
                if not raw.FPDFPage_RemoveAnnot(page, count - 1):
                    break
            page.close()
        new = pdfium.PdfDocument.new()
        new.import_pages(old)
        new.save(target)
        return len(new)
    except pdfium.PdfiumError as e:
        raise Problem(DAMAGED) from e


def text_of(path: Path) -> list[str]:
    """The same reader the pipeline uses, so a file that would stop it is found here, inside the limits."""
    try:
        return [page.extract_text() for page in PdfReader(path).pages]
    except (MemoryError, RecursionError):
        raise
    except Exception as e:
        raise Problem(DAMAGED) from e
