"""The queue of files to prepare. Runs cost money, so each one is counted, limited and never tried more than twice."""
from dataclasses import dataclass

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from tarnfield.contract import Prepared, Step

from . import cases, record
from .cases import Case
from .database import CAP_LOCK
from .errors import need
from .logs import log
from .people import COMPLIANCE, User

MAX_ATTEMPTS = 2
STALE_AFTER = "60 seconds"


@dataclass(frozen=True)
class Claim:
    """One attempt at a run. Writes from an attempt that has been replaced are ignored."""
    run: int
    attempt: int
    workspace: int
    submission: str
    requested_by: str


def request(conn: psycopg.Connection, case: Case, user: User, per_day: int) -> None:
    need(user.role != COMPLIANCE, 403, "Compliance can read files but not change them.")
    need(case.stage != "decided", 409, "A decision is recorded. The file is closed to changes.")
    need(not case.decisions, 409, "This file has been referred, so it can't be prepared again.")
    need(not case.run or case.run["state"] not in ("queued", "running"), 409, "This file is already being prepared.")
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (CAP_LOCK,))
    # Counts attempts in every workspace: a retry costs money too, and a reset must not refill the allowance.
    used = conn.execute("""SELECT coalesce(sum(CASE WHEN state = 'queued' THEN greatest(attempts, 1) ELSE attempts END), 0) AS n
                           FROM runs WHERE requested_at >= date_trunc('day', now())""").fetchone()["n"]
    need(used < per_day, 429, f"Today's limit of {per_day} preparations has been reached. Try again tomorrow.")
    conn.execute("INSERT INTO runs (workspace, submission, requested_by) VALUES (%s, %s, %s)", (case.workspace, case.id, user.name))


def claim(pool: ConnectionPool) -> Claim | None:
    with pool.connection() as conn:
        row = conn.execute(f"""
            UPDATE runs SET state = 'running', attempts = attempts + 1, heartbeat_at = now() WHERE id = (
              SELECT id FROM runs
              WHERE (state = 'queued' OR (state = 'running' AND heartbeat_at < now() - interval '{STALE_AFTER}'))
                AND attempts < {MAX_ATTEMPTS} AND workspace = (SELECT max(id) FROM workspaces)
              ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)
            RETURNING id, attempts, workspace, submission, requested_by""").fetchone()
    return Claim(row["id"], row["attempts"], row["workspace"], row["submission"], row["requested_by"]) if row else None


def give_up_on_stale(pool: ConnectionPool) -> None:
    """Fails runs whose worker died on the last attempt."""
    with pool.connection() as conn:
        rows = conn.execute(f"""SELECT id, attempts, workspace, submission, requested_by FROM runs
                                WHERE attempts >= {MAX_ATTEMPTS} AND (state = 'queued' OR (state = 'running' AND heartbeat_at < now() - interval '{STALE_AFTER}'))""").fetchall()
    for r in rows:
        fail(pool, Claim(r["id"], r["attempts"], r["workspace"], r["submission"], r["requested_by"]),
             "Preparing this file stopped partway, twice. A person needs to read it.")


def heartbeat(pool: ConnectionPool, claim: Claim) -> None:
    with pool.connection() as conn:
        conn.execute("UPDATE runs SET heartbeat_at = now() WHERE id = %s AND attempts = %s AND state = 'running'", (claim.run, claim.attempt))


def add_step(pool: ConnectionPool, claim: Claim, step: Step) -> bool:
    """False when this attempt has been replaced or cancelled, so the worker can stop spending."""
    with pool.connection() as conn:
        mine = conn.execute("UPDATE runs SET heartbeat_at = now() WHERE id = %s AND attempts = %s AND state = 'running' RETURNING 1", (claim.run, claim.attempt)).fetchone()
        if mine:
            conn.execute("INSERT INTO run_steps (run, attempt, step) VALUES (%s, %s, %s)", (claim.run, claim.attempt, Jsonb(step.model_dump())))
    return bool(mine)


def put_back(pool: ConnectionPool, claim: Claim) -> None:
    """For a worker told to stop, so the next one needn't wait for the heartbeat to go stale."""
    with pool.connection() as conn:
        conn.execute("UPDATE runs SET state = 'queued' WHERE id = %s AND attempts = %s AND state = 'running'", (claim.run, claim.attempt))


def _finish(conn: psycopg.Connection, claim: Claim, state: str, error: str | None = None, result: Prepared | None = None) -> bool:
    return bool(conn.execute("""UPDATE runs SET state = %s, error = %s, result = %s, finished_at = now()
                                WHERE id = %s AND attempts = %s AND state IN ('queued', 'running') RETURNING 1""",
                             (state, error, Jsonb(result.model_dump()) if result else None, claim.run, claim.attempt)).fetchone())


def fail(pool: ConnectionPool, claim: Claim, message: str) -> None:
    with pool.connection() as conn:
        cases.lock(conn, claim.submission, claim.workspace)
        if _finish(conn, claim, "failed", error=message):
            record.add(conn, claim.workspace, claim.submission, "Agents", "Failed", "The file could not be prepared", [("Why", message), ("Started by", claim.requested_by)])
            log("run_failed", run=claim.run, submission=claim.submission, attempt=claim.attempt)


def succeed(pool: ConnectionPool, claim: Claim, prepared: Prepared) -> None:
    with pool.connection() as conn:
        cases.lock(conn, claim.submission, claim.workspace)
        if not _finish(conn, claim, "done", result=prepared):
            return
        conn.execute("UPDATE submissions SET prepared = %s WHERE workspace = %s AND id = %s", (Jsonb(prepared.model_dump()), claim.workspace, claim.submission))
        # An underwriter accepted the items as they were. They have to look again.
        cleared = conn.execute("DELETE FROM item_statuses WHERE workspace = %s AND submission = %s AND status = 'acknowledged'", (claim.workspace, claim.submission)).rowcount
        extra = [("Started by", claim.requested_by)] + ([("Accepted items reopened", str(cleared))] if cleared else [])
        record.add(conn, claim.workspace, claim.submission, "Agents", "Prepared", *prepared_event(prepared, extra))
        log("run_done", run=claim.run, submission=claim.submission, attempt=claim.attempt, model_calls=len(prepared.calls))


def prepared_event(p: Prepared, extra: list[tuple[str, str]] = []) -> tuple[str, list[tuple[str, str]]]:
    blank = sum(f.state == "missing" for f in p.facts)
    summary = p.recommendation.summary
    return f"File prepared. Recommended: {summary[:1].lower()}{summary[1:]}", [
        ("Facts", f"{len(p.facts)}, of which {blank} missing"), ("Open items", str(len(p.items))), ("Findings", str(len(p.findings))),
        ("Appetite guide", f"Version {p.guide_version}"), ("Authority table", f"Version {p.authority_version}"),
        ("Model", ", ".join(sorted({c.model for c in p.calls})) or "None"), *extra]
