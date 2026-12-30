"""The record of what happened to a submission. Events are only ever added, and each one's hash covers the one before.

Check every chain: python -m server.record
"""
import hashlib
import json
import sys
from datetime import UTC, datetime

import psycopg
from psycopg.types.json import Jsonb

from tarnfield.contract import RecordEvent

FIRST_PREV = "0" * 64


def iso(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def digest(prev: str, seq: int, at: str, actor: str, kind: str, text: str, detail: list) -> str:
    """The compact form is what JSON.stringify writes, so a browser can repeat the check."""
    body = {"seq": seq, "at": at, "actor": actor, "kind": kind, "text": text, "detail": detail}
    return hashlib.sha256((prev + json.dumps(body, ensure_ascii=False, separators=(",", ":"))).encode()).hexdigest()


def add(conn: psycopg.Connection, workspace: int, submission: str, actor: str, kind: str, text: str,
        detail: list[tuple[str, str]] = [], at: datetime | None = None) -> None:
    """The caller holds the lock on the submission's row, so two events can't take the same number."""
    last = conn.execute("SELECT seq, hash FROM record WHERE workspace = %s AND submission = %s ORDER BY seq DESC LIMIT 1", (workspace, submission)).fetchone()
    seq, prev = (last["seq"] + 1, last["hash"]) if last else (1, FIRST_PREV)
    at = at or datetime.now(UTC)
    at = at.replace(microsecond=at.microsecond // 1000 * 1000)  # The hash covers milliseconds, so store no more than that.
    pairs = [list(d) for d in detail]
    conn.execute(
        "INSERT INTO record (workspace, submission, seq, at, actor, kind, text, detail, prev, hash) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (workspace, submission, seq, at, actor, kind, text, Jsonb(pairs), prev, digest(prev, seq, iso(at), actor, kind, text, pairs)))


def events(conn: psycopg.Connection, workspace: int, submission: str) -> list[RecordEvent]:
    rows = conn.execute("SELECT seq, at, actor, kind, text, detail, hash, prev FROM record WHERE workspace = %s AND submission = %s ORDER BY seq", (workspace, submission))
    return [RecordEvent(**{**r, "at": iso(r["at"])}) for r in rows]


def first_break(chain: list[RecordEvent]) -> int | None:
    """The number of the first event that doesn't follow from the one before. None when the chain is whole."""
    prev = FIRST_PREV
    for seq, e in enumerate(chain, 1):
        if e.seq != seq or e.prev != prev or e.hash != digest(prev, e.seq, e.at, e.actor, e.kind, e.text, [list(d) for d in e.detail]):
            return seq
        prev = e.hash
    return None


def check_all(conn: psycopg.Connection) -> tuple[int, list[tuple[int, str, int]]]:
    """How many chains there are, and where each broken one breaks."""
    chains = conn.execute("SELECT workspace, id FROM submissions ORDER BY workspace, id").fetchall()
    found = [(c["workspace"], c["id"], first_break(events(conn, c["workspace"], c["id"]))) for c in chains]
    return len(chains), [(w, s, seq) for w, s, seq in found if seq is not None]


def main() -> None:
    from .database import open_pool
    from .settings import Settings
    with open_pool(Settings.from_env().database_url) as pool, pool.connection() as conn:
        total, broken = check_all(conn)
    for workspace, submission, seq in broken:
        print(f"Workspace {workspace}, {submission}: broken at event {seq}")
    print(f"{total - len(broken)} of {total} records are intact")
    sys.exit(bool(broken))


if __name__ == "__main__":
    main()
