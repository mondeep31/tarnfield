"""Turns Word files into text, with tables as rows. Walks the XML itself because python-docx skips form fields and text boxes."""
from pathlib import Path

import docx
from docx.oxml.ns import qn

from .problems import DAMAGED, Problem

SKIPPED = {qn("w:del"), qn("w:moveFrom"), "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"}  # Deleted text, and copies
BLOCKS, ROW, CELL, TABLE = {qn("w:p")}, qn("w:tr"), qn("w:tc"), qn("w:tbl")


def _inline(node) -> str:
    if node.tag in SKIPPED:
        return ""
    if node.tag == qn("w:t"):
        return node.text or ""
    if node.tag in (qn("w:br"), qn("w:cr")):
        return "\n"
    if node.tag == qn("w:tab"):
        return "\t" if node.getparent().tag == qn("w:r") else ""
    return "".join(_inline(child) for child in node)


def _lines(node) -> list[str]:
    lines = []
    for child in node:
        if child.tag in SKIPPED:
            continue
        if child.tag in BLOCKS:
            lines.append(_inline(child).strip())
        elif child.tag == TABLE:
            for row in child.iter(ROW):
                cells = [" ".join(filter(None, _lines(cell))) for cell in row.iter(CELL)]
                lines.append(" | ".join(cells))
        else:
            lines += _lines(child)
    return lines


def to_text(source: Path) -> str:
    try:
        document = docx.Document(str(source))
        body = _lines(document.element.body)
        headers = [line for s in document.sections for part in (s.header, s.footer) if not part.is_linked_to_previous for line in _lines(part._element)]
        pictures = sum(rel.reltype.endswith("/image") for rel in document.part.rels.values())
    except (MemoryError, RecursionError):
        raise
    except Exception as e:
        raise Problem(DAMAGED) from e
    text = "\n".join(filter(None, [*dict.fromkeys(headers), *body])).strip()
    if len(text) < 200 and pictures:
        raise Problem("This Word file holds pictures instead of text. Send the pictures, or save it as a PDF.")
    if not text:
        raise Problem("This file is empty.")
    # Said openly, so that nobody takes the text for the whole document.
    return text + (f"\n\n[Pictures in this Word file that were not read: {pictures}]" if pictures else "")
