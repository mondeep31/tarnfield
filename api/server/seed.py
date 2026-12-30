"""The starting state: every sample submission, with the saved result of a real run where there is one."""
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from tarnfield.contract import Prepared

from . import actions, cases, files, record, runs
from .database import Connection
from .errors import need
from .logs import log
from .people import USERS, User
from .settings import Settings

SETUP = ("Origin", "Part of the demo's starting state")


@dataclass(frozen=True)
class Start:
    stage: str
    assistant: str
    age: timedelta  # How long ago it arrived when a visitor opens the demo, so the queue never looks abandoned


STARTS = {
    "TF-20418": Start("assistant", "Ines Varga", timedelta(minutes=42)),
    "TF-20411": Start("assistant", "Ines Varga", timedelta(hours=2, minutes=10)),
    "TF-20421": Start("assistant", "Joel Amadi", timedelta(minutes=18)),
    "TF-20409": Start("ready", "Ines Varga", timedelta(hours=5)),
    "TF-20414": Start("ready", "Ines Varga", timedelta(hours=26)),
    "TF-20402": Start("referred", "Ines Varga", timedelta(hours=20)),
    "TF-20406": Start("broker", "Joel Amadi", timedelta(days=2, hours=3)),
    "TF-20398": Start("broker", "Ines Varga", timedelta(days=1, hours=5)),
}
DEFAULT_START = Start("assistant", "Ines Varga", timedelta(hours=1))


def _saved_result(seed: Path, id: str) -> Prepared | None:
    path = seed / f"{id}.json"
    return _read_result(path, path.stat().st_mtime_ns) if path.is_file() else None


@lru_cache(maxsize=64)
def _read_result(path: Path, _changed: int) -> Prepared | None:
    try:
        return Prepared.model_validate_json(path.read_text())
    except ValidationError as e:  # One bad file should not stop the server. The submission waits to be prepared instead.
        log("seed_ignored", submission=path.stem, problems=e.error_count())
        return None


def _broker_message(p: Prepared, asked: list[str]) -> str:
    asks = [x.ask for x in (*p.items, *p.findings) if x.id in asked]
    return "\n\n".join([p.email.intro, "\n".join(f"{n}. {ask}" for n, ask in enumerate(asks, 1)), p.email.close])


def _stored(conn: psycopg.Connection, prepared: Prepared) -> int:
    """One copy, shared by every visitor's workspace."""
    text = prepared.model_dump_json()
    key = (sha256(text.encode()).hexdigest(),)
    conn.execute("INSERT INTO results (sample_hash, prepared) VALUES (%s, %s) ON CONFLICT DO NOTHING", (*key, Jsonb(prepared.model_dump())))
    return conn.execute("SELECT id FROM results WHERE sample_hash = %s", key).fetchone()["id"]


def _lock(conn: psycopg.Connection, workspace: int, id: str) -> cases.Case:
    case = cases.lock(conn, workspace, id)
    case.labels = [SETUP]
    return case


def _replay(conn: psycopg.Connection, workspace: int, id: str, start: Start, prepared: Prepared, prepared_at: datetime) -> None:
    """Takes the submission to its starting stage through the same steps a person would, so its record is complete."""
    assistant = next((u for u in USERS.values() if u.name == start.assistant), User("", start.assistant, "Underwriting assistant", 0))
    if start.stage == "broker":
        asked = cases.questions(prepared)
        if asked:  # With nothing to ask, the file stays with the assistant.
            actions.send_email(conn, _lock(conn, workspace, id), asked, _broker_message(prepared, asked), assistant)
    if start.stage in ("ready", "referred"):
        actions.mark_ready(conn, _lock(conn, workspace, id), assistant)
    if start.stage == "referred":
        marcus, helen = USERS["marcus"], USERS["helen"]
        why = prepared.recommendation.because
        note = why[0].text if why and len(why[0].text) >= 10 else "I would like a senior underwriter to look at this one."
        actions.decide(conn, _lock(conn, workspace, id), "refer", "Over my authority", note, helen.name, marcus)


def _add_submission(conn: psycopg.Connection, workspace: int, folder: Path, seed: Path) -> None:
    meta = json.loads((folder / "submission.json").read_text())
    id, start = meta["id"], STARTS.get(meta["id"], DEFAULT_START)
    need(id == folder.name, 500, "A sample folder does not match its submission.")
    received = datetime.now(UTC) - start.age
    prepared, names = _saved_result(seed, id), files.names_in(folder)
    conn.execute("INSERT INTO submissions (workspace, id, received_at, stage, owner, files, result) VALUES (%s, %s, %s, 'assistant', %s, %s, %s)",
                 (workspace, id, received, start.assistant, names, _stored(conn, prepared) if prepared else None))
    record.add(conn, workspace, id, "Broker inbox", "Received", f"Submission received{' from ' + prepared.broker if prepared else ''}", [("Submission", id), ("Files", ", ".join(names))], received)
    if prepared:
        times = [datetime.fromisoformat(s.at) for s in prepared.steps]
        prepared_at = received + (max(times) - min(times) if times else timedelta(minutes=1))  # As long as the real run took
        text, detail = runs.prepared_event(prepared, [SETUP])
        record.add(conn, workspace, id, "Agents", "Prepared", text, detail, prepared_at)
        _replay(conn, workspace, id, start, prepared, prepared_at)


def open_workspace(conn: Connection, settings: Settings, visitor: int) -> None:
    conn.newest = {}
    workspace = conn.execute("INSERT INTO workspaces (visitor) VALUES (%s) RETURNING id", (visitor,)).fetchone()["id"]
    folders = sorted(p.parent for p in settings.samples.glob("*/submission.json"))
    for folder in folders:
        _add_submission(conn, workspace, folder, settings.seed)
    conn.execute("UPDATE workspaces SET events_at_start = (SELECT count(*) FROM record WHERE workspace = %(w)s) WHERE id = %(w)s", {"w": workspace})
    log("workspace_opened", workspace=workspace, submissions=len(folders))
