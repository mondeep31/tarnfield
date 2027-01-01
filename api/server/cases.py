"""Loads a submission and works out what to show. What the pipeline prepared is never edited: corrections and statuses are laid over it."""
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

import psycopg

from tarnfield.changes import changes
from tarnfield.contract import Decision, File, Prepared, Reply, Row, Run, Step, Submission

from . import limits
from .errors import Refused
from .people import by_name
from .record import iso

LATE_AFTER = timedelta(hours=24)
SAME_DAY = timedelta(hours=8)  # A working day, for a file that can be answered at once

LOAD = """
SELECT s.*, res.prepared, old.prepared AS prepared_before, u.folder,
  (SELECT jsonb_object_agg(c.fact, jsonb_build_object('value', c.value, 'by', c.by))
     FROM (SELECT DISTINCT ON (fact) fact, value, by FROM corrections WHERE workspace = s.workspace AND submission = s.id ORDER BY fact, id DESC) c) AS corrections,
  (SELECT jsonb_object_agg(i.item, jsonb_build_object('status', i.status, 'by', i.by))
     FROM item_statuses i WHERE i.workspace = s.workspace AND i.submission = s.id) AS statuses,
  (SELECT to_jsonb(e) FROM emails e WHERE e.workspace = s.workspace AND e.submission = s.id
     AND (s.replied_at IS NULL OR e.sent_at > s.replied_at) ORDER BY e.id DESC LIMIT 1) AS email,  -- One still waiting for an answer
  (SELECT jsonb_agg(to_jsonb(d) ORDER BY d.id) FROM decisions d WHERE d.workspace = s.workspace AND d.submission = s.id) AS decisions,
  (SELECT jsonb_build_object('id', r.id, 'state', r.state, 'attempts', r.attempts, 'error', r.error)
     FROM runs r WHERE r.workspace = s.workspace AND r.submission = s.id ORDER BY r.id DESC LIMIT 1) AS run
FROM submissions s LEFT JOIN results res ON res.id = s.result
  LEFT JOIN results old ON old.id = s.before AND s.before <> s.result
  LEFT JOIN uploads u ON u.workspace = s.workspace AND u.submission = s.id
WHERE s.workspace = %(workspace)s
"""


@dataclass
class Case:
    workspace: int
    id: str
    received_at: datetime
    stage: str
    owner: str
    files: list[str]
    prepared: Prepared | None  # With corrections and statuses applied
    decisions: list[Decision]
    asked_about: list[str]
    run: dict | None
    folder: UUID | None  # Where added files are kept. None for a sample nobody has added to
    reply: Reply | None = None
    labels: list[tuple[str, str]] = field(default_factory=list)  # Added to every event made through this case

    @property
    def status(self) -> str:
        if self.run and self.run["state"] in ("queued", "running"):
            return "preparing"
        if self.prepared:  # Also after a later run failed: the earlier result still stands.
            return self.stage
        return "failed" if self.run else "preparing"


def _apply(prepared: Prepared, corrections: dict, statuses: dict, email: dict | None) -> Prepared:
    changed = set()
    for fact in prepared.facts:
        if fix := corrections.get(fact.id):
            if fix["value"] != fact.value:
                changed.add(fact.id)
            fact.was, fact.value, fact.by, fact.state = fact.value, fix["value"], fix["by"], "corrected"
            if fact.headline is not None:
                fact.headline = fact.value
            if fact.id == "named_insured":
                prepared.insured = fact.value
            if fact.id == "effective_date":
                prepared.effective = fact.value
    for item in prepared.items:
        if set_by := statuses.get(item.id):
            item.status, item.by = set_by["status"], set_by["by"]
    if email:
        prepared.email.sent_by, prepared.email.body = email["sent_by"], email["body"]
    prepared.tiv = limits.value_to_use(prepared, corrections.get(limits.VALUE_FACT, {}).get("value"))
    prepared.authority = limits.authority_needed(prepared, prepared.tiv, changed)
    return prepared


def what_changed(before: Prepared, after: Prepared, files: list[str]) -> tuple[list[str], list]:
    """The files that came with the latest reply, and what they changed."""
    new = sorted(set(files) - {f.name for f in before.files})
    return new, changes(before, after, set(new))


def _case(row: dict) -> Case:
    prepared = Prepared.model_validate(row["prepared"]) if row["prepared"] else None
    reply = None
    if prepared and row["prepared_before"]:  # Compared before people's corrections are laid over it
        new, changed = what_changed(Prepared.model_validate(row["prepared_before"]), prepared, row["files"])
        reply = Reply(at=iso(row["replied_at"]), files=new, changes=changed)
    if prepared:
        prepared = _apply(prepared, row["corrections"] or {}, row["statuses"] or {}, row["email"])
    decisions = [Decision(**{**d, "to": d["referred_to"], "at": iso(datetime.fromisoformat(d["at"]))}) for d in row["decisions"] or []]
    return Case(row["workspace"], row["id"], row["received_at"], row["stage"], row["owner"], row["files"], prepared, decisions,
                row["email"]["asked_about"] if row["email"] else [], row["run"], row["folder"], reply)


def workspace_of(conn: psycopg.Connection, visitor: int) -> int:
    return conn.execute("SELECT max(id) AS id FROM workspaces WHERE visitor = %s", (visitor,)).fetchone()["id"]


def load(conn: psycopg.Connection, workspace: int, id: str) -> Case:
    """The workspace is always part of the question, so another visitor's submission is simply not found."""
    row = conn.execute(LOAD + "AND s.id = %(id)s", {"workspace": workspace, "id": id}).fetchone()
    if not row:
        raise Refused(404, "There is no submission with this number.")
    return _case(row)


def lock(conn: psycopg.Connection, workspace: int, id: str) -> Case:
    """Waits for anyone else changing this submission, then loads what they left."""
    conn.execute("SELECT 1 FROM submissions WHERE workspace = %s AND id = %s FOR UPDATE", (workspace, id))
    return load(conn, workspace, id)


def load_all(conn: psycopg.Connection, workspace: int) -> list[Case]:
    return [_case(r) for r in conn.execute(LOAD + "ORDER BY s.received_at, s.id", {"workspace": workspace})]


def questions(prepared: Prepared) -> list[str]:
    """Items and findings the broker could be asked about."""
    return [x.id for x in (*prepared.items, *prepared.findings) if x.ask]


def fit(prepared: Prepared | None) -> str:
    """Whether a file can be answered the day it arrives. Findings don't count: the broker sent everything, and a person judges the rest."""
    if prepared is None:
        return ""
    if prepared.recommendation.action == "decline":
        return "outside"
    return "" if any(i.ask for i in prepared.items) else "complete"


def _count(n: int) -> str:
    return f"{n} item{'' if n == 1 else 's'}"


def next_step(case: Case) -> str:
    match case.status:
        case "preparing":
            if not case.run:
                return "Not prepared yet"
            return "Being prepared" if case.run["state"] == "running" else "Waiting to be prepared"
        case "failed":
            return "Could not be prepared"
        case "assistant":
            if fit(case.prepared) == "outside":
                return "Outside the guide: pass on now"
            n = len(questions(case.prepared))
            return f"Ask the broker about {_count(n)}" if n else "Complete: pass on today"
        case "broker":
            return f"Asked about {_count(len(case.asked_about))}"
        case "ready":
            advice, owner = case.prepared.recommendation, by_name(case.owner)
            if advice.action == "refer" and advice.because and owner and owner.role == case.prepared.authority:
                return f"Decide: {advice.because[0].short}"
            return f"Recommended: {advice.action}"
        case "referred":
            return f"Referred by {case.decisions[-1].by}"
    return "Decided to quote" if case.decisions[-1].action == "quote" else "Declined"


def to_row(case: Case) -> Row:
    p, status = case.prepared, case.status
    late = status not in ("broker", "decided") and datetime.now(UTC) - case.received_at > (SAME_DAY if fit(p) else LATE_AFTER)
    return Row(id=case.id, insured=p.insured if p else "", business=p.business if p else "", broker=p.broker if p else "", tiv=p.tiv if p else None,
               effective=p.effective if p else "", received=iso(case.received_at), late=late, fit=fit(p), status=status, next=next_step(case), owner=case.owner)


def to_submission(conn: psycopg.Connection, case: Case) -> Submission:
    if case.run:
        rows = conn.execute("SELECT step FROM run_steps WHERE run = %s AND attempt = %s ORDER BY id", (case.run["id"], case.run["attempts"]))
        run = Run(state=case.run["state"], steps=[Step(**r["step"]) for r in rows], error=case.run["error"])
    else:
        run = Run(state="done" if case.prepared else "none", steps=case.prepared.steps if case.prepared else [])
    kinds = {f.name: f.kind for f in case.prepared.files} if case.prepared else {}
    files = [File(name=name, kind=kinds.get(name, "other")) for name in case.files]
    return Submission(**to_row(case).model_dump(), prepared=case.prepared, decisions=case.decisions, run=run, files=files, reply=case.reply,
                      goes_to=limits.who_decides(case.prepared).name if case.prepared else "")
