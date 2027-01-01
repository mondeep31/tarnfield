"""Builds the list of insured locations and checks the arithmetic. No model runs here.

In a spreadsheet the model only says where things are, and code reads the cells. In a PDF the model copies the rows, and code checks each one.
"""
import re
from dataclasses import dataclass, field

from .contract import Source
from .documents import Document
from .evidence import SCAN_DIFFERS, find, numbers
from .schema import PrintedSchedule, ScheduleLayout, Workbook
from .verify import Fact, check
from .wording import dollars, join

THOUSANDS = r"\bthousands?\b|(?<![\d,.])0?00'?s\b|[$(]\s?0?00\)?(?![\d,.])"  # "in thousands", "000s", "($000)"
BLANK = {"", "-", "n/a", "na", "tbd", "unknown", "?"}
COLUMNS = ("address", "occupancy", "year_built", "roof_year", "sprinklered", "total")
BUILDING_TYPE = r"(type of )?const(\.|ruction)?( type| class)?|building type|bldg\.? type"  # A column heading. Code looks for it, so no model has to
STREET = r"\d+[A-Z]?\s+(\S+\s+){1,5}(st|street|rd|road|ave|avenue|blvd|boulevard|dr|drive|hwy|highway|pkwy|parkway|ln|lane|way|cir|circle|ct|court|pike|pl|place)\b"


@dataclass
class Location:
    address: str
    occupancy: str
    year_built: int | None
    roof_year: int | None
    sprinklered: bool | None
    total: int
    cold_storage: bool
    doc: Document
    page: int = 1
    quote: str = ""
    sheet: str | None = None
    construction: str = ""  # Only from a spreadsheet
    refs: dict[str, str] = field(default_factory=dict)  # Column name to cell, for a spreadsheet


@dataclass
class Schedule:
    doc: Document
    places: list[Location] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    total: Fact = field(default_factory=lambda: Fact("schedule_total"))


def at(places: list[Location], *columns: str) -> list[Source]:
    """Points at the named columns for these locations: one source for each sheet, or one for each printed row."""
    out, sheets = [x.doc.at(x.page, x.quote) for x in places if not x.sheet], {}
    for x in places:
        if x.sheet:
            sheets.setdefault((x.doc.name, x.sheet), (x.doc, []))[1].extend(dict.fromkeys(x.refs.get(c, x.refs["address"]) for c in columns))
    return out + [doc.cells(sheet, refs) for (_, sheet), (doc, refs) in sheets.items()]


def sprinklered(value: object) -> bool | None:
    text = str(value if value is not None else "").strip().lower()
    if re.match(r"(n|no|none|0%?|partial(ly)?|part)\b", text):
        return False
    return True if re.match(r"(y|yes|full|fully|wet|dry|esfr)\b|100%|1$", text) else None


def _amount(value: object) -> int | None:
    """None when it is not an amount."""
    if value is None or str(value).strip().lower() in BLANK:
        return 0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(value)
    text = re.sub(r"[$,\s]", "", str(value))
    return round(float(text)) if re.fullmatch(r"\d+(\.\d+)?", text) else None


def _year(value: object) -> int | None:
    """None when blank. Raises ValueError when it is something else."""
    if value is None or str(value).strip().lower() in BLANK:
        return None
    text = re.sub(r"\.0$", "", str(value).strip())
    if re.fullmatch(r"\d{4}", text) and 1700 <= int(text) <= 2100:
        return int(text)
    raise ValueError


def _unit(layout: ScheduleLayout, doc: Document, problems: list[str]) -> int:
    """1,000 when the sheet says its figures are in thousands. When it is unclear which figures that covers, a person has to look."""
    said = lambda sheet: {re.sub(r"\d", "", ref) for ref, v in doc.sheets[sheet].items() if isinstance(v, str) and re.search(THOUSANDS, v, re.I)}  # noqa: E731
    here, columns = said(layout.sheet), {c for c in (layout.building, layout.contents, layout.business_income, layout.total) if c}
    if here - columns or here == columns:
        return 1000
    if here:
        problems.append("Only some columns say they are in thousands")
    elif any(said(sheet) for sheet in doc.sheets if sheet != layout.sheet):
        problems.append("Another sheet says figures are in thousands, but this one doesn't")
    return 1


def _table(layout: ScheduleLayout, doc: Document) -> Schedule:
    out, cells = Schedule(doc), doc.sheets.get(layout.sheet)
    if cells is None:
        out.problems.append(f'There is no sheet called "{layout.sheet}"')
        return out

    def cell(column: str | None, row: int) -> object:
        return cells.get(f"{column}{row}") if column else None

    unit = _unit(layout, doc, out.problems)

    def money(column: str | None, row: int) -> int:
        value = _amount(cell(column, row))
        if value is None:
            out.problems.append(f"Cell {column}{row} should be an amount but says \"{cell(column, row)}\"")
        return (value or 0) * unit

    def year(column: str | None, row: int) -> int | None:
        try:
            return _year(cell(column, row))
        except ValueError:
            out.problems.append(f"Cell {column}{row} should be a year but says \"{cell(column, row)}\"")
            return None

    first = min(layout.location_rows, default=0)
    kind = next((re.sub(r"\d", "", ref) for ref, v in cells.items() if int(re.sub(r"\D", "", ref)) < first and isinstance(v, str) and re.fullmatch(BUILDING_TYPE, v.strip(), re.I)), None)
    for r in sorted(set(layout.location_rows)):
        parts = sum(money(c, r) for c in dict.fromkeys((layout.building, layout.contents, layout.business_income)) if c != layout.total)
        total = money(layout.total, r) if layout.total else parts
        if not cell(layout.address, r):
            out.problems.append(f"Row {r} has no address")
        if parts != total:
            out.problems.append(f"Row {r}: the parts add up to {dollars(parts)}, but {layout.total}{r} says {dollars(total)}")
        street = ", ".join(str(v).strip() for c in (layout.address, layout.city) if (v := cell(c, r)))
        out.places.append(Location(f"{street} {cell(layout.state, r) or ''}".strip(), str(cell(layout.occupancy, r) or ""), year(layout.year_built, r), year(layout.roof_year, r),
                                   sprinklered(cell(layout.sprinklered, r)), total, r in layout.cold_storage_rows, doc, sheet=layout.sheet,
                                   construction=str(cell(kind, r) or "").strip(), refs={**{c: f"{getattr(layout, c) or layout.address}{r}" for c in COLUMNS}, "construction": f"{kind or layout.address}{r}"}))
    # An address outside the chosen rows means the model may have skipped a location.
    for ref, value in cells.items():
        r = int(re.sub(r"\D", "", ref))
        if ref == f"{layout.address}{r}" and r not in layout.location_rows and re.match(r"\d+ ", str(value)):
            out.problems.append(f"Row {r} looks like a location but was left out: {value}")
    added = sum(x.total for x in out.places)
    printed = money(layout.total, layout.total_row) if layout.total and layout.total_row else None
    if printed is None:
        out.problems.append("The schedule has no total to check against")
        out.total.sources = at(out.places, "total")
    else:
        ref = f"{layout.total}{layout.total_row}"
        out.total.sources = [doc.cells(layout.sheet, [ref])]
        if added != printed:
            out.problems.append(f"The locations add up to {dollars(added)}, but {ref} says {dollars(printed)}")
    return out


def _workbook(answer: Workbook, doc: Document) -> Schedule:
    out = Schedule(doc)
    for table in (_table(t, doc) for t in answer.tables):
        out.places += table.places
        out.problems += table.problems
        out.total.sources += table.total.sources
    used, listed = {t.sheet for t in answer.tables}, {x.address.split(",")[0].lower() for x in out.places}
    for name, cells in doc.sheets.items():
        others = [v for v in cells.values() if name not in used and isinstance(v, str) and re.match(STREET, v, re.I) and v.split(",")[0].strip().lower() not in listed]
        if others:
            out.problems.append(f'Sheet "{name}" lists other addresses and was left out, such as {others[0]}')
    return out


def _printed(answer: PrintedSchedule, doc: Document) -> Schedule:
    out = Schedule(doc)
    for n, row in enumerate(answer.rows, 1):
        parts, problem = sum(row.amounts), ""
        total = parts if row.total is None else row.total
        printed, problem = find(row.quote, row.page, doc)
        copied = {v for v in (*row.amounts, row.total, row.year_built, row.roof_year) if v}
        words = re.findall(r"[a-z0-9]+", row.address.lower())
        if not problem and (not copied <= numbers(printed) or any(w not in printed.lower() for w in words) or (row.sprinklers and row.sprinklers.lower() not in printed.lower())):
            problem = SCAN_DIFFERS if row.page in doc.scans else "These figures don't match the document"
        if not problem and row.amounts and parts != total:
            problem = f"The parts add up to {dollars(parts)}, but the row says {dollars(total)}"
        if problem:
            out.problems.append(problem if row.page in doc.scans else f"Location {n}: {problem}")
        out.places.append(Location(row.address, row.occupancy, row.year_built, row.roof_year, sprinklered(row.sprinklers), total, row.cold_storage, doc, row.page, row.quote if printed else ""))
    if any(re.search(THOUSANDS, t, re.I) for n in range(1, len(doc.pages) + 1) for t in (doc.second_readings.get(n, []) if n in doc.scans else doc.texts(n))):
        out.problems.append("The figures may be in thousands of dollars")
    printed_total = check("total_insured_value", answer.total, doc)
    out.total.sources = printed_total.sources
    added = sum(x.total for x in out.places)
    if printed_total.state != "verified":
        out.problems.append(printed_total.problem or "The schedule has no total to check against")
    elif printed_total.value != added:
        out.problems.append(f"The locations add up to {dollars(added)}, but the total given is {dollars(printed_total.value)}")
    if any(Fact("", problem=p).on_scan for p in out.problems):
        out.problems = [next(p for p in out.problems if Fact("", problem=p).on_scan)]
    return out


def read_schedule(answer: Workbook | PrintedSchedule, doc: Document) -> Schedule:
    out = _workbook(answer, doc) if isinstance(answer, Workbook) else _printed(answer, doc)
    if not out.places:
        out.problems.append("No locations were found in it")
        out.total.sources = out.total.sources or [Source(file=doc.name, label=doc.title)]
    out.total.value = sum(x.total for x in out.places)
    out.total.state, out.total.problem = "unverified" if out.problems else "verified", ". ".join(dict.fromkeys(out.problems))
    return out


def choose(schedules: list[Schedule]) -> Schedule:
    """With two schedules, nobody but the broker can say which is current. Judge by the higher one, and say so."""
    if len(schedules) == 1:
        return schedules[0]
    highest = max(schedules, key=lambda s: s.total.value)
    said = join([f"{s.doc.name} says {dollars(s.total.value)}" for s in schedules])
    highest.total.state = "unverified"
    highest.total.problem = f"Two schedules were sent: {said}. The higher one is shown"
    highest.total.sources = [s for x in schedules for s in x.total.sources]
    highest.total.ask = f"We have {len(schedules)} schedules of values: {said}. Please confirm which is current."
    return highest
