"""Submissions people send. intake/ checks the files; this decides whether there is room, and stores the result."""
import json
import os
import shutil
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

import psycopg
from psycopg_pool import ConnectionPool

from intake.receive import WORK_PREFIX, Received, received
from tarnfield.contract import Submission

from . import cases, record, runs, visitors
from .database import UPLOAD_LOCK, saving
from .errors import need
from .logs import log
from .people import ASSISTANT, COMPLIANCE, USERS, User
from .settings import Settings

MB = 1024 * 1024
OWNER = next(u for u in USERS.values() if u.role == ASSISTANT)
LEFTOVER_SECONDS = 3600


def check_allowance(conn: psycopg.Connection, settings: Settings, visitor: int, user: User, incoming: int = 0) -> None:
    need(user.role != COMPLIANCE, 403, "Compliance can read files but not change them.")
    now = conn.execute("""
        SELECT count(*) FILTER (WHERE u.created_at >= date_trunc('day', now())) AS today,
               count(*) FILTER (WHERE u.created_at >= date_trunc('day', now()) AND w.visitor = %s) AS mine,
               coalesce(sum(u.bytes) FILTER (WHERE u.deleted_at IS NULL), 0) AS stored
        FROM uploads u JOIN workspaces w ON w.id = u.workspace""", (visitor,)).fetchone()
    need(now["mine"] < settings.uploads_per_visitor, 429, f"You can send {settings.uploads_per_visitor} submissions a day. Try again tomorrow.")
    need(now["today"] < settings.uploads_per_day, 429, "The demo has received its limit of submissions for today. Try again tomorrow.")
    need(now["stored"] + incoming <= settings.upload_space_mb * MB, 429, "The demo has no room for more files right now. Try again tomorrow.")
    runs.check_allowance(conn, visitor, settings)


def add(pool: ConnectionPool, settings: Settings, visitor: int, user: User, files: list[tuple[str | None, BinaryIO]]) -> Submission:
    folder = uuid4()
    with received(settings.uploads, files) as clean:
        log("files_accepted", files=len(clean.files), bytes=clean.bytes)
        try:
            with saving(pool) as conn:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (UPLOAD_LOCK,))
                check_allowance(conn, settings, visitor, user, clean.bytes)
                # The visitor's row orders this against a reset and against their other uploads.
                conn.execute("SELECT 1 FROM visitors WHERE id = %s FOR UPDATE", (visitor,))
                workspace = cases.workspace_of(conn, visitor)
                id = _save(conn, workspace, folder, user, clean)
                (clean.folder / "submission.json").write_text(json.dumps({"id": id, "received": datetime.now(UTC).date().isoformat()}))
                os.rename(clean.folder, settings.uploads / str(folder))
                case = cases.lock(conn, workspace, id)
                runs.request(conn, case, user, visitor, settings)
                return cases.to_submission(conn, cases.load(conn, workspace, id))
        except BaseException:
            shutil.rmtree(settings.uploads / str(folder), ignore_errors=True)
            raise


def _save(conn: psycopg.Connection, workspace: int, folder: UUID, user: User, clean: Received) -> str:
    # Numbers are counted per workspace, so they say nothing about other visitors.
    last = conn.execute("SELECT max(substring(id from '^TF-([0-9]+)$')::int) AS n FROM submissions WHERE workspace = %s", (workspace,)).fetchone()["n"]
    id = f"TF-{(last or 20_000) + 1}"
    conn.execute("INSERT INTO submissions (workspace, id, received_at, stage, owner, files) VALUES (%s, %s, now(), 'assistant', %s, %s)",
                 (workspace, id, OWNER.name, sorted(f.saved_as for f in clean.files)))
    conn.execute("INSERT INTO uploads (folder, workspace, submission, bytes) VALUES (%s, %s, %s, %s)", (folder, workspace, id, clean.bytes))
    details = [(f.name + (f" (attached to {f.inside})" if f.inside else ""), f"{f.done} Saved as {f.saved_as}. SHA-256 of the original: {f.sha256}") for f in clean.files]
    record.add(conn, workspace, id, user.name, "Received", "Submission uploaded", [("Submission", id), *details])
    return id


def sweep(pool: ConnectionPool, uploads: Path) -> int:
    """Deletes the files, and what was read from them, of visitors who left or reset. The record keeps names, hashes and what people did."""
    with pool.connection() as conn:
        visitors.forget_idle(conn)
        gone = conn.execute("""
            SELECT u.folder, u.workspace, u.submission FROM uploads u JOIN workspaces w ON w.id = u.workspace JOIN visitors v ON v.id = w.visitor
            WHERE u.deleted_at IS NULL AND (v.token_hash IS NULL OR w.id < (SELECT max(id) FROM workspaces WHERE visitor = v.id))
              AND NOT EXISTS (SELECT 1 FROM runs r WHERE r.workspace = u.workspace AND r.submission = u.submission AND r.state = 'running')""").fetchall()
    for upload in gone:
        _delete(pool, uploads, **upload)
    for leftover in _leftovers(pool, uploads):
        shutil.rmtree(leftover, ignore_errors=True)
    if gone:
        log("uploads_deleted", submissions=len(gone))
    return len(gone)


def _delete(pool: ConnectionPool, uploads: Path, folder: UUID, workspace: int, submission: str) -> None:
    path = uploads / str(folder)
    if path.exists():
        shutil.rmtree(path)  # An error here leaves the row as it was, so the next sweep tries again.
    key = (workspace, submission)
    with pool.connection() as conn:
        conn.execute("UPDATE runs SET state = 'failed', error = 'The files were deleted', finished_at = now() WHERE workspace = %s AND submission = %s AND state = 'queued'", key)
        conn.execute("DELETE FROM run_steps WHERE run IN (SELECT id FROM runs WHERE workspace = %s AND submission = %s)", key)
        results = [r["result"] for r in conn.execute("SELECT result FROM runs WHERE workspace = %s AND submission = %s AND result IS NOT NULL", key)]
        conn.execute("UPDATE runs SET result = NULL WHERE workspace = %s AND submission = %s", key)
        conn.execute("UPDATE submissions SET result = NULL WHERE workspace = %s AND id = %s", key)
        conn.execute("DELETE FROM results WHERE id = ANY(%s)", (results,))
        conn.execute("UPDATE uploads SET deleted_at = now() WHERE folder = %s", (folder,))


def _leftovers(pool: ConnectionPool, uploads: Path) -> Iterator[Path]:
    """Folders from a process that stopped partway."""
    if not uploads.is_dir():
        return
    with pool.connection() as conn:
        known = {str(r["folder"]) for r in conn.execute("SELECT folder FROM uploads WHERE deleted_at IS NULL")}
    for path in uploads.iterdir():
        ours = path.name.startswith(WORK_PREFIX) or (len(path.name) == 36 and path.name not in known)
        if path.is_dir() and ours and time.time() - path.stat().st_mtime > LEFTOVER_SECONDS:
            yield path
