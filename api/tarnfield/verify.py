"""Code that checks what the model read. No model runs here.

A value is only `verified` if the printed words behind it are on the page the model named AND they contain the value.
On a scan, "printed words" means what a second, separate reading found there.
"""
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from pydantic import BaseModel

from .contract import Source
from .documents import CELL, Document, squash
from .evidence import SCAN, SCAN_DIFFERS, amounts, dates, find, numbers, same_text, supports
from .schema import Loss, LossRuns, Quoted
from .wording import dollars, join, show

State = Literal["verified", "unverified", "missing"]
Kind = Literal["text", "number", "date", "yes_no", "claim"]

KINDS: dict[str, Kind] = {
    "effective_date": "date", "valued": "date", "hood_serviced": "date",
    "location_count": "number", "total_insured_value": "number", "target_premium": "number", "alcohol_receipts_share": "number",
    "hood_suppression": "yes_no", "dust_hazard_analysis": "yes_no", "commercial_cooking": "yes_no", "combustible_dust": "yes_no", "sells_alcohol": "yes_no",
    "operations": "claim", "ammonia_refrigeration": "claim", "says_no_open_claims": "claim",
}
NOTHING_REPORTED = r"\bno (known |reported |prior )?(losses|claims)\b"


@dataclass
class Fact:
    id: str
    value: str | int | date | None = None
    state: State = "missing"
    problem: str = ""
    sources: list[Source] = field(default_factory=list)
    ask: str | None = None  # For the broker, when only they can settle it

    @property
    def on_scan(self) -> bool:
        return self.problem in (SCAN, SCAN_DIFFERS)


@dataclass
class LossLine:
    date: date
    description: str
    incurred: int
    reserved: int
    open: bool
    fact: Fact


@dataclass
class Losses:
    lines: list[LossLine]
    premiums: dict[int, int]
    incurred: Fact
    premium_problem: str = ""


def typed(value: str, kind: Kind) -> tuple[str | int | date, str]:
    """The value in its own type, and what is wrong with it if it can't be read as one."""
    if kind == "number":
        digits = re.sub(r"[$%,\s]", "", value)
        return (int(digits), "") if digits.isdecimal() else (value, "This should be a whole number")
    if kind == "date":
        try:
            return date.fromisoformat(value), ""
        except ValueError:
            return value, "This should be a date"
    if kind == "yes_no":
        return value.lower(), "" if value.lower() in ("yes", "no") else "This should be a yes or no"
    return value, ""


def runs_on(value: str, quote: str, wrapped: str) -> bool:
    """An answer that starts inside the quote and finishes on the next printed line."""
    value, quote, wrapped = (squash(t).lower() for t in (value, quote, wrapped))
    start, at = wrapped.find(quote), wrapped.find(value)
    return 0 <= start <= at < start + len(quote)


def check(id: str, q: Quoted, doc: Document) -> Fact:
    """`claim` is for a reading of a sentence. Code can prove the sentence is there, not what it means."""
    kind = KINDS.get(id, "text")
    printed, trouble = find(q.quote, q.page, doc)
    fact = Fact(id, sources=[doc.at(q.page, q.quote if printed else "")])
    if q.value is None or not q.value.strip():
        return fact
    fact.state = "unverified"
    fact.value, fact.problem = typed(q.value.strip(), kind)
    fact.problem = fact.problem or trouble
    if fact.problem:
        return fact
    scanned = q.page in doc.scans
    inside = {
        "text": lambda: same_text(str(fact.value), printed, scanned) or (not scanned and runs_on(str(fact.value), printed, doc.wrapped(q.quote, q.page))),
        "number": lambda: fact.value in numbers(printed),
        "date": lambda: fact.value in dates(printed),
        "yes_no": lambda: supports(id, fact.value, printed if scanned else doc.line(q.quote, q.page)),
        "claim": lambda: True,
    }[kind]()
    if inside:
        fact.state = "verified"
    else:
        fact.problem = SCAN_DIFFERS if scanned else "The document doesn't clearly say this"
    return fact


def each(shape: type[BaseModel], answer: BaseModel, doc: Document) -> dict[str, Fact]:
    return {name: check(name, getattr(answer, name), doc) for name in quoted(shape)}


def quoted(shape: type[BaseModel]) -> list[str]:
    return [name for name, f in shape.model_fields.items() if f.annotation is Quoted]


def merge(facts: list[Fact], first_wins: bool = False) -> Fact:
    """The same fact from two documents of one kind. When they disagree, neither is used quietly."""
    given = [f for f in facts if f.value is not None]
    if not given:
        return facts[0]
    best = next((f for f in given if f.state == "verified"), given[0])
    if first_wins or len({str(f.value).lower() for f in given}) == 1:
        return best
    said = join([f"{f.sources[0].file} says {show(f.value)}" for f in given])
    return Fact(best.id, best.value, "unverified", f"Two documents disagree: {said}", [s for f in given for s in f.sources], ask=f"We have two versions that disagree: {said}. Please tell us which is right.")


def loss_line(id: str, x: Loss, doc: Document) -> LossLine:
    """Raises ValueError when the date is not a date."""
    day, incurred = date.fromisoformat(x.date), x.paid + x.expenses + x.reserved
    printed, problem = find(x.quote, x.page, doc)
    fact = Fact(id, incurred, "unverified", problem, [doc.at(x.page, x.quote if printed else "")])
    says_open = bool(re.search(r"\b(re-?)?open(ed)?\b", printed, re.I))
    if problem:
        pass
    elif not {x.paid, x.expenses, x.reserved} - {0} <= numbers(printed) or day not in dates(printed):
        fact.problem = "The amounts or the date don't match the document"
    elif max(amounts(printed), default=0) > incurred:
        fact.problem = f"The document shows a larger amount than {dollars(incurred)}"
    elif x.open != says_open or (x.reserved and not x.open):
        fact.problem = "It isn't clear whether this loss is open or closed"
    else:
        fact.state = "verified"
    if fact.problem and x.page in doc.scans and not problem:
        fact.problem = SCAN_DIFFERS
    return LossLine(day, x.description, incurred, x.reserved, x.open, fact)


def printed_total(answer: LossRuns, doc: Document) -> str:
    """What is wrong with the total, or "". A dropped or invented loss shows up here, where checking each line alone would miss it."""
    columns = {sum(x.paid for x in answer.losses), sum(x.expenses for x in answer.losses), sum(x.reserved for x in answer.losses)} - {0}
    incurred = sum(x.paid + x.expenses + x.reserved for x in answer.losses)
    readings = [t for n in range(1, len(doc.pages) + 1) for t in (doc.second_readings.get(n, []) if n in doc.scans else doc.texts(n))]
    if not answer.losses:
        return "" if any(re.search(NOTHING_REPORTED, t, re.I) for t in readings) else "No losses were found, but the document doesn't say there were none"
    rows = [numbers(row) for t in readings for row in t.splitlines() if re.search(r"\btotals?\b", CELL.sub("", row), re.I)]
    rows = [r for r in rows if r - {0}]
    if not rows:
        return "The document gives no total to check the losses against"
    return "" if any(columns <= r or incurred in r for r in rows) else "The losses don't add up to the total in the document"


def loss_runs(answer: LossRuns, doc: Document) -> tuple[dict[str, Fact], Losses]:
    facts = {"loss_runs_insured": check("loss_runs_insured", answer.insured, doc), "valued": check("valued", answer.valued, doc)}
    lines, premiums, problems, premium_problems = [], {}, [], []
    for i, x in enumerate(answer.losses, 1):
        try:
            lines.append(loss_line(f"loss_{i}", x, doc))
        except ValueError:
            problems.append(f"Loss {i}: {x.date} is not a date")
    problems += [f"Loss {n}: {x.fact.problem}" for n, x in enumerate(lines, 1) if x.fact.problem and not x.fact.on_scan]
    total_problem = printed_total(answer, doc)
    problems += [total_problem] if total_problem else []
    for p in answer.premiums:
        printed, trouble = find(p.quote, p.page, doc)
        if not trouble and {p.year, p.premium} <= numbers(printed):
            premiums[p.year] = p.premium
        else:
            premium_problems.append(f"The premium for {p.year} couldn't be found on the page")
    if scanned := next((x.fact.problem for x in lines if x.fact.on_scan), None):
        problems = [scanned]
    elif total_problem and doc.scans and not doc.second_readings:
        problems = [SCAN]
    where = lines[0].fact.sources[0].page if lines and lines[0].fact.sources[0].page else 1
    incurred = Fact("incurred", sum(x.incurred for x in lines), "unverified" if problems else "verified", ". ".join(problems), [total_row(doc) or doc.at(where)])
    return facts, Losses(lines, premiums, incurred, ". ".join(premium_problems))


def total_row(doc: Document) -> Source | None:
    return next((doc.at(n, row.strip()) for n, page in enumerate(doc.pages, 1) for row in page.splitlines() if re.match(r"\s*(grand )?totals?\b", CELL.sub("", row), re.I)), None)


def combine_losses(runs: list[tuple[dict[str, Fact], Losses]]) -> tuple[dict[str, Fact], Losses]:
    """Loss runs from several insurers, or two editions from one. A loss that is in both is counted once."""
    if len(runs) == 1:
        return runs[0]
    lines, problems, premium_problems, premiums = {}, [], [], {}
    for _, run in runs:
        for x in run.lines:
            before = lines.get(x.date)
            if before and before.incurred != x.incurred:
                problems.append(f"The loss on {show(x.date)} has two different amounts")
            if before is None or x.incurred > before.incurred:
                lines[x.date] = x
        for year, premium in run.premiums.items():
            if premiums.get(year, premium) != premium:
                premium_problems.append(f"Two different premiums are given for {year}")
            premiums[year] = max(premium, premiums.get(year, 0))
        problems += [run.incurred.problem] if run.incurred.problem else []
        premium_problems += [run.premium_problem] if run.premium_problem else []
    # Two losses on one day in one run are real, so counting by date would drop one.
    if any(len({x.date for x in run.lines}) < len(run.lines) for _, run in runs):
        problems.append("Two losses share a date, so check that none is counted twice")
    kept = sorted(lines.values(), key=lambda x: x.date)
    incurred = Fact("incurred", sum(x.incurred for x in kept), "unverified" if problems else "verified", ". ".join(dict.fromkeys(problems)), [s for _, run in runs for s in run.incurred.sources])
    # The oldest valuation decides whether the loss runs are recent enough.
    valued = min((f["valued"] for f, _ in runs), key=lambda v: (v.state == "verified", v.value if isinstance(v.value, date) else date.min))
    return {"valued": valued, "loss_runs_insured": runs[0][0]["loss_runs_insured"]}, Losses(kept, premiums, incurred, ". ".join(dict.fromkeys(premium_problems)))
