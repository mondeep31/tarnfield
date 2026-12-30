"""Puts everything into the shape the API and web app share."""
from collections import Counter

from . import guide
from .case import Case
from .contract import Fact, File, Finding, Item, ModelCall, Prepared, Source, Step, ValueBar
from .broker_email import draft
from .recommend import headline, recommend
from .rules import Gate, older_buildings
from .schedule import at
from .verify import Fact as Checked
from .wording import count, day, dollars, lower_first, millions, sentence, show, towns

ABBREVIATIONS = {"whse": "warehouse"}


def fact(checked: Checked, group: str, label: str, value: str | None = None, **more) -> Fact:
    given = checked.value is not None
    return Fact(id=checked.id, group=group, label=label, value=(value or show(checked.value)) if given else "Not given", state=checked.state, problem=checked.problem, sources=checked.sources, **more)


def missing(id: str, group: str, label: str, sources: list[Source] = [], **more) -> Fact:
    return Fact(id=id, group=group, label=label, value="Not given", state="missing", sources=sources, **more)


def insured(case: Case) -> list[Fact]:
    f = case.facts
    told = [fact(f["expiring_terms"], "Insured", "Expiring terms")] if f["expiring_terms"].value else []  # Brokers often leave this out, so its absence isn't a gap
    return [fact(f["named_insured"], "Insured", "Named insured"), fact(f["fein"], "Insured", "FEIN"), fact(f["operations"], "Insured", "Operations"), fact(f["cover_requested"], "Insured", "Cover requested"),
            fact(f["effective_date"], "Insured", "Effective date"), fact(f["target_premium"], "Insured", "Target premium", money(f["target_premium"])), *told]


def money(checked: Checked) -> str:
    return dollars(checked.value) if isinstance(checked.value, int) else show(checked.value)


def property_facts(case: Case, items: list[Item]) -> list[Fact]:
    conflict = next((i for i in items if i.id == "values" and i.kind == "conflict"), None)
    if not case.places:
        total, listed = case.facts["total_insured_value"], case.facts["location_count"]
        shown = fact(total, "Property", "Total insured value", money(total), headline=millions(total.value) if isinstance(total.value, int) else "Not given")
        return [shown.model_copy(update={"id": "schedule_total"}), fact(listed, "Property", "Locations", headline=show(listed.value)),
                missing("sprinklers", "Property", "Sprinklers", headline="Not given")]
    places, total = case.places, case.schedule.total
    state = lambda wanted: "unverified" if total.state == "unverified" else wanted  # noqa: E731
    tiv = fact(total, "Property", "Total insured value", money(total), headline=millions(total.value))
    listed = Fact(id="location_count", group="Property", label="Locations", value=str(len(places)), state=state("verified"), problem=total.problem, sources=[*at(places, "address"), *case.facts["location_count"].sources], headline=str(len(places)))
    if conflict and total.state == "verified":
        tiv.state = "conflict" if case.facts["total_insured_value"].value not in (None, total.value) else tiv.state
        tiv.sources = [*tiv.sources, *case.facts["total_insured_value"].sources]
        listed.state = "conflict" if case.facts["location_count"].value not in (None, len(places)) else listed.state
    kinds = Counter(" ".join(ABBREVIATIONS.get(w, w) for w in x.occupancy.lower().split()) for x in places)
    occupancy = Fact(id="occupancy", group="Property", label="Occupancy", value=", ".join(f"{n} {k or 'not given'}" for k, n in kinds.most_common()), state=state("verified"), problem=total.problem, sources=at(places, "occupancy"))
    return [tiv, listed, occupancy, roof_years(case, state("verified")), sprinklers(case, state("verified"))]


def roof_years(case: Case, state: str) -> Fact:
    old = older_buildings(case)
    blank = [x for x in old if x.roof_year is None]
    if blank:
        return missing("roof_years", "Property", f"Roof year, {towns([x.address for x in blank])}", at(blank, "roof_year"))
    return Fact(id="roof_years", group="Property", label="Roof years", value=f"Given for all {len(old)} older buildings" if len(old) > 1 else "Given for the one older building" if old else f"No building is over {guide.ROOF_MAX_YEARS} years old",
                state=state, problem=case.schedule.total.problem, sources=at(old or case.places, "roof_year"))


def sprinklers(case: Case, state: str) -> Fact:
    places, problem = case.places, case.schedule.total.problem
    if all(x.sprinklered is None for x in places):
        return missing("sprinklers", "Property", "Sprinklers", headline="Not given")
    have, bare = [x for x in places if x.sprinklered], [x for x in places if not x.sprinklered]
    unclear = [x for x in places if x.sprinklered is None]
    if unclear and state == "verified":
        state, problem = "unverified", f"Not clear for {towns([x.address for x in unclear])}"
    return Fact(id="sprinklers", group="Property", label="Sprinklers", value=f"{len(have)} of {count(len(places), 'location')}" + (f". Not at {towns([x.address for x in bare])}" if bare and have else ""), state=state, problem=problem,
                sources=at(bare or places, "sprinklered"), headline=f"{len(have)} of {len(places)}")


def liability(case: Case) -> list[Fact]:
    """Only the questions that matter for this kind of business."""
    f = case.facts
    out = []
    if f["ammonia_refrigeration"].value:
        out += [fact(f["ammonia_refrigeration"], "Liability", "Ammonia refrigeration"), fact(f["process_safety_plan"], "Liability", "Ammonia safety plan")]
    if f["commercial_cooking"].value == "yes" or f["hood_suppression"].value:
        out += [fact(f["commercial_cooking"], "Liability", "Commercial cooking", sentence(show(f["commercial_cooking"].value))), fact(f["hood_suppression"], "Liability", "Hood suppression", sentence(show(f["hood_suppression"].value)))]
    if f["combustible_dust"].value == "yes" or f["dust_hazard_analysis"].value:
        out += [fact(f["combustible_dust"], "Liability", "Combustible dust", sentence(show(f["combustible_dust"].value))), fact(f["dust_hazard_analysis"], "Liability", "Dust hazard analysis", sentence(show(f["dust_hazard_analysis"].value)))]
    if f["sells_alcohol"].value == "yes" or f["alcohol_receipts_share"].value:
        out.append(fact(f["alcohol_receipts_share"], "Liability", "Alcohol share of receipts", f"{f['alcohol_receipts_share'].value}%"))
    return out


def losses(case: Case) -> list[Fact]:
    if case.losses is None:
        return [missing("incurred", "Losses", "Incurred losses"), missing("loss_ratio", "Losses", "Loss ratio", headline="Not given"),
                missing("largest_loss", "Losses", "Largest loss", headline="Not given"), missing("valued", "Losses", "Loss runs valued")]
    incurred, premiums, lines = case.losses.incurred, case.losses.premiums, case.lines
    shared = {"group": "Losses", "state": incurred.state, "problem": incurred.problem, "sources": incurred.sources}
    out = [Fact(id="incurred", label="Incurred losses", value=dollars(incurred.value), **shared)]
    if premiums:
        ratio = f"{incurred.value / sum(premiums.values()):.1%}"
        out.append(Fact(id="loss_ratio", label=f"Loss ratio, {count(len(premiums), 'year')}", value=f"{ratio} on {dollars(sum(premiums.values()))} premium", headline=ratio, **(shared | {"state": "unverified", "problem": case.losses.premium_problem} if case.losses.premium_problem and incurred.state == "verified" else shared)))
    else:
        out.append(missing("loss_ratio", "Losses", "Loss ratio", headline="Not given"))
    if lines:
        worst = max(lines, key=lambda x: x.incurred)
        ending = ", open" if worst.open else ""
        out.append(Fact(id="largest_loss", group="Losses", label="Largest loss", value=f"{dollars(worst.incurred)}, {lower_first(worst.description)}, {day(worst.date)}{ending}", state=worst.fact.state, problem=worst.fact.problem,
                        sources=worst.fact.sources, headline=dollars(worst.incurred) + ending))
    else:
        out.append(Fact(id="largest_loss", label="Largest loss", value="No losses", headline="None", **shared))
    return [*out, fact(case.facts["valued"], "Losses", "Loss runs valued")]


def bars(case: Case) -> list[ValueBar]:
    stated, total = case.facts["total_insured_value"].value, case.facts["schedule_total"].value
    if not isinstance(stated, int) or not isinstance(total, int) or stated == total:
        return []
    extra, parts = case.not_on_application(), [x.total for x in case.places]
    shared = len(parts) - len(extra)
    return [ValueBar(label="Schedule", total=total, parts=parts, extra_from=shared if extra else None), ValueBar(label="Application", total=stated, parts=parts[:shared] if extra else [stated])]


def present(case: Case, gate: Gate, items: list[Item], findings: list[Finding], files: list[File], steps: list[Step], calls: list[ModelCall]) -> Prepared:
    f, advice = case.facts, recommend(case, gate, items)
    tiv, stated, total = case.value.value, f["total_insured_value"].value, f["schedule_total"].value
    differ = isinstance(stated, int) and isinstance(total, int) and stated != total
    return Prepared(
        id=case.id, insured=show(f["named_insured"].value) if f["named_insured"].value else "Name not given", business=sentence(case.business) or show(f["operations"].value),
        broker=str(f["broker_firm"].value or ""), broker_contact=str(f["broker_contact"].value or ""), effective=show(f["effective_date"].value),
        tiv=tiv if isinstance(tiv, int) else None, badge=f"{'Application' if stated < total else 'Schedule'} says {millions(min(stated, total))}" if differ else None,
        finding=headline(case, gate, items, advice.because), files=files,
        facts=[*insured(case), *property_facts(case, items), *liability(case), *losses(case)], items=items, findings=findings, rules=gate.rules,
        recommendation=advice, authority=gate.authority, bars=bars(case), email=draft(case, items, findings), steps=steps, calls=calls,
        guide_version=guide.VERSION, authority_version=guide.AUTHORITY_VERSION)
