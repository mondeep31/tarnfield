"""Turns what the agent reported into findings, after checking its quotes and its questions for the broker."""
import re

from . import guide, records
from .case import Case
from .contract import Finding, Rule, Source
from .documents import Document, squash
from .investigate import Checked
from .wording import town

COPIED_WORDS = 5
INTERNAL = re.compile(r"\bdeclin|\bour (records|files|notes|system)\b|\b(previous|earlier|past|prior) submission\b|\b(SUB|POL)-\d", re.I)


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9&-]+", text.lower())


def runs(text: str) -> set[tuple[str, ...]]:
    w = words(text)
    return {tuple(w[i:i + COPIED_WORDS]) for i in range(len(w) - COPIED_WORDS + 1)}


def reveals_records(question: str, docs: list[Document]) -> bool:
    """True when a question would tell the broker something only Tarnfield's records say."""
    if INTERNAL.search(question):
        return True
    known, asked = squash(" ".join(d.as_text() for d in docs)).lower(), squash(question).lower()
    for r in records.RECORDS.values():
        names = [r["name"], r["fein"], r["broker"], *(p.split(" (")[0] for p in r["people"])]
        names += [re.sub(r",? (Inc|LLC|Co|Corp)\.?$", "", r["name"])]
        if any(n.lower() in asked and n.lower() not in known for n in names if n):
            return True
        if (runs(question) & runs(r["notes"])) - runs(known):
            return True
    return False


def source_of(ref: str, quote: str, docs: list[Document]) -> Source:
    """The agent cites "file, p. 2", a record id, a guide section or a spreadsheet's name."""
    if ref in records.RECORDS:
        return records.source(ref, quote)
    if ref in guide.SECTIONS:
        return Source(kind="guide", file=ref, label=f"Guide {ref}", quote=quote)
    for doc in docs:
        if doc.sheets and ref == doc.name:
            refs = re.findall(r"\b([A-Z]{1,2}\d+)=", quote)
            sheet = next((name for name, cells in doc.sheets.items() if all(r in cells for r in refs)), next(iter(doc.sheets)))
            return doc.cells(sheet, refs)
        if page := re.fullmatch(re.escape(doc.name) + r", p\. (\d+)", ref):
            return doc.at(int(page[1]), quote)
    return Source(file=ref, label=ref, quote=quote)


def present(checked: list[Checked], docs: list[Document]) -> list[Finding]:
    out = []
    for n, c in enumerate(checked, 1):
        f = c.finding
        ask = f.ask_broker if f.ask_broker and not reveals_records(f.ask_broker, docs) else None
        out.append(Finding(id=f"finding_{n}", headline=f.headline, detail=f.detail, link=f.link, rules=f.rules, sources=[source_of(e.ref, e.quote, docs) for e in f.evidence],
                           ask=ask, quotes_checked=c.verified, problem=c.problem))
    return out


def earlier_decline(findings: list[Finding], case: Case) -> Rule | None:
    """Rule U-05. The agent has to find the link; code confirms that the record it cites really was a recent decline."""
    for f in findings:
        if not f.quotes_checked or "U-05" not in f.rules or f.link == "possible":
            continue
        for s in f.sources:
            when = records.declined_on(s.file) if s.kind == "record" else None
            if when and 0 <= (case.received.year - when.year) * 12 + case.received.month - when.month <= guide.DECLINE_MONTHS:
                record = records.RECORDS[s.file]
                same = next((x.address for x in case.places if x.address in record["addresses"]), None)
                what = f"{record['name']}{f', at the same {town(same)} premises,' if same else ''}"
                return Rule(id="U-05", title=guide.SECTIONS["U-05"][0], result="refer", because=f"{what} was declined in {when:%B %Y}", sources=[s])
    return None
