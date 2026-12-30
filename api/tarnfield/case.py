"""One submission after the model has read it and code has checked it. Rules and open items are worked out from this."""
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel

from .contract import DocKind
from .documents import Document
from .records import Record, sent_by_another_broker
from .schedule import Location, Schedule, choose, read_schedule
from .schema import Application, CoveringNote
from .verify import Fact, Losses, LossLine, combine_losses, each, loss_runs, merge, quoted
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


def assemble(id: str, received: date, readings: list[Reading]) -> Case:
    """Everything after the model has read the files. Pure code."""
    of = lambda kind: [r for r in readings if r.kind == kind]  # noqa: E731
    applications = of("application")
    facts = {**_facts(Application, applications), **_facts(CoveringNote, of("covering_note"), ("broker_contact", "broker_firm"))}
    losses = None
    if runs := [loss_runs(r.answer, r.doc) for r in of("loss_runs")]:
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
    case = Case(id, received, {r.kind for r in readings}, facts, schedule, losses, applications[0].answer.business if applications else "")
    case.duplicates = sent_by_another_broker(id, facts["fein"].value, facts["broker_firm"].value, facts["effective_date"].value, received)
    return case
