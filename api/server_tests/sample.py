"""A small prepared submission, so these tests don't depend on the pipeline or its saved results."""
import json
from pathlib import Path

from openpyxl import Workbook

from tarnfield.contract import Prepared


def fact(id: str, value: str, group: str = "Property", **more) -> dict:
    return {"id": id, "group": group, "label": id.replace("_", " ").capitalize(), "value": value, "state": "verified", "sources": [], **more}


def prepared(id: str, tiv: int | None = 10_000_000, authority: str | None = "Underwriter", action: str = "quote", **more) -> Prepared:
    return Prepared.model_validate({
        "id": id, "insured": "Acme Storage", "business": "Warehousing", "broker": "Hale Brokerage", "broker_contact": "Sam Hale", "effective": "1 Feb 2027",
        "tiv": tiv, "badge": None, "finding": "Nothing unusual.", "files": [{"name": "email.txt", "kind": "covering_note"}, {"name": "values.xlsx", "kind": "schedule"}],
        "facts": [fact("schedule_total", f"${tiv:,}" if tiv else "Not given", headline="$10.0M"), fact("named_insured", "Acme Storage", "Insured"), fact("largest_loss", "$10,000", "Losses"), fact("fein", "00-1", "Insured")],
        "items": [{"id": "roof", "kind": "missing", "title": "Roof year missing", "detail": "Blank", "sources": [], "ask": "When was the roof replaced?"},
                  {"id": "scan", "kind": "unverified", "title": "Page 3 is a scan", "detail": "Read it", "sources": [], "ask": None}],
        "findings": [{"id": "f1", "headline": "Seen before", "detail": "", "link": "likely", "rules": [], "sources": [], "ask": "Is this the same firm?", "quotes_checked": True}],
        "rules": [], "recommendation": {"action": action, "summary": f"{action.capitalize()} it", "because": []}, "authority": authority, "bars": [],
        "email": {"to": "Sam Hale", "subject": "Acme", "intro": "Hi Sam,", "close": "Ines"},
        "steps": [{"at": "2026-12-30T09:13:11Z", "actor": "Code", "text": "Checked", "detail": "", "outcome": "done"}], "calls": [], "guide_version": "4.2", "authority_version": "2.0", **more})


SMALL, LARGE, WAITING, READY, REFERRED, BROKER = "TF-1", "TF-2", "TF-3", "TF-20409", "TF-20402", "TF-20406"


def write_samples(root: Path) -> tuple[Path, Path]:
    samples, seed = root / "samples", root / "seed"
    seed.mkdir(parents=True)
    results = {SMALL: prepared(SMALL), LARGE: prepared(LARGE, 48_200_000, "Senior underwriter", "refer"), READY: prepared(READY),
               REFERRED: prepared(REFERRED, 38_000_000, "Senior underwriter", "refer"), BROKER: prepared(BROKER)}
    for id in (*results, WAITING):
        folder = samples / id
        folder.mkdir(parents=True)
        (folder / "submission.json").write_text(json.dumps({"id": id, "received": "2026-12-30"}))
        (folder / "expected.json").write_text("{}")
        (folder / "email.txt").write_text("Hello")
        book = Workbook()
        book.active.title = "Values"
        book.active.append(["Total", 10_000_000])
        book.save(folder / "values.xlsx")
    for id, result in results.items():
        (seed / f"{id}.json").write_text(result.model_dump_json())
    return samples, seed
