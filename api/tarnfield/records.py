"""Tarnfield's own policies and past submissions. A stand-in file takes the place of the policy system."""
import json
import re
from datetime import date
from pathlib import Path

from .contract import Source

Record = dict

RECORDS: dict[str, Record] = {r["id"]: r for r in json.loads((Path(__file__).parent / "standins" / "policy_system.json").read_text())}
SAME_TERM_DAYS = 180


def as_text(record: Record) -> str:
    return "\n".join(f"{k}: {'; '.join(v) if isinstance(v, list) else v}" for k, v in record.items() if k != "id")


def source(id: str, quote: str = "") -> Source:
    kind = "Policy" if RECORDS[id]["type"] == "Policy" else "Past submission"
    return Source(kind="record", file=id, label=f"{kind} {id}", quote=quote)


def _same_broker(a: str, b: str) -> bool:
    return re.sub(r"\W", "", a).lower() == re.sub(r"\W", "", b).lower()


def sent_by_another_broker(id: str, fein: object, broker: object, effective: object, received: date) -> list[Record]:
    """Submissions with the same tax ID, for the same term, from someone else."""
    def same_term(r: Record) -> bool:
        if r.get("effective") and isinstance(effective, date):
            return r["effective"][:10] == effective.isoformat()
        return abs((received - date.fromisoformat(r["received"][:10])).days) <= SAME_TERM_DAYS

    return [r for r in RECORDS.values() if r["type"] == "Submission" and r["id"] != id and fein and r["fein"] == fein
            and not _same_broker(r["broker"], str(broker or "")) and same_term(r)]


def declined_on(id: str) -> date | None:
    """When Tarnfield declined this submission, if it did."""
    hit = re.match(r"Declined (\d{4}-\d{2}-\d{2})", RECORDS[id]["status"]) if id in RECORDS else None
    return date.fromisoformat(hit[1]) if hit else None
