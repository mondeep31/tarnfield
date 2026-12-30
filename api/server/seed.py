"""The starting state: every sample submission, with the saved result of a real run where there is one."""
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from tarnfield.contract import Prepared

from . import actions, cases, files, record, runs
from .database import SEED_LOCK
from .errors import need
from .logs import log
from .people import USERS, User
from .settings import Settings

RESETS_PER_DAY = 500  # Each one stores another copy of the samples, and the demo is public.
SETUP = ("Origin", "Part of the demo's starting state")


@dataclass(frozen=True)
class Start:
    stage: str
    assistant: str
    arrived: time  # UTC. submission.json gives the date


STARTS = {
    "TF-20418": Start("assistant", "Ines Varga", time(9, 11)),
    "TF-20411": Start("assistant", "Ines Varga", time(10, 21)),
    "TF-20421": Start("assistant", "Joel Amadi", time(11, 39)),
    "TF-20409": Start("ready", "Ines Varga", time(7, 21)),
    "TF-20414": Start("ready", "Ines Varga", time(5, 56)),
    "TF-20402": Start("referred", "Ines Varga", time(11, 21)),
    "TF-20406": Start("broker", "Joel Amadi", time(5, 21)),
    "TF-20398": Start("broker", "Ines Varga", time(9, 21)),
}
DEFAULT_START = Start("assistant", "Ines Varga", time(9, 0))


def _saved_result(seed: Path, id: str) -> Prepared | None:
    path = seed / f"{id}.json"
    if not path.is_file():
        return None
    try:
        return Prepared.model_validate_json(path.read_text())
    except ValidationError as e:  # One bad file should not stop the server. The submission waits to be prepared instead.
        log("seed_ignored", submission=id, problems=e.error_count())
        return None


def _broker_message(p: Prepared, asked: list[str]) -> str:
    asks = [x.ask for x in (*p.items, *p.findings) if x.id in asked]
    return "\n\n".join([p.email.intro, "\n".join(f"{n}. {ask}" for n, ask in enumerate(asks, 1)), p.email.close])


def _replay(conn: psycopg.Connection, workspace: int, id: str, start: Start, prepared: Prepared, prepared_at: datetime) -> None:
    """Takes the submission to its starting stage through the same steps a person would, so its record is complete."""
    assistant = next((u for u in USERS.values() if u.name == start.assistant), User("", start.assistant, "Underwriting assistant", 0))
    if start.stage == "broker":
        asked = cases.questions(prepared)
        if asked:  # With nothing to ask, the file stays with the assistant.
            actions.send_email(conn, cases.lock(conn, id, workspace), asked, _broker_message(prepared, asked), assistant)
    if start.stage in ("ready", "referred"):
        actions.mark_ready(conn, cases.lock(conn, id, workspace), assistant)
    if start.stage == "referred":
        marcus, helen = USERS["marcus"], USERS["helen"]
        why = prepared.recommendation.because
        note = why[0].text if why and len(why[0].text) >= 10 else "I would like a senior underwriter to look at this one."
        actions.decide(conn, cases.lock(conn, id, workspace), "refer", "Over my authority", note, helen.name, marcus)


def _add_submission(conn: psycopg.Connection, workspace: int, folder: Path, seed: Path) -> None:
    meta = json.loads((folder / "submission.json").read_text())
    id, start = meta["id"], STARTS.get(meta["id"], DEFAULT_START)
    need(id == folder.name, 500, "A sample folder does not match its submission.")
    received = datetime.combine(date.fromisoformat(meta["received"][:10]), start.arrived, UTC)
    prepared, names = _saved_result(seed, id), files.names_in(folder)
    conn.execute("INSERT INTO submissions (workspace, id, received_at, stage, owner, files, prepared) VALUES (%s, %s, %s, 'assistant', %s, %s, %s)",
                 (workspace, id, received, start.assistant, names, Jsonb(prepared.model_dump()) if prepared else None))
    record.add(conn, workspace, id, "Broker inbox", "Received", f"Submission received{' from ' + prepared.broker if prepared else ''}", [("Submission", id), ("Files", ", ".join(names))], received)
    if prepared:
        prepared_at = max((datetime.fromisoformat(s.at) for s in prepared.steps), default=received + timedelta(minutes=2))
        text, detail = runs.prepared_event(prepared, [SETUP])
        record.add(conn, workspace, id, "Agents", "Prepared", text, detail, prepared_at)
        _replay(conn, workspace, id, start, prepared, prepared_at)


def _open_workspace(conn: psycopg.Connection, settings: Settings) -> None:
    workspace = conn.execute("INSERT INTO workspaces DEFAULT VALUES RETURNING id").fetchone()["id"]
    folders = sorted(p.parent for p in settings.samples.glob("*/submission.json"))
    for folder in folders:
        _add_submission(conn, workspace, folder, settings.seed)
    conn.execute("UPDATE workspaces SET events_at_start = (SELECT count(*) FROM record WHERE workspace = %(w)s) WHERE id = %(w)s", {"w": workspace})
    log("workspace_opened", workspace=workspace, submissions=len(folders))


def start(pool: ConnectionPool, settings: Settings) -> None:
    """Fills an empty database. Does nothing on later starts."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (SEED_LOCK,))
        if not cases.current_workspace(conn):
            _open_workspace(conn, settings)


def reset(pool: ConnectionPool, settings: Settings) -> None:
    """Opens a fresh workspace. Earlier ones keep their records, because a record that can be deleted proves nothing."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (SEED_LOCK,))
        now = conn.execute("""
            SELECT (SELECT count(*) FROM record WHERE workspace = w.id) > events_at_start OR EXISTS (SELECT 1 FROM runs WHERE workspace = w.id) AS changed,
                   (SELECT count(*) FROM workspaces WHERE opened_at >= date_trunc('day', now())) AS today
            FROM workspaces w ORDER BY id DESC LIMIT 1""").fetchone()
        if now and not now["changed"]:
            return
        need(not now or now["today"] < RESETS_PER_DAY, 429, "The demo has been reset too many times today. Try again tomorrow.")
        conn.execute("UPDATE runs SET state = 'failed', error = 'Stopped by a reset', finished_at = now() WHERE state IN ('queued', 'running')")
        _open_workspace(conn, settings)
