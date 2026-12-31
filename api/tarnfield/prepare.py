"""Prepares one submission for an underwriter: read, check, apply the rules, investigate, present.

Run: uv run --env-file .env python -m tarnfield.prepare samples/TF-20418 [file to save the result in]
"""
import asyncio
import json
import os
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

import anthropic

from . import findings, guide, ocr
from .case import Case, assemble
from .compare import open_items
from .contract import File, Item, ModelCall, Prepared, Step
from .documents import Document, open_folder
from .investigate import Investigation, brief, investigate
from .present import present
from .read import Reader, ReadError
from .report import print_report
from .rules import apply_rules, settle
from .steps import OnStep, StepLog
from .wording import count


async def prepare(folder: Path, client: anthropic.AsyncAnthropic, on_step: OnStep | None = None, second_reader: Callable[[], ocr.ReadPage | None] = ocr.installed) -> Prepared:
    meta, files, log = json.loads((folder / "submission.json").read_text()), open_folder(folder), StepLog(on_step)
    reader = Reader(client, log)
    arrived = {name: date.fromisoformat(r["received"]) for r in meta.get("replies", []) for name in r["files"]}
    for doc in files:
        doc.arrived = arrived.get(doc.name)
    if not files:
        raise ReadError("There are no files to read.")
    readings = await reader.read_all(await reader.sort(files))
    await ocr.read_scans([r.doc for r in {r.doc.name: r for r in readings}.values()], second_reader(), log)
    case = assemble(meta["id"], date.fromisoformat(meta["received"][:10]), readings)
    items, rules = open_items(case), apply_rules(case)
    await describe_checks(case, items, log)
    found = await investigate(client, brief(case, items, rules), files, log)
    return await finish(case, files, found, reader.calls + found.calls, log)


async def describe_checks(case: Case, items: list[Item], log: StepLog) -> None:
    given = [f for f in case.facts.values() if f.state != "missing"]
    unsure = [f for f in given if f.state == "unverified"]
    await log.add("Code", "Checked each fact against the documents", f"{len(given) - len(unsure)} of {len(given)} confirmed", "flag" if unsure else "done")
    if case.schedule:
        await log.add("Code", "Added up the schedule", case.schedule.total.problem or f"${case.schedule.total.value:,} across {count(len(case.places), 'location')}", "flag" if case.schedule.total.problem else "done")
    await log.add("Code", "Compared the documents", count(len(items), "open item") if items else "No open items", "flag" if items else "done")
    await log.add("Code", "Applied the appetite guide", f"Version {guide.VERSION}")


async def finish(case: Case, files: list[Document], found: Investigation, calls: list[ModelCall], log: StepLog) -> Prepared:
    """Everything after the agent has stopped. Pure code."""
    items, rules, reported = open_items(case), apply_rules(case), findings.present(found.findings, files)
    unchecked = [f for f in reported if not f.quotes_checked]
    await log.add("Code", "Double-checked the findings", f"{len(unchecked)} of {count(len(reported), 'finding')} couldn't be confirmed" if unchecked else f"{count(len(reported), 'finding')}{', all' if len(reported) > 1 else ''} confirmed" if reported else "No findings", "flag" if unchecked else "done")
    if earlier := findings.earlier_decline(reported, case):
        rules.append(earlier)
    gate = settle(case, rules)
    await log.add("Code", "Worked out the recommendation", f"{gate.action.capitalize()}. " + (f"Can be quoted by: {gate.authority.lower()}" if gate.authority else "Nobody can quote it"))
    await log.add("Code", "Drafted the broker email", count(asks, "question") if (asks := sum(bool(x.ask) for x in (*items, *reported))) else "No questions to ask")
    await log.add("Code", "The email is ready to review", "A person decides whether to send it", "stop")
    await log.add("Code", "Ready for a decision", "An underwriter decides", "stop")
    return present(case, gate, items, reported, [File(name=d.name, kind=d.kind) for d in files], log.steps, calls)


def save(result: Prepared, path: Path) -> None:
    """Swaps the file in whole, so that a reader never sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(result.model_dump_json(indent=2) + "\n")
    os.replace(draft, path)


async def show_step(step: Step) -> None:
    print(f"  {step.actor:<6}{step.text}. {step.detail}", flush=True)


def main() -> None:
    folder = Path(sys.argv[1])
    try:
        result = asyncio.run(prepare(folder, anthropic.AsyncAnthropic(), show_step))
    except ReadError as e:
        sys.exit(f"Stopped: {e}")
    except anthropic.AuthenticationError:
        sys.exit("The API key was not accepted. Check ANTHROPIC_API_KEY in api/.env")
    except anthropic.APIStatusError as e:
        sys.exit(f"The API returned {e.status_code}: {e.message}")
    except anthropic.APIConnectionError:
        sys.exit("Could not reach the API. Check the connection")
    print_report(result)
    save(result, Path(sys.argv[2]) if len(sys.argv) > 2 else Path("out") / f"{result.id}.json")


if __name__ == "__main__":
    main()
