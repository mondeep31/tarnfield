"""Code that checks what the model read. No model runs here.

A value is only `verified` if its quote is on the page the model named AND the quote contains the value.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from .documents import Document, squash
from .schema import Application, CoveringNote, LossRuns, Quoted, ScheduleLayout

State = Literal["verified", "unverified", "missing"]


@dataclass
class Fact:
    id: str
    value: str | int | date | None
    state: State
    file: str
    where: str  # "p. 2" or "K13"
    quote: str = ""
    problem: str = ""


@dataclass
class Location:
    row: int
    address: str
    occupancy: str
    year_built: int | None
    roof_year: int | None
    sprinklered: bool | None
    total: int
    cold_storage: bool


@dataclass
class LossLine:
    date: date
    description: str
    paid: int
    reserved: int
    open: bool
    fact: Fact

    @property
    def incurred(self) -> int:
        return self.paid + self.reserved


def numbers(text: str) -> set[int]:
    return {int(n.replace(",", "")) for n in re.findall(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?![\d,])|(?<![\d.,])\d+(?![\d,])", text)}


def dates(text: str) -> set[date]:
    found = set()
    for pattern, fmt in [(r"\d{1,2}/\d{1,2}/\d{4}", "%m/%d/%Y"), (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"), (r"\d{1,2} [A-Z][a-z]{2} \d{4}", "%d %b %Y"), (r"[A-Z][a-z]+ \d{1,2}, \d{4}", "%B %d, %Y")]:
        for hit in re.findall(pattern, text):
            try:
                found.add(datetime.strptime(hit, fmt).date())
            except ValueError:
                pass
    return found


def check(id: str, q: Quoted, doc: Document, kind: Literal["text", "number", "date", "claim"] = "text") -> Fact:
    """`claim` is for a yes/no reading of a sentence. Code can prove the sentence is there, not what it means."""
    fact = Fact(id, None, "missing", doc.name, f"p. {q.page}", q.quote or "")
    if q.value is None or not q.value.strip():
        return fact
    fact.value, fact.state = q.value.strip(), "unverified"
    if kind == "number":
        digits = re.sub(r"[$,\s]", "", fact.value)
        if not digits.isdigit():
            fact.problem = "Not a whole number"
            return fact
        fact.value = int(digits)
    if kind == "date":
        try:
            fact.value = date.fromisoformat(fact.value)
        except ValueError:
            fact.problem = "Not a date"
            return fact
    if not q.quote or not doc.says(q.quote, q.page):
        fact.problem = "These words are not on that page"
        return fact
    inside = {
        "text": lambda: squash(str(fact.value)).lower() in squash(q.quote).lower(),
        "number": lambda: fact.value in numbers(q.quote),
        "date": lambda: fact.value in dates(q.quote),
        "claim": lambda: True,
    }[kind]()
    if inside:
        fact.state = "verified"
    else:
        fact.problem = "The quote is real but does not contain this value"
    return fact


def application(a: Application, doc: Document) -> dict[str, Fact]:
    kinds = {"effective_date": "date", "location_count": "number", "total_insured_value": "number", "ammonia_refrigeration": "claim", "operations": "claim"}
    return {name: check(name, getattr(a, name), doc, kinds.get(name, "text")) for name in Application.model_fields}


def note(n: CoveringNote, doc: Document) -> dict[str, Fact]:
    kinds = {"target_premium": "number", "says_no_open_claims": "claim"}
    return {name: check(name, getattr(n, name), doc, kinds.get(name, "text")) for name in CoveringNote.model_fields}


def loss_runs(l: LossRuns, doc: Document) -> tuple[dict[str, Fact], list[LossLine], dict[int, int], list[str]]:
    facts = {"loss_runs_insured": check("loss_runs_insured", l.insured, doc), "valued": check("valued", l.valued, doc, "date")}
    lines, premiums, problems = [], {}, []
    for i, x in enumerate(l.losses, 1):
        fact = Fact(f"loss_{i}", x.paid + x.reserved, "unverified", doc.name, f"p. {x.page}", x.quote)
        try:
            day = date.fromisoformat(x.date)
        except ValueError:
            problems.append(f"Loss {i}: {x.date} is not a date")
            continue
        if not doc.says(x.quote, x.page):
            fact.problem = "These words are not on that page"
        elif not {x.paid, x.reserved} <= numbers(x.quote) or day not in dates(x.quote):
            fact.problem = "The line does not contain these amounts and date"
        elif x.open != bool(re.search(r"\bopen\b", x.quote, re.I)):
            fact.problem = "The line's open or closed status does not match"
        else:
            fact.state = "verified"
        if fact.problem:
            problems.append(f"Loss {i}: {fact.problem}")
        lines.append(LossLine(day, x.description, x.paid, x.reserved, x.open, fact))
    # A dropped or invented loss shows up here, where checking each line alone would miss it.
    printed = next((numbers(row) for page in doc.pages for row in page.splitlines() if re.match(r"\s*total\b", row, re.I)), None)
    if printed is None:
        problems.append("No printed total to check the losses against")
    elif not {sum(x.paid for x in lines), sum(x.reserved for x in lines)} <= printed:
        problems.append("The losses do not add up to the printed total")
    for p in l.premiums:
        if doc.says(p.quote, p.page) and {p.year, p.premium} <= numbers(p.quote):
            premiums[p.year] = p.premium
        else:
            problems.append(f"Premium for {p.year}: not found on the page")
    return facts, lines, premiums, problems


def schedule(s: ScheduleLayout, doc: Document) -> tuple[list[Location], Fact, list[str]]:
    """Reads the cells the model pointed at, then checks the arithmetic."""
    cells, problems, out = doc.sheets.get(s.sheet), [], []
    empty = Fact("schedule_total", None, "missing", doc.name, "")
    if cells is None:
        return [], empty, [f'There is no sheet called "{s.sheet}"']

    def money(ref: str) -> int:
        value = cells.get(ref)
        if value is None:
            return 0
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            problems.append(f"{ref} should be an amount but says {value!r}")
            return 0
        return round(value)

    def year(ref: str) -> int | None:
        value = cells.get(ref)
        if value is None:
            return None
        if isinstance(value, (int, float)) and 1800 <= value <= 2100:
            return int(value)
        problems.append(f"{ref} should be a year but says {value!r}")
        return None

    for r in sorted(set(s.location_rows)):
        parts, total = sum(money(f"{c}{r}") for c in (s.building, s.contents, s.business_income)), money(f"{s.total}{r}")
        if not cells.get(f"{s.address}{r}"):
            problems.append(f"Row {r} has no address")
        if parts != total:
            problems.append(f"Row {r}: the parts add up to {parts:,}, but {s.total}{r} says {total:,}")
        spk = str(cells.get(f"{s.sprinklered}{r}", "")).strip().upper()[:1]
        out.append(Location(r, str(cells.get(f"{s.address}{r}", "")), str(cells.get(f"{s.occupancy}{r}", "")), year(f"{s.year_built}{r}"), year(f"{s.roof_year}{r}"),
                            {"Y": True, "N": False}.get(spk), total, r in s.cold_storage_rows))
    # An address outside the chosen rows means the model may have skipped a location.
    for ref, value in cells.items():
        r = int(re.sub(r"\D", "", ref))
        if ref == f"{s.address}{r}" and r not in s.location_rows and re.match(r"\d+ ", str(value)):
            problems.append(f"Row {r} looks like a location but was left out: {value}")
    added = sum(x.total for x in out)
    if s.total_row is None:
        return out, Fact("schedule_total", added, "unverified", doc.name, f"{s.total}, added up", problem="No printed total"), problems
    ref = f"{s.total}{s.total_row}"
    fact = Fact("schedule_total", added, "verified", doc.name, ref)
    if added != money(ref):
        fact.state, fact.problem = "unverified", f"The locations add up to {added:,}, but {ref} says {money(ref):,}"
        problems.append(fact.problem)
    return out, fact, problems
