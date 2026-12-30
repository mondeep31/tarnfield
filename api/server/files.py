"""The broker's original files, and the records and guide sections that sources point to."""
import json
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from openpyxl.utils.cell import coordinate_from_string

from tarnfield import guide
from tarnfield.documents import open_document

from .errors import need

SUFFIXES = {".xlsx", ".pdf", ".txt"}
RECORDS = Path(guide.__file__).parent / "standins" / "policy_system.json"
LABELS = {"fein": "FEIN"}


def names_in(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES)


def find(samples: Path, submission: str, allowed: list[str], name: str) -> Path:
    """`allowed` comes from the database, so nothing the caller types ever becomes part of a path unchecked."""
    path = samples / submission / name if name in allowed else None
    need(path and path.is_file(), 404, "There is no file with this name in the submission.")
    return path


@lru_cache(maxsize=32)
def sheets(path: Path) -> dict:
    need(path.suffix.lower() == ".xlsx", 404, "This file is not a spreadsheet.")
    found = []
    for name, cells in open_document(path).sheets.items():
        rows: dict[int, list[dict]] = {}
        for ref, value in cells.items():
            shown = value.isoformat() if isinstance(value, (date, datetime)) else value if isinstance(value, (int, float, str, bool)) else str(value)
            rows.setdefault(coordinate_from_string(ref)[1], []).append({"ref": ref, "value": shown})
        found.append({"name": name, "rows": [{"row": n, "cells": cells} for n, cells in sorted(rows.items())]})
    return {"sheets": found}


def reference(ref: str) -> dict:
    if ref in guide.SECTIONS:
        title, text = guide.SECTIONS[ref]
        source = f"Authority table {guide.AUTHORITY_VERSION}" if ref.startswith("A-") else f"Appetite guide {guide.VERSION}"
        return {"ref": ref, "title": title, "lines": [["Source", source], ["Section", ref], ["Text", text]]}
    entry = next((r for r in json.loads(RECORDS.read_text()) if r["id"] == ref), None)
    need(entry, 404, "There is no record or guide section with this number.")
    lines = [[LABELS.get(k, k.replace("_", " ").capitalize()), "; ".join(map(str, v)) if isinstance(v, list) else str(v)] for k, v in entry.items() if k != "id"]
    return {"ref": ref, "title": entry["name"], "lines": lines}
