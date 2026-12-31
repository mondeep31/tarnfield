"""Applies the appetite guide and authority table. Plain code: the model has no say in which rules are met.

Each rule looks at one case and returns a result, or None when it does not apply.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass

from . import guide, records
from .case import Case
from .contract import Action, Rule, Source
from .schedule import Location, at
from .verify import Fact
from .wording import count, day, dollars, millions, towns

SENIOR = guide.AUTHORITY[-1][0]


@dataclass
class Gate:
    rules: list[Rule]
    action: Action
    authority: str | None  # Lowest role that may quote. None when nobody can


def judge(id: str, result: str, because: str, facts: list[Fact], sources: list[Source] | None = None) -> Rule:
    """A value nobody has checked can't meet a rule, and can't decline a submission by itself."""
    if unchecked := [f for f in facts if f.state == "unverified"]:
        result = {"met": "not met", "decline": "refer"}.get(result, result)
        because = f"{because}. A person needs to check {'this' if len(unchecked) == 1 else 'these'} first"
    return Rule(id=id, title=guide.SECTIONS[id][0], result=result, because=because, sources=sources if sources is not None else [s for f in facts for s in f.sources])


def total_value(case: Case) -> Rule:
    value = case.value.value
    if not isinstance(value, int):
        return judge("P-11", "not met", "No total insured value given", [case.value])
    return judge("P-11", "met" if value <= guide.MAX_VALUE else "decline", dollars(value), [case.value])


def ammonia(case: Case) -> Rule | None:
    refrigerant, plan = case.facts["ammonia_refrigeration"], case.facts["process_safety_plan"]
    if not refrigerant.value:
        return None
    cold = [x for x in case.places if x.cold_storage]
    where = f"{count(len(cold), 'cold storage location')}. " if cold else "Ammonia is used. "
    return judge("P-03", "refer", where + (f'The application says "{plan.value}" but no plan is attached' if plan.value else "No safety plan in the file"), [refrigerant, plan])


def dust(case: Case) -> Rule | None:
    present, analysis = case.facts["combustible_dust"], case.facts["dust_hazard_analysis"]
    if present.value != "yes" and not any(re.search(r"\b(wood|sawmill|millwork|grain|feed mill)", x.occupancy, re.I) for x in case.places):
        return None
    done = analysis.value == "yes"
    return judge("P-05", "met" if done else "refer", "The application says a dust hazard analysis is done" if done else "No dust hazard analysis", [present, analysis])


def older_buildings(case: Case) -> list[Location]:
    return [x for x in case.places if x.year_built is None or case.received.year - x.year_built > guide.ROOF_MAX_YEARS]


def roofs(case: Case) -> Rule | None:
    old = older_buildings(case)
    if not old:
        return None
    blank = [x for x in old if x.roof_year is None]
    because = f"No roof year for {len(blank)} of {count(len(old), 'older building')}" if blank else "Roof years given"
    return judge("P-07", "not met" if blank else "met", because, [case.facts["schedule_total"]], at(blank or old, "roof_year"))


def cooking(case: Case) -> Rule | None:
    present, hood, serviced = (case.facts[k] for k in ("commercial_cooking", "hood_suppression", "hood_serviced"))
    kitchens = [x for x in case.places if re.search(r"restaurant|kitchen", x.occupancy, re.I)]
    if present.value != "yes" and not kitchens:
        return None
    if hood.value == "no":
        return judge("P-08", "decline", "No hood suppression", [hood])
    if hood.value is None:
        return judge("P-08", "refer", "Hood suppression is not mentioned", [present, hood])
    age = (case.received - serviced.value).days if serviced.value and not isinstance(serviced.value, str) else None
    if age is None:
        return judge("P-08", "not met", "No service date for the hood suppression", [hood, serviced])
    return judge("P-08", "met" if age <= guide.HOOD_SERVICE_DAYS else "refer", f"Hood suppression last serviced {day(serviced.value)}", [hood, serviced])


def sprinklers(case: Case) -> Rule | None:
    if not case.places:
        return None
    large = [x for x in case.places if x.total > guide.SPRINKLER_VALUE]
    bare = [x for x in large if x.sprinklered is not True]
    limit = millions(guide.SPRINKLER_VALUE)
    because = f"{count(len(bare), 'location')} over {limit} without full sprinklers" if bare else f"Every location over {limit} is sprinklered" if large else f"No location is over {limit}"
    return judge("P-09", "not met" if bare else "met", because, [case.facts["schedule_total"]], at(bare or large or case.places, "sprinklered"))


def named_storm(case: Case) -> Rule | None:
    coastal = [x for x in case.places if re.sub(r"\s+\d{5}(-\d{4})?$", "", x.address.strip()).replace(",", "").endswith(guide.COASTAL)]
    if not coastal:
        return None
    return judge("C-02", "met", f"Applies to {towns([x.address for x in coastal])}. Set the deductible at quote", [], at(coastal, "address"))


def liquor(case: Case) -> Rule | None:
    sells, share = case.facts["sells_alcohol"], case.facts["alcohol_receipts_share"]
    if sells.value != "yes" and not share.value:
        return None
    if not isinstance(share.value, int):
        return judge("G-04", "not met", "Alcohol is sold but its share of receipts is not given", [sells, share])
    return judge("G-04", "refer" if share.value > guide.MAX_ALCOHOL_SHARE else "met", f"Alcohol is {share.value}% of receipts", [share])


def loss_run_age(case: Case) -> Rule:
    valued = case.facts["valued"]
    if "loss_runs" in case.absent:
        return judge("L-04", "not met", "No loss runs in the file", [])
    if valued.value is None or isinstance(valued.value, str):
        return judge("L-04", "not met", "No valuation date", [valued])
    age = (case.loss_runs_sent - valued.value).days
    return judge("L-04", "met" if 0 <= age <= guide.LOSS_RUN_MAX_DAYS else "not met", f"{age} days old", [valued])


def large_losses(case: Case) -> Rule:
    if case.losses is None:
        return judge("L-06", "not met", "No loss runs to check", [])
    large = [x for x in case.lines if x.incurred > guide.LARGE_LOSS]
    if large:
        return judge("L-06", "refer", "; ".join(f"{dollars(x.incurred)}, {x.description}" for x in large), [x.fact for x in large])
    return judge("L-06", "met", f"No loss over {dollars(guide.LARGE_LOSS)}", [case.losses.incurred])


def duplicate(case: Case) -> Rule | None:
    if not case.duplicates:
        return None
    brokers = ", ".join(sorted({r["broker"] for r in case.duplicates}))
    return judge("U-07", "not met", f"{brokers} sent the same insured for the same term", [case.facts["fein"]], [*case.facts["fein"].sources, *(records.source(r["id"]) for r in case.duplicates)])


def role_for(value: object) -> str | None:
    return next((role for role, limit in guide.AUTHORITY if isinstance(value, int) and value <= limit), None)


def authority(case: Case) -> Rule:
    value = case.value.value
    if not isinstance(value, int):
        return judge("A-1", "not met", "No total insured value to judge by", [])
    role = role_for(value)
    result = "met" if role == guide.AUTHORITY[0][0] else "refer" if role else "decline"
    return judge("A-1", result, f"{millions(value)} needs {'an' if role[0] in 'AEIOU' else 'a'} {role.lower()}" if role else f"{millions(value)} is over every limit", [case.value])


RULES: tuple[Callable[[Case], Rule | None], ...] = (total_value, ammonia, dust, roofs, cooking, sprinklers, named_storm, liquor, loss_run_age, large_losses, duplicate, authority)


def apply_rules(case: Case) -> list[Rule]:
    return [rule for apply in RULES if (rule := apply(case))]


def settle(case: Case, rules: list[Rule]) -> Gate:
    """The recommendation and who may quote, from the rules alone."""
    results = {r.result for r in rules}
    action = "decline" if "decline" in results else "refer" if "refer" in results else "quote"
    role = role_for(case.value.value)
    over_every_limit = isinstance(case.value.value, int) and role is None
    if not over_every_limit and (action != "quote" or case.value.state != "verified"):  # Going against the guide takes a senior too.
        role = SENIOR
    return Gate(rules, action, role)
