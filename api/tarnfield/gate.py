"""Applies the appetite guide and authority table. Plain code: the model has no say in which rules are met."""
from dataclasses import dataclass
from datetime import date
from typing import Literal

from . import guide
from .verify import Fact, Location, LossLine


@dataclass
class Rule:
    id: str
    title: str
    result: Literal["met", "refer", "not met", "decline"]
    because: str


@dataclass
class Gate:
    rules: list[Rule]
    action: Literal["quote", "refer", "decline"]
    authority: str | None  # Who may quote it. None when nobody can.


def gate(facts: dict[str, Fact], places: list[Location], lines: list[LossLine], received: date) -> Gate:
    rules: list[Rule] = []

    def add(id: str, result: str, because: str) -> None:
        rules.append(Rule(id, guide.SECTIONS[id][0], result, because))

    # When the two documents disagree on value, judge by the higher one.
    value = max(facts["schedule_total"].value or 0, facts["total_insured_value"].value or 0)
    add("P-11", "met" if value <= guide.MAX_VALUE else "decline", f"${value:,}")
    if facts["ammonia_refrigeration"].value:
        cold = sum(x.cold_storage for x in places)
        plan = facts["process_safety_plan"].value
        add("P-03", "refer", f"{cold} cold storage locations. " + (f'Application answers "{plan}"; no plan attached' if plan else "No plan in the file"))
    old = [x for x in places if x.year_built is None or received.year - x.year_built > guide.ROOF_MAX_YEARS]
    blank = [x for x in old if x.roof_year is None]
    if old:
        add("P-07", "not met" if blank else "met", f"No roof year for {len(blank)} of {len(old)} older buildings" if blank else "Roof years given")
    bare = [x for x in places if x.sprinklered is not True and x.total > 5_000_000]
    add("P-09", "not met" if bare else "met", f"{len(bare)} buildings over $5,000,000 without sprinklers" if bare else "Every building over $5,000,000 is sprinklered")
    if coastal := [x for x in places if x.address.endswith(guide.COASTAL)]:
        add("C-02", "met", f"Applies to {len(coastal)} location{'s' if len(coastal) > 1 else ''}. Set the deductible at quote")
    valued = facts["valued"].value
    age = (received - valued).days if valued else None
    add("L-04", "met" if age is not None and age <= guide.LOSS_RUN_MAX_DAYS else "not met", f"{age} days old" if age is not None else "No valuation date")
    large = [x for x in lines if x.incurred > guide.LARGE_LOSS]
    add("L-06", "refer" if large else "met", "; ".join(f"${x.incurred:,}, {x.description}" for x in large) or "No loss over $250,000")
    authority = next((who for who, limit in guide.AUTHORITY if value <= limit), None)
    add("A-1", "met" if authority == guide.AUTHORITY[0][0] else "refer" if authority else "decline", f"Needs a {authority.lower()}" if authority else "Over every limit")
    results = {r.result for r in rules}
    if "refer" in results and authority:
        authority = guide.AUTHORITY[-1][0]
    return Gate(rules, "decline" if "decline" in results else "refer" if "refer" in results else "quote", authority)
