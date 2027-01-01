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
from .wording import a_role, count, day, dollars, join, millions, towns

ROLES = [role for role, _ in guide.AUTHORITY]  # Lowest first
SENIOR = ROLES[1]


@dataclass
class Gate:
    rules: list[Rule]
    action: Action
    authority: str  # Lowest role that may quote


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
    return judge("P-11", "met", dollars(value), [case.value])


def industry(case: Case) -> Rule:
    says = case.facts["operations"]
    if not says.value:
        return judge("E-01", "not met", "The application doesn't describe the business", [says])
    uses = [x for x in case.places if x.occupancy]
    if refused := next((name for name, words in guide.NOT_ACCEPTED.items() if re.search(words, str(says.value), re.I)), None):
        return judge("E-01", "decline", f"Tarnfield doesn't insure {refused}", [says])
    for name, words in guide.NOT_ACCEPTED.items():
        if found := [x for x in uses if re.search(words, x.occupancy, re.I)]:
            return judge("E-01", "refer", f"{count(len(found), 'location')} may be used for {name}", [says], at(found, "occupancy"))
    if any(re.search(words, str(says.value), re.I) for words in guide.ACCEPTED):
        return judge("E-01", "met", str(says.value), [says])
    return judge("E-01", "refer", f"{says.value} isn't in the guide", [says])


def state_of(address: str) -> str | None:
    text = re.sub(r"[\s,]*(\d{5}(-\d{4})?)?$", "", address.strip())
    if code := re.search(r"\b([A-Z]{2})$", text):
        return code[1]
    return next((code for code, name in guide.STATES.items() if text.lower().endswith(name.lower())), None)


def states(case: Case) -> Rule | None:
    if not case.places:
        return None
    outside = [x for x in case.places if (state := state_of(x.address)) and state not in guide.STATES]
    unclear = [x for x in case.places if not state_of(x.address)]
    if outside:
        where = join(sorted({state_of(x.address) for x in outside}))
        everything = len(outside) == len(case.places)
        return judge("E-02", "decline" if everything else "refer", f"{'Every location is' if everything else count(len(outside), 'location') + (' is' if len(outside) == 1 else ' are')} in {where}, where Tarnfield doesn't write", [case.facts["schedule_total"]], at(outside, "address"))
    if unclear:
        return judge("E-02", "not met", f"No state given for {count(len(unclear), 'location')}", [], at(unclear, "address"))
    return judge("E-02", "met", join(sorted({state_of(x.address) for x in case.places})), [], at(case.places, "address"))


FRAME = r"\b(wood(en)?[ -]?frame|frame|timber)\b"  # "FR" can mean frame or fire resistive, so a person checks it
SOLID = r"fire[ -]?resist|non-?\s?comb|masonry|brick|concrete|steel|\b(mfr|nc|mnc|jm)\b"


def building_types(case: Case) -> Rule | None:
    """Read by code from the spreadsheet. A printed schedule is left for a person."""
    if not case.places:
        return None
    if not any(x.sheet for x in case.places):
        return judge("E-03", "not met", "Check the building types by hand, because the schedule isn't a spreadsheet", [], at(case.places, "address"))
    frame = [x for x in case.places if x.construction and re.search(FRAME, x.construction, re.I) and not re.search(r"non-?\s?comb|masonry|steel", x.construction, re.I)]
    unknown = [x for x in case.places if not x.construction or x not in frame and not re.search(SOLID, x.construction, re.I)]
    if frame:
        return judge("E-03", "refer", f"{count(len(frame), 'wood frame building')}", [], at(frame, "construction"))
    if unknown:
        return judge("E-03", "not met", "Not given on the schedule" if len(unknown) == len(case.places) else f"Not clear for {count(len(unknown), 'location')}", [], at(unknown, "construction"))
    return judge("E-03", "met", "Every building is an accepted type", [], at(case.places, "construction"))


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


def role_for(value: int) -> str:
    return next((role for role, limit in guide.AUTHORITY if value <= limit), ROLES[-1])


def authority(case: Case) -> Rule:
    value = case.value.value
    if not isinstance(value, int):
        return judge("A-1", "not met", "No total insured value to judge by", [])
    role = role_for(value)
    return judge("A-1", "met" if role == ROLES[0] else "refer", f"{millions(value)} needs {a_role(role)}", [case.value])


RULES: tuple[Callable[[Case], Rule | None], ...] = (industry, states, building_types, total_value, ammonia, dust, roofs, cooking, sprinklers, named_storm, liquor, loss_run_age, large_losses, duplicate, authority)


def apply_rules(case: Case) -> list[Rule]:
    return [rule for apply in RULES if (rule := apply(case))]


def settle(case: Case, rules: list[Rule]) -> Gate:
    """The recommendation and who may quote, from the rules alone."""
    results = {r.result for r in rules}
    action = "decline" if "decline" in results else "refer" if "refer" in results else "quote"
    role = role_for(case.value.value) if isinstance(case.value.value, int) else SENIOR
    if role == ROLES[0] and (action != "quote" or case.value.state != "verified"):  # An exception to the guide takes a senior, whatever its size.
        role = SENIOR
    return Gate(rules, action, role)
