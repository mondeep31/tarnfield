"""Finds conflicts, gaps and stale documents. Plain code, so the same file always gives the same answer.

Each item carries its own question for the broker, or None when only Tarnfield can settle it.
"""
from collections.abc import Callable
from datetime import date

from . import records
from .case import Case
from .contract import Item
from .guide import LOSS_RUN_MAX_DAYS
from .rules import cooking, older_buildings
from .rules import dust as dust_rule
from .schedule import at
from .wording import count, day, dollars, join, lower_first, plain_name, show, towns

LABELS = {
    "named_insured": "named insured", "fein": "FEIN", "operations": "operations", "effective_date": "effective date", "location_count": "number of locations",
    "total_insured_value": "total insured value", "ammonia_refrigeration": "refrigerant", "process_safety_plan": "ammonia safety plan",
    "commercial_cooking": "commercial cooking", "hood_suppression": "hood suppression", "hood_serviced": "hood service date", "combustible_dust": "combustible dust",
    "dust_hazard_analysis": "dust hazard analysis", "sells_alcohol": "alcohol sales", "alcohol_receipts_share": "alcohol share of receipts",
    "broker_contact": "broker contact", "broker_firm": "broker firm", "target_premium": "target premium", "cover_requested": "cover requested", "expiring_terms": "expiring terms", "says_no_open_claims": "claims statement",
    "loss_runs_insured": "insured on the loss runs", "valued": "loss run date", "incurred": "loss figures", "schedule_total": "schedule of values",
}


def values(case: Case) -> Item | None:
    stated, listed = case.facts["total_insured_value"], case.facts["location_count"]
    if case.schedule is None:
        return Item(id="values", kind="missing", title="No schedule of values", detail="Values and locations can't be checked without it.", sources=stated.sources, ask="Please send the schedule of values, with the address, year built, roof year, sprinklers and values for each location.")
    total, places = case.schedule.total, case.places
    # A figure code couldn't verify may be a misreading, so it gets its own item instead of being called a conflict.
    counts_differ = listed.state == "verified" and listed.value != len(places)
    values_differ = stated.state == "verified" and stated.value != total.value
    if not counts_differ and not values_differ:
        return None
    extra = case.not_on_application()
    title = f"{len(places)} locations on schedule, {show(listed.value)} on application" if counts_differ else "Application and schedule values differ"
    detail = f"{dollars(total.value or 0)} on the schedule, {dollars(stated.value) if isinstance(stated.value, int) else show(stated.value)} on the application."
    ask = "The schedule of values and the application don't agree on the locations or the total. Please confirm which is right."
    if extra:
        names = towns([x.address for x in extra])
        detail += f" Only on the schedule: {names}."
        ask = f"Please confirm whether {names} should be covered. {'It is' if len(extra) == 1 else 'They are'} on the schedule of values but not on the application."
    sources = at(extra, "address", "total") if extra else total.sources
    return Item(id="values", kind="conflict", title=title, detail=detail, sources=[*sources, *(stated.sources if values_differ else listed.sources)], ask=ask)


def open_claim(case: Case) -> Item | None:
    says, still_open = case.facts["says_no_open_claims"], [x for x in case.lines if x.open]
    if says.value != "yes" or not still_open:
        return None
    first = max(still_open, key=lambda x: x.incurred)
    what = join([f"{x.date:%B %Y} claim ({lower_first(x.description)})" for x in still_open])
    return Item(id="open_claim", kind="conflict", title=f"Note says no open claims; loss runs show {'one' if len(still_open) == 1 else len(still_open)}",
                detail=f"{first.description}, {first.date:%B %Y}. {dollars(sum(x.reserved for x in still_open))} still reserved.", sources=[*says.sources, *(s for x in still_open for s in x.fact.sources)],
                ask=f"Your note says there are no open claims, but the loss runs show the {what} as open. Please send the current status and any repairs made since.")


def roof(case: Case) -> Item | None:
    blank = [x for x in older_buildings(case) if x.roof_year is None]
    if not blank:
        return None
    names = towns([x.address for x in blank])
    return Item(id="roof", kind="missing", title=f"Roof year: {names}" if len(names) < 38 else f"Roof year for {count(len(blank), 'location')}", detail="Over 20 years old, or no year built, and no roof year. Rule P-07.",
                sources=at(blank, "roof_year"), ask=f"Please send the year the roof was last replaced at {', '.join(x.address for x in blank) if len(blank) > 3 else names}.")


def loss_runs(case: Case) -> Item | None:
    latest = f"valued within the last {LOSS_RUN_MAX_DAYS} days"
    if "loss_runs" in case.absent:
        return Item(id="loss_runs", kind="missing", title="No loss runs", detail="None in the submission, so past claims are unknown. Rule L-04.", sources=[], ask=f"Please send five years of loss runs from the current insurer, {latest}.")
    valued = case.facts["valued"]
    if valued.state == "unverified":
        return None
    if valued.value is None:
        return Item(id="loss_runs", kind="missing", title="Loss runs have no valuation date", detail="Rule L-04 needs one.", sources=valued.sources, ask=f"The loss runs don't show a valuation date. Please send a set {latest}.")
    age = (case.loss_runs_sent - valued.value).days
    if age <= LOSS_RUN_MAX_DAYS:
        return None
    return Item(id="loss_runs", kind="old", title=f"Loss runs {age} days old", detail=f"Valued {day(valued.value)}. Rule L-04 allows {LOSS_RUN_MAX_DAYS} days.", sources=valued.sources,
                ask=f"Please send loss runs {latest}. The ones we have are dated {day(valued.value)}.")


def safety_plan(case: Case) -> Item | None:
    plan = case.facts["process_safety_plan"]
    if not case.facts["ammonia_refrigeration"].value:
        return None
    return Item(id="safety_plan", kind="missing", title="No ammonia safety plan", detail=f'The application says "{plan.value}", but no plan is attached. Rule P-03.' if plan.value else "Not given on the application. Rule P-03.", sources=plan.sources,
                ask="Please send the process safety management plan for the ammonia refrigeration, with the date of the last mechanical integrity inspection.")


def hood(case: Case) -> Item | None:
    rule = cooking(case)
    if rule is None or rule.result == "met" or case.facts["hood_suppression"].state == "unverified":
        return None
    title = {"No hood suppression": "No hood suppression", "Hood suppression is not mentioned": "Hood suppression not mentioned"}.get(rule.because, "Hood service date missing or old")
    return Item(id="hood", kind="missing", title=title, detail=f"{rule.because}. Rule P-08.", sources=rule.sources, ask="Please confirm whether the cooking equipment has a hood suppression system, and send its latest service record from the last six months.")


def dust(case: Case) -> Item | None:
    analysis = case.facts["dust_hazard_analysis"]
    if dust_rule(case) is None or analysis.value == "yes" or analysis.state == "unverified":
        return None
    return Item(id="dust", kind="missing", title="No dust hazard analysis", detail=f"{'The application says there is none' if analysis.value else 'Not given on the application'}. Rule P-05.", sources=analysis.sources or case.facts["combustible_dust"].sources,
                ask="Please send the dust hazard analysis, or tell us when one will be done and how dust is controlled now.")


def liquor(case: Case) -> Item | None:
    share = case.facts["alcohol_receipts_share"]
    if not case.facts["sells_alcohol"].value == "yes" or share.value is not None:
        return None
    return Item(id="liquor", kind="missing", title="Alcohol share of receipts not given", detail="Alcohol is sold. Rule G-04 needs the share.", sources=[*case.facts["sells_alcohol"].sources, *share.sources], ask="Please tell us what percentage of total receipts comes from alcohol.")


def duplicate(case: Case) -> Item | None:
    if not case.duplicates:
        return None
    first = min(case.duplicates, key=lambda r: r["received"])
    ours_first = case.received.isoformat() < first["received"][:10]
    return Item(id="duplicate", kind="conflict", title="Two brokers sent this insured", detail=f"{first['broker']} sent it on {day(date.fromisoformat(first['received'][:10]))}, as {first['id']}. The first to submit is recognised. Rule U-07.",
                sources=[*case.facts["fein"].sources, *(records.source(r["id"]) for r in case.duplicates)],
                ask=None if ours_first else "Please send a broker of record letter signed by the insured.")


def insured_name(case: Case) -> Item | None:
    applicant, insured = case.facts["named_insured"], case.facts["loss_runs_insured"]
    if {applicant.state, insured.state} != {"verified"} or plain_name(applicant.value) == plain_name(insured.value):
        return None
    return Item(id="insured_name", kind="conflict", title="Loss runs are in another name", detail=f"Application: {applicant.value}. Loss runs: {insured.value}.", sources=[*applicant.sources, *insured.sources],
                ask=f"The application is for {applicant.value}, but the loss runs are for {insured.value}. Please explain how they are related, and send loss runs in the applicant's name if there are any.")


def scan(case: Case) -> Item | None:
    unsure = [f for f in case.facts.values() if f.state == "unverified" and f.on_scan]
    if not unsure:
        return None
    sources = {(s.file, s.page): s for f in unsure for s in f.sources}
    return Item(id="scan", kind="unverified", title=f"{count(len(unsure), 'scanned value')} to check", detail=f"Compare with the page: {join([LABELS[f.id] for f in unsure])}. {unsure[0].problem}.", sources=list(sources.values()), ask=None)


CHECKS: tuple[Callable[[Case], Item | None], ...] = (values, open_claim, duplicate, insured_name, hood, roof, loss_runs, safety_plan, dust, liquor, scan)


def to_check(case: Case) -> list[Item]:
    """One item for each value that code could not verify. Values on a scan share the scan item."""
    items = [Item(id=f"check_{f.id}", kind="unverified", title=f"Check the {LABELS[f.id]}", detail=f"Shown as {show(f.value)}. {f.problem}." if f.value is not None else f"{f.problem}.", sources=f.sources, ask=f.ask)
             for f in case.facts.values() if f.state == "unverified" and not f.on_scan]
    if "application" in case.absent:
        items.append(Item(id="check_application", kind="missing", title="No application", detail="The insured, tax ID and operations are not confirmed.", sources=[], ask="Please send the signed application."))
    return items


def open_items(case: Case) -> list[Item]:
    return [item for find in CHECKS if (item := find(case))] + to_check(case)
