"""Finds conflicts, gaps and stale documents. Plain code, so the same file always gives the same answer."""
from dataclasses import dataclass
from datetime import date
from typing import Literal

from .guide import LOSS_RUN_MAX_DAYS, ROOF_MAX_YEARS
from .verify import Fact, Location, LossLine


@dataclass
class OpenItem:
    id: str
    kind: Literal["conflict", "missing", "old", "unverified"]
    title: str
    detail: str
    sources: list[str]


def at(f: Fact) -> str:
    return f"{f.file}, {f.where}"


def open_items(app: dict[str, Fact], note: dict[str, Fact], losses: dict[str, Fact], lines: list[LossLine],
               places: list[Location], total: Fact, problems: list[str], received: date) -> list[OpenItem]:
    items: list[OpenItem] = []
    stated, count = app["total_insured_value"], app["location_count"]
    if (count.value is not None and count.value != len(places)) or (stated.value is not None and stated.value != total.value):
        gap = f"${total.value:,} on the schedule, " + (f"${stated.value:,}" if stated.value is not None else "nothing") + " on the application"
        items.append(OpenItem("values", "conflict", f"{len(places)} locations on schedule, {count.value if count.value is not None else 'none'} on application", gap, [at(total), at(stated)]))
    open_lines = [x for x in lines if x.open]
    says = note["says_no_open_claims"]
    if says.value and open_lines:
        items.append(OpenItem("open_claim", "conflict", "Note says no open claims; loss runs show " + ("one" if len(open_lines) == 1 else str(len(open_lines))),
                              "; ".join(f"{x.description}, ${x.reserved:,} reserved" for x in open_lines), [at(says), *(at(x.fact) for x in open_lines)]))
    roofs = [x for x in places if x.roof_year is None and (x.year_built is None or received.year - x.year_built > ROOF_MAX_YEARS)]
    if roofs:
        items.append(OpenItem("roof", "missing", "Roof year: " + "; ".join(x.address for x in roofs), f"Over {ROOF_MAX_YEARS} years old with no replacement date. Rule P-07", [f"{total.file}, row {x.row}" for x in roofs]))
    valued = losses["valued"]
    if valued.value is None:
        items.append(OpenItem("loss_runs", "missing", "Loss runs have no valuation date", "Rule L-04", [at(valued)]))
    elif (age := (received - valued.value).days) > LOSS_RUN_MAX_DAYS:
        items.append(OpenItem("loss_runs", "old", f"Loss runs {age} days old", f"Valued {valued.value}. Rule L-04 allows {LOSS_RUN_MAX_DAYS}", [at(valued)]))
    plan = app["process_safety_plan"]
    if app["ammonia_refrigeration"].value and plan.value is None:
        items.append(OpenItem("safety_plan", "missing", "No ammonia safety plan", "Blank on the application. Rule P-03", [at(plan)]))
    for f in [*app.values(), *note.values(), *losses.values()]:
        if f.state == "unverified":
            items.append(OpenItem(f"check_{f.id}", "unverified", f"Check {f.id.replace('_', ' ')}: {f.value}", f.problem, [at(f)]))
    items += [OpenItem(f"problem_{i}", "unverified", p, "Found by the arithmetic and source checks", []) for i, p in enumerate(problems, 1)]
    return items
