"""Prepares one submission and prints the result.

Run: uv run --env-file .env python -m tarnfield.prepare samples/TF-20418
"""
import asyncio
import json
import sys
import time
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import anthropic
from pydantic import BaseModel

from . import verify
from .compare import OpenItem, open_items
from .documents import Document, open_folder
from .gate import Gate, gate
from .investigate import Investigation, investigate
from .read import Call, Reader, ReadError
from .verify import Fact, Location, LossLine

NEEDED = ("application", "schedule", "loss_runs", "covering_note")


@dataclass
class Prepared:
    id: str
    facts: dict[str, Fact]
    locations: list[Location]
    losses: list[LossLine]
    loss_ratio: float | None
    items: list[OpenItem]
    gate: Gate

    def known(self) -> str:
        """What the agent is told before it starts."""
        facts = "\n".join(f"{f.id}: {f.value if f.value is not None else 'not given'} ({f.state})" for f in self.facts.values())
        places = "\n".join(f"{x.address}: {x.occupancy}, ${x.total:,}" for x in self.locations)
        losses = "\n".join(f"{x.date}: {x.description}, ${x.incurred:,}, {'open' if x.open else 'closed'}" for x in self.losses)
        items = "\n".join(f"{i.title}. {i.detail}" for i in self.items)
        rules = "\n".join(f"{r.id} {r.title}: {r.result}. {r.because}" for r in self.gate.rules)
        return f"<facts>\n{facts}\n</facts>\n\n<locations>\n{places}\n</locations>\n\n<losses>\n{losses}\n</losses>\n\n<open_items>\n{items}\n</open_items>\n\n<rules_already_applied>\n{rules}\n</rules_already_applied>"


def assemble(id: str, received: date, docs: dict[str, Document], reading: dict[str, BaseModel]) -> Prepared:
    """Everything after the model has read the files. Pure code."""
    app = verify.application(reading["application"], docs["application"])
    note = verify.note(reading["covering_note"], docs["covering_note"])
    loss_facts, lines, premiums, loss_problems = verify.loss_runs(reading["loss_runs"], docs["loss_runs"])
    places, total, sov_problems = verify.schedule(reading["schedule"], docs["schedule"])
    ratio = sum(x.incurred for x in lines) / sum(premiums.values()) if premiums else None
    items = open_items(app, note, loss_facts, lines, places, total, sov_problems + loss_problems, received)
    facts = {**app, **note, **loss_facts, "schedule_total": total}
    return Prepared(id, facts, places, lines, ratio, items, gate(facts, places, lines, received))


async def prepare(folder: Path, client: anthropic.AsyncAnthropic) -> tuple[Prepared, Investigation, list[Call]]:
    meta, files, reader = json.loads((folder / "submission.json").read_text()), open_folder(folder), Reader(client)
    if scans := [d.name for d in files if not d.readable]:
        raise ReadError(f"No text to check quotes against, so a person needs to read: {', '.join(scans)}")
    docs = await reader.sort(files)
    if absent := [k.replace("_", " ") for k in NEEDED if k not in docs]:
        raise ReadError(f"Not in the submission: {', '.join(absent)}")
    result = assemble(meta["id"], date.fromisoformat(meta["received"]), docs, await reader.read_all(docs))
    found = await investigate(client, result.known(), files)
    return result, found, reader.calls + found.calls


def main() -> None:
    folder, started = Path(sys.argv[1]), time.monotonic()
    try:
        result, found, calls = asyncio.run(prepare(folder, anthropic.AsyncAnthropic()))
    except ReadError as e:
        sys.exit(f"Stopped: {e}")
    except anthropic.AuthenticationError:
        sys.exit("The API key was not accepted. Check ANTHROPIC_API_KEY in api/.env")
    except anthropic.APIStatusError as e:
        sys.exit(f"The API returned {e.status_code}: {e.message}")
    except anthropic.APIConnectionError:
        sys.exit("Could not reach the API. Check the connection")
    print(f"{result.id}\n\nFacts")
    for f in result.facts.values():
        print(f"  {f.state:<11}{f.id:<24}{str(f.value):<36}{f.file}, {f.where}{'  (' + f.problem + ')' if f.problem else ''}")
    print("\nOpen items")
    for i in result.items:
        print(f"  {i.kind:<11}{i.title}. {i.detail}")
    print("\nInvestigation")
    for n, s in enumerate(found.steps, 1):
        print(f"  {n}. {s.tool} {json.dumps(s.input)}")
    for c in found.findings:
        f = c.finding
        print(f"\n  {'VERIFIED' if c.verified else 'UNVERIFIED: ' + c.problem} | link {f.link} | rules {', '.join(f.rules) or 'none'}\n  {f.headline}\n  {f.detail}")
        for e in f.evidence:
            print(f'    [{e.ref}] "{e.quote}"')
        print(f"    Ask: {f.ask_broker}")
    print("\nRules")
    for r in result.gate.rules:
        print(f"  {r.result:<9}{r.id:<6}{r.title}: {r.because}")
    print(f"  Recommendation: {result.gate.action}. Can be quoted by: {result.gate.authority}")
    if result.loss_ratio is not None:
        print(f"\nFive-year loss ratio {result.loss_ratio:.1%}")
    print(f"{len(calls)} model calls, {sum(c.input_tokens for c in calls):,} tokens in, {sum(c.output_tokens for c in calls):,} out, {time.monotonic() - started:.0f}s")
    out = Path("out"); out.mkdir(exist_ok=True)
    (out / f"{result.id}.json").write_text(json.dumps({**asdict(result), "investigation": {"findings": [{"verified": c.verified, "problem": c.problem, **c.finding.model_dump()} for c in found.findings], "steps": [asdict(s) for s in found.steps], "hit_limit": found.hit_limit}, "calls": [asdict(c) for c in calls]}, default=str, indent=2))


if __name__ == "__main__":
    main()
