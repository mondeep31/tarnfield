"""The record of what happened to a submission. Events are only ever added, and each one's hash covers the one before.

Check every chain: python -m server.record
Also check that nothing was cut off the end: python -m server.record --log FILE   (the API's and worker's output, or - for stdin)
"""
import argparse
import hashlib
import json
import os
import sys
from collections.abc import Iterable
from contextlib import suppress
from datetime import UTC, datetime

import psycopg
from psycopg.types.json import Jsonb

from tarnfield.contract import RecordEvent

from .database import Connection, open_pool

FIRST_PREV = "0" * 64


def iso(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def digest(prev: str, seq: int, at: str, actor: str, kind: str, text: str, detail: list) -> str:
    """The compact form is what JSON.stringify writes, so a browser can repeat the check."""
    body = {"seq": seq, "at": at, "actor": actor, "kind": kind, "text": text, "detail": detail}
    return hashlib.sha256((prev + json.dumps(body, ensure_ascii=False, separators=(",", ":"))).encode()).hexdigest()


def add(conn: Connection, workspace: int, submission: str, actor: str, kind: str, text: str,
        detail: list[tuple[str, str]] = [], at: datetime | None = None) -> None:
    """The caller holds the lock on the submission's row, so two events can't take the same number."""
    last = conn.execute("SELECT seq, hash FROM record WHERE workspace = %s AND submission = %s ORDER BY seq DESC LIMIT 1", (workspace, submission)).fetchone()
    seq, prev = (last["seq"] + 1, last["hash"]) if last else (1, FIRST_PREV)
    at = at or datetime.now(UTC)
    at = at.replace(microsecond=at.microsecond // 1000 * 1000)  # The hash covers milliseconds, so store no more than that.
    pairs = [list(d) for d in detail]
    new = digest(prev, seq, iso(at), actor, kind, text, pairs)
    conn.execute(
        "INSERT INTO record (workspace, submission, seq, at, actor, kind, text, detail, prev, hash) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (workspace, submission, seq, at, actor, kind, text, Jsonb(pairs), prev, new))
    conn.newest[workspace, submission] = (seq, new)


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


def missing_from(conn: psycopg.Connection, log_lines: Iterable[str]) -> list[dict]:
    """Entries the log says were saved and the database no longer has."""
    missing = []
    for line in log_lines:
        start = line.find("{")  # Docker may put a name before each line.
        with suppress(ValueError):
            entry = json.loads(line[start:]) if start >= 0 else {}
            if entry.get("event") == "record_head":
                key = [entry[k] for k in ("workspace", "submission", "seq", "hash")]
                if not conn.execute("SELECT 1 FROM record WHERE workspace = %s AND submission = %s AND seq = %s AND hash = %s", key).fetchone():
                    missing.append(entry)
    return missing


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--log", type=argparse.FileType(), help="saved output of the API and worker")
    logged = options.parse_args().log
    with open_pool(os.environ["DATABASE_URL"]) as pool, pool.connection() as conn:
        total, broken = check_all(conn)
        missing = missing_from(conn, logged) if logged else []
    for workspace, submission, seq in broken:
        print(f"Workspace {workspace}, {submission}: broken at event {seq}")
    for entry in missing:
        print(f"Workspace {entry['workspace']}, {entry['submission']}: event {entry['seq']} is in the log but not in the record")
    print(f"{total - len(broken)} of {total} records are intact")
    sys.exit(bool(broken or missing))


if __name__ == "__main__":
    main()
