"""A second, separate reading of scanned pages. The model reads the picture; this gives code something to check it against."""
import asyncio
from collections.abc import Callable
from pathlib import Path

import pypdfium2
import pytesseract

from .documents import Document
from .steps import StepLog
from .wording import count

ReadPage = Callable[[Path, int], list[str]]

DOTS_PER_INCH = 300
MOST_PIXELS = 5000  # On the longer side. Keeps a huge page from using all the memory
SECONDS = 60


def tesseract(path: Path, page: int) -> list[str]:
    """Reads the page twice: once finding columns and turned pages, once straight across so that table rows stay whole."""
    pdf = pypdfium2.PdfDocument(path)
    try:
        sheet = pdf[page - 1]
        image = sheet.render(scale=min(DOTS_PER_INCH / 72, MOST_PIXELS / max(sheet.get_size()))).to_pil()
    finally:
        pdf.close()
    return [pytesseract.image_to_string(image, config=f"--psm {mode}", timeout=SECONDS) for mode in (1, 6)]


def installed() -> ReadPage | None:
    try:
        pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError:
        return None
    return tesseract


async def read_scans(docs: list[Document], read_page: ReadPage | None, log: StepLog) -> None:
    scans = [(d, n) for d in docs for n in d.scans]
    if not scans:
        return
    if read_page is None:
        await log.add("Code", "Could not read the scans a second time", "The text reader is not installed, so a person has to check scanned values", "flag")
        return
    unread = 0
    for doc, page in scans:
        try:
            doc.second_readings[page] = await asyncio.to_thread(read_page, doc.path, page)
        except (RuntimeError, pytesseract.TesseractError, pypdfium2.PdfiumError):  # RuntimeError is how pytesseract reports a timeout.
            unread += 1
    await log.add("Code", f"Read {count(len(scans), 'scanned page')} a second time", f"{count(unread, 'page')} could not be read" if unread else "To check what the model reads", "flag" if unread else "done")
