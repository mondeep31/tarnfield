"""One submission after the model has read it and code has checked it. Rules and open items are worked out from this."""
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel

from .contract import DocKind
from .documents import Document
from .records import Record, sent_by_another_broker
from .schedule import Location, Schedule, choose, read_schedule
from .schema import Application, BrokerReply, CoveringNote
from .verify import Fact, Losses, LossLine, check, combine_losses, each, loss_runs, merge, quoted
from .wording import plain_name

NEEDED: tuple[DocKind, ...] = ("application", "schedule", "loss_runs", "covering_note")


@dataclass
class Reading:
    """What the model said one document contains."""
    kind: DocKind
    doc: Document
    answer: BaseModel


@dataclass
class Case:
    id: str
    received: date
    present: set[DocKind]
    facts: dict[str, Fact]
    schedule: Schedule | None
    losses: Losses | None
    business: str = ""
    duplicates: list[Record] = field(default_factory=list)
    replies: dict[str, date] = field(default_factory=dict)  # Files that came with a later reply, and when

    @property
    def loss_runs_sent(self) -> date:
        """Loss runs that came with a reply are judged by the day they came."""
        return next((self.replies[s.file] for s in self.facts["valued"].sources if s.file in self.replies), self.received)

    @property
    def places(self) -> list[Location]:
        return self.schedule.places if self.schedule else []

    @property
    def lines(self) -> list[LossLine]:
        return self.losses.lines if self.losses else []

    @property
    def absent(self) -> list[DocKind]:
        return [k for k in NEEDED if k not in self.present]

    @property
    def value(self) -> Fact:
        """The total insured value. When the documents disagree, judge by the higher one."""
        either = (self.facts["schedule_total"], self.facts["total_insured_value"])
        return max((f for f in either if isinstance(f.value, int)), key=lambda f: (f.value, f.state == "verified"), default=self.facts["total_insured_value"])

    def not_on_application(self) -> list[Location]:
        """The last rows of the schedule, when the rows above them match the application exactly."""
        count, total = self.facts["location_count"].value, self.facts["total_insured_value"].value
        if isinstance(count, int) and 0 < count < len(self.places) and sum(x.total for x in self.places[:count]) == total:
            return self.places[count:]
        return []


def _facts(shape: type[BaseModel], readings: list[Reading], first_wins: tuple[str, ...] = ()) -> dict[str, Fact]:
    """Every quoted field of one kind of document. When none was sent, every fact is missing."""
    found = [each(shape, r.answer, r.doc) for r in readings]
    return {name: merge([f[name] for f in found], name in first_wins) if found else Fact(name) for name in quoted(shape)}


def _add_answers(facts: dict[str, Fact], replies: list[Reading]) -> None:
    """An answer in a reply fills a gap. If it contradicts the application, `merge` leaves it for a person."""
    for name in set(quoted(BrokerReply)) - set(quoted(CoveringNote)):
        facts[name] = merge([facts[name], *(check(name, getattr(r.answer, name), r.doc) for r in replies)])


def _replaces(new: tuple[Reading, dict[str, Fact], Losses], old: tuple[Reading, dict[str, Fact], Losses]) -> bool:
    """True when a reply holds a newer edition of the same loss runs: same insured, later date, and every earlier year and loss is still in it."""
    (sent, facts, losses), (sent_before, facts_before, losses_before) = new, old
    if not sent.doc.arrived or sent_before.doc.arrived == sent.doc.arrived or losses.incurred.state != "verified":
        return False
    valued, valued_before = facts["valued"], facts_before["valued"]
    if {valued.state, valued_before.state} != {"verified"} or valued.value <= valued_before.value:
        return False
    return (plain_name(facts["loss_runs_insured"].value) == plain_name(facts_before["loss_runs_insured"].value) and bool(losses_before.premiums)
            and losses_before.premiums.keys() <= losses.premiums.keys() and {x.date for x in losses_before.lines} <= {x.date for x in losses.lines})


def assemble(id: str, received: date, readings: list[Reading]) -> Case:
    """Everything after the model has read the files. Pure code."""
    of = lambda kind: [r for r in readings if r.kind == kind]  # noqa: E731
    applications = of("application")
    notes = sorted(of("covering_note"), key=lambda r: r.doc.arrived or date.min)  # The first email names the broker, not a reply signed "Sofia"
    facts = {**_facts(Application, applications), **_facts(CoveringNote, notes, ("broker_contact", "broker_firm"))}
    _add_answers(facts, [r for r in notes if isinstance(r.answer, BrokerReply)])
    losses = None
    read = [(r, *loss_runs(r.answer, r.doc)) for r in of("loss_runs")]
    if runs := [(found, lost) for r, found, lost in read if not any(_replaces(other, (r, found, lost)) for other in read)]:
        loss_facts, losses = combine_losses(runs)
        facts |= {**loss_facts, "incurred": losses.incurred}
        # One loss run in another name is enough to ask about.
        others = [f["loss_runs_insured"] for f, _ in runs if plain_name(f["loss_runs_insured"].value) != plain_name(facts["named_insured"].value)]
        facts["loss_runs_insured"] = others[0] if others else loss_facts["loss_runs_insured"]
    else:
        facts |= {k: Fact(k) for k in ("loss_runs_insured", "valued", "incurred")}
    schedules = [read_schedule(r.answer, r.doc) for r in of("schedule")]
    schedule = choose(schedules) if schedules else None
    facts["schedule_total"] = schedule.total if schedule else Fact("schedule_total")
    case = Case(id, received, {r.kind for r in readings}, facts, schedule, losses, applications[0].answer.business if applications else "",
                replies={r.doc.name: r.doc.arrived for r in readings if r.doc.arrived})
    case.duplicates = sent_by_another_broker(id, facts["fein"].value, facts["broker_firm"].value, facts["effective_date"].value, received)
    return case
