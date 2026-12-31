"""The queue of files to prepare. Runs cost money, so each one is counted, limited and never tried more than twice."""
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from tarnfield.changes import in_words
from tarnfield.contract import Prepared, Source, Step

from . import cases, record
from .cases import Case
from .database import CAP_LOCK, saving
from .errors import need
from .logs import log
from .people import COMPLIANCE, User
from .settings import Settings

MAX_ATTEMPTS = 2
STALE_AFTER = "60 seconds"


@dataclass(frozen=True)
class Claim:
    """One attempt at a run. Writes from an attempt that has been replaced are ignored."""
    id: int
    attempt: int
    workspace: int
    submission: str
    requested_by: str
    folder: UUID | None  # Where an upload is kept. None for a sample


def check_allowance(conn: psycopg.Connection, visitor: int, settings: Settings) -> None:
    """Counts attempts, because a retry costs money too, and looks across workspaces, so that a reset doesn't refill the allowance."""
    used = conn.execute("""
        SELECT coalesce(sum(n), 0) AS everyone, coalesce(sum(n) FILTER (WHERE visitor = %s), 0) AS mine
        FROM (SELECT w.visitor, CASE WHEN state = 'queued' THEN greatest(attempts, 1) ELSE attempts END AS n
              FROM runs JOIN workspaces w ON w.id = runs.workspace WHERE requested_at >= date_trunc('day', now())) AS today""", (visitor,)).fetchone()
    need(used["mine"] < settings.runs_per_visitor, 429, f"You've reached today's limit of {settings.runs_per_visitor} files. Try again tomorrow.")
    need(used["everyone"] < settings.runs_per_day, 429, "Today's limit for preparing files has been reached. Try again tomorrow.")


def request(conn: psycopg.Connection, case: Case, user: User, visitor: int, settings: Settings) -> None:
    need(user.role != COMPLIANCE, 403, "Compliance can read files but not change them.")
    need(case.stage != "decided", 409, "A decision is recorded. The file is closed to changes.")
    need(not case.decisions, 409, "This file has been referred, so it can't be prepared again.")
    need(not case.run or case.run["state"] not in ("queued", "running"), 409, "This file is already being prepared.")
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (CAP_LOCK,))
    check_allowance(conn, visitor, settings)
    conn.execute("INSERT INTO runs (workspace, submission, requested_by) VALUES (%s, %s, %s)", (case.workspace, case.id, user.name))


def claim(pool: ConnectionPool) -> Claim | None:
    with pool.connection() as conn:
        row = conn.execute(f"""
            UPDATE runs SET state = 'running', attempts = attempts + 1, heartbeat_at = now() WHERE id = (
              SELECT id FROM runs
              WHERE (state = 'queued' OR (state = 'running' AND heartbeat_at < now() - interval '{STALE_AFTER}'))
                AND attempts < {MAX_ATTEMPTS}
              ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING id, attempts AS attempt, workspace, submission, requested_by,
              (SELECT folder FROM uploads u WHERE u.workspace = runs.workspace AND u.submission = runs.submission)""").fetchone()
    return Claim(**row) if row else None


def give_up_on_stale(pool: ConnectionPool) -> None:
    """Fails runs whose worker died on the last attempt."""
    with pool.connection() as conn:
        rows = conn.execute(f"""SELECT id, attempts AS attempt, workspace, submission, requested_by, NULL AS folder FROM runs
                                WHERE attempts >= {MAX_ATTEMPTS} AND (state = 'queued' OR (state = 'running' AND heartbeat_at < now() - interval '{STALE_AFTER}'))""").fetchall()
    for r in rows:
        fail(pool, Claim(**r), "This file couldn't be prepared. Try again, or read the documents yourself.")


def heartbeat(pool: ConnectionPool, claim: Claim) -> None:
    with pool.connection() as conn:
        conn.execute("UPDATE runs SET heartbeat_at = now() WHERE id = %s AND attempts = %s AND state = 'running'", (claim.id, claim.attempt))


def add_step(pool: ConnectionPool, claim: Claim, step: Step) -> bool:
    """False when this attempt has been replaced or cancelled, so the worker can stop spending."""
    with pool.connection() as conn:
        mine = conn.execute("UPDATE runs SET heartbeat_at = now() WHERE id = %s AND attempts = %s AND state = 'running' RETURNING 1", (claim.id, claim.attempt)).fetchone()
        if mine:
            conn.execute("INSERT INTO run_steps (run, attempt, step) VALUES (%s, %s, %s)", (claim.id, claim.attempt, Jsonb(step.model_dump())))
    return bool(mine)


def put_back(pool: ConnectionPool, claim: Claim) -> None:
    """Frees the run for its next attempt without waiting for the heartbeat to go stale."""
    with pool.connection() as conn:
        conn.execute("UPDATE runs SET state = 'queued' WHERE id = %s AND attempts = %s AND state = 'running'", (claim.id, claim.attempt))


def _finish(conn: psycopg.Connection, claim: Claim, state: str, error: str | None = None, result: int | None = None) -> bool:
    return bool(conn.execute("""UPDATE runs SET state = %s, error = %s, result = %s, finished_at = now()
                                WHERE id = %s AND attempts = %s AND state IN ('queued', 'running') RETURNING 1""",
                             (state, error, result, claim.id, claim.attempt)).fetchone())


def fail(pool: ConnectionPool, claim: Claim, message: str) -> None:
    with saving(pool) as conn:
        cases.lock(conn, claim.workspace, claim.submission)
        if _finish(conn, claim, "failed", error=message):
            record.add(conn, claim.workspace, claim.submission, "Agents", "Failed", "The file couldn't be prepared", [("Why", message), ("Started by", claim.requested_by)])
            log("run_failed", run=claim.id, submission=claim.submission, attempt=claim.attempt)


def succeed(pool: ConnectionPool, claim: Claim, prepared: Prepared) -> None:
    with saving(pool) as conn:
        cases.lock(conn, claim.workspace, claim.submission)
        result = conn.execute("INSERT INTO results (prepared) VALUES (%s) RETURNING id", (Jsonb(prepared.model_dump()),)).fetchone()["id"]
        if not _finish(conn, claim, "done", result=result):
            conn.rollback()
            return
        conn.execute("UPDATE submissions SET result = %s WHERE workspace = %s AND id = %s", (result, claim.workspace, claim.submission))
        # An underwriter accepted the items as they were. They have to look again.
        cleared = conn.execute("DELETE FROM item_statuses WHERE workspace = %s AND submission = %s AND status = 'acknowledged'", (claim.workspace, claim.submission)).rowcount
        extra = [("Started by", claim.requested_by)] + ([("Accepted items to look at again", str(cleared))] if cleared else [])
        reply = cases.load(conn, claim.workspace, claim.submission).reply
        changed = [("Changed by the reply", in_words(c)) for c in reply.changes] or [("Changed by the reply", "Nothing")] if reply else []
        record.add(conn, claim.workspace, claim.submission, "Agents", "Prepared", *prepared_event(prepared, changed + extra))
        log("run_done", run=claim.id, submission=claim.submission, attempt=claim.attempt, model_calls=len(prepared.calls))


LINKS = {"certain": "direct", "likely": "likely", "possible": "possible"}
STATES = {"verified": "confirmed", "unverified": "not confirmed", "conflict": "documents disagree", "missing": "missing", "corrected": "corrected"}


def _from(sources: list[Source]) -> str:
    return "; ".join(dict.fromkeys(s.label for s in sources)) or "no source"


def prepared_event(p: Prepared, extra: list[tuple[str, str]] = []) -> tuple[str, list[tuple[str, str]]]:
    """Everything the recommendation rests on, so the record can be read without the rest of the system."""
    summary = p.recommendation.summary
    return f"File prepared. Recommended: {summary[:1].lower()}{summary[1:]}", [
        *(("Reason", f"{r.text}{f' (guide {r.rule})' if r.rule else ''}") for r in p.recommendation.because),
        *(("Finding", f"{f.headline}. {f.detail} How closely linked: {LINKS[f.link]}. Source {'confirmed' if f.quotes_checked else 'not confirmed'}. From: {_from(f.sources)}") for f in p.findings),
        *(("Open item", f"{i.title}. {i.detail} From: {_from(i.sources)}") for i in p.items),
        *(("Information", f"{f.label}: {f.value} ({STATES[f.state]}). From: {_from(f.sources)}") for f in p.facts),
        *(("Rule", f"{r.id} {r.title}: {r.result}. {r.because}") for r in p.rules),
        ("Appetite guide", f"Version {p.guide_version}"), ("Authority table", f"Version {p.authority_version}"),
        ("AI model", ", ".join(sorted({c.model for c in p.calls})) or "None"), ("SHA-256 of the full result", sha256(p.model_dump_json().encode()).hexdigest()), *extra]
