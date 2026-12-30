"""The broker's original files, and the records and guide sections that sources point to."""
import json
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from openpyxl.utils.cell import coordinate_from_string

from tarnfield import guide
from tarnfield.documents import open_document

from .errors import need
from .settings import Settings

TYPES = {".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
RECORDS = Path(guide.__file__).parent / "standins" / "policy_system.json"
LABELS = {"fein": "FEIN"}
# If a browser is ever talked into showing a file as a page, it gets no scripts, no forms and no access to this site.
SANDBOX = {"Content-Security-Policy": "sandbox; default-src 'none'", "Cross-Origin-Resource-Policy": "same-origin"}


def names_in(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() in TYPES)


def folder_of(settings: Settings, submission: str, upload: UUID | None) -> Path:
    return settings.uploads / str(upload) if upload else settings.samples / submission


def find(folder: Path, allowed: list[str], name: str) -> Path:
    """`allowed` comes from the database, so nothing the caller types becomes part of a path unchecked."""
    path = folder / name if name in allowed else None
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
