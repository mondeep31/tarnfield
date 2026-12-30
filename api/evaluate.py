"""Prepares every sample with the real model and scores the results against the answer keys.

Run: uv run --env-file .env python evaluate.py [--runs 3] [--only TF-20411] [--save]
     uv run python evaluate.py --saved    scores the results already in seed/, with no model calls
     uv run --env-file .env python evaluate.py --formats [--only calloway-scans]    the same for uploads in many formats
     uv run python evaluate.py --formats --intake-only    only converts the uploads, with no model calls
"""
import argparse
import asyncio
import json
import re
import shutil
import tempfile
import time
from datetime import UTC, date, datetime
from pathlib import Path

import anthropic

from intake.receive import FilesRefused, received
from tarnfield.contract import Prepared
from tarnfield.prepare import prepare
from tarnfield.read import ReadError

HERE = Path(__file__).parent
SAMPLES, FORMATS, SEED = HERE / "samples", HERE / "samples_formats", HERE / "seed"
ACCURACY = SEED / "accuracy.json"


def plain(text: str) -> str:
    """Words only, so that commas, full stops and capitals don't count as mistakes."""
    return " ".join(w.strip(".") for w in re.findall(r"[a-z0-9.%-]+", text.lower().replace(",", "")))


def shown_date(text: str) -> date | None:
    for fmt in ("%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass
    return None


def matches(expected: str | int | None, shown: str | None) -> bool:
    """Does the value on screen say what the answer key says? `shown` is None when it is not given.

    The screen adds detail ("6 of 7 locations. Not at Augusta"), so text only has to contain the expected words,
    and the first number has to be the expected one.
    """
    if expected is None or shown is None:
        return expected is None and shown is None
    if isinstance(expected, int):
        first = re.search(r"\d[\d,]*(\.\d+)?", shown)
        return bool(first) and first[0].rstrip(",").replace(",", "") == str(expected)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", expected):
        return shown_date(shown) == date.fromisoformat(expected)
    if expected in ("Yes", "No"):
        return bool(re.match(rf"{expected}\b", shown, re.I))
    return f" {plain(expected)} " in f" {plain(shown)} "


def score(expected: dict, result: Prepared) -> dict:
    """`optional_items` in a key are items that may or may not appear, such as a scan the second reader could confirm."""
    facts = {f.id: f for f in result.facts}
    shown = {id: None if f.state == "missing" or f.value == "Not given" else f.value for id, f in facts.items()}
    wrong = [id for id, value in expected["facts"].items() if not matches(value, shown.get(id))]
    false_verified = [id for id in wrong if id in facts and facts[id].state == "verified"]
    unverified = [id for id, f in facts.items() if f.state == "unverified"]
    items = {i.id for i in result.items if not i.id.startswith("check_")}
    in_findings = {s.file for f in result.findings if f.quotes_checked for s in f.sources if s.kind == "record"}
    cited = in_findings | {s.file for i in result.items for s in i.sources if s.kind == "record"}
    return {
        "facts_right": len(expected["facts"]) - len(wrong), "facts_total": len(expected["facts"]),
        "facts_wrong": [{"id": id, "expected": expected["facts"][id], "got": shown.get(id), "state": facts[id].state if id in facts else "missing"} for id in wrong],
        "wrongly_verified": false_verified, "needs_a_person": unverified,
        "items_missed": sorted(set(expected["items"]) - items), "items_extra": sorted(items - set(expected["items"]) - set(expected.get("optional_items", []))),
        "action": result.recommendation.action, "action_right": result.recommendation.action == expected["action"], "authority_right": result.authority == expected["authority"],
        "must_find_missed": [id for id in expected["must_find"] if id not in cited], "other_records_cited": sorted(in_findings - set(expected["must_find"])),
        "tokens_in": sum(c.input_tokens for c in result.calls), "tokens_out": sum(c.output_tokens for c in result.calls),
    }


def failed(expected: dict, error: str) -> dict:
    """A run that gave no result gets nothing right, but it has not claimed anything false either."""
    return {
        "error": error, "facts_right": 0, "facts_total": len(expected["facts"]), "facts_wrong": [], "wrongly_verified": [], "needs_a_person": [],
        "items_missed": sorted(expected["items"]), "items_extra": [], "action": None, "action_right": False, "authority_right": False,
        "must_find_missed": list(expected["must_find"]), "other_records_cited": [], "tokens_in": 0, "tokens_out": 0,
    }


def totals(runs: list[dict]) -> dict:
    add = lambda key: sum(r[key] if isinstance(r[key], int) else len(r[key]) for r in runs)  # noqa: E731
    keys = ("facts_right", "facts_total", "wrongly_verified", "needs_a_person", "items_missed", "items_extra", "action_right", "authority_right", "must_find_missed", "tokens_in", "tokens_out")
    return {"runs": len(runs), "failed": sum("error" in r for r in runs), **{k: add(k) for k in keys}, "seconds": round(sum(r.get("seconds") or 0 for r in runs), 1)}


def table(submissions: list[dict]) -> str:
    heads = ("Submission", "Run", "Facts", "Wrongly verified", "To check", "Items missed", "Items extra", "Action", "Must find", "Tokens in/out", "Seconds")
    rows = [heads]
    for s in submissions:
        for n, r in enumerate(s["runs"], 1):
            names = lambda key: ", ".join(r[key]) or "-"  # noqa: E731
            action = "no result" if "error" in r else f"{r['action']}, {'right' if r['action_right'] else 'WRONG'}"
            found = "-" if not s["must_find"] else "missed " + names("must_find_missed") if r["must_find_missed"] else "cited"
            rows.append((s["id"], str(n), f"{r['facts_right']}/{r['facts_total']}", names("wrongly_verified"), str(len(r["needs_a_person"])), names("items_missed"), names("items_extra"),
                         action, found, f"{r['tokens_in']:,}/{r['tokens_out']:,}", str(r.get("seconds") or "-")))
    widths = [max(len(row[i]) for row in rows) for i in range(len(heads))]
    lines = ["  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip() for row in rows]
    t = totals([r for s in submissions for r in s["runs"]])
    notes = [f"  {s['id']} run {n}: " + (r["error"] if "error" in r else "; ".join(f"{w['id']} should be {w['expected']}, got {w['got']} ({w['state']})" for w in r["facts_wrong"]))
             for s in submissions for n, r in enumerate(s["runs"], 1) if "error" in r or r["facts_wrong"]]
    summary = f"Facts right {t['facts_right']}/{t['facts_total']}. Wrongly verified {t['wrongly_verified']}. Actions right {t['action_right']}/{t['runs']}. Runs with no result {t['failed']}."
    return "\n".join([lines[0], "-" * len(lines[0]), *lines[1:], "", summary, *(["", "Wrong facts and failures", *notes] if notes else [])])


def saved(folder: Path) -> Prepared | None:
    path = SEED / f"{folder.name}.json"
    return Prepared.model_validate_json(path.read_text()) if path.exists() else None


async def one_run(folder: Path, expected: dict, client: anthropic.AsyncAnthropic, save: bool) -> dict:
    started = time.monotonic()

    async def on_step(step) -> None:
        print(".", end="", flush=True)

    try:
        result = await prepare(folder, client, on_step)
    except anthropic.AuthenticationError:
        raise SystemExit("The API key was not accepted. Check ANTHROPIC_API_KEY in api/.env") from None
    except (ReadError, anthropic.APIError) as e:
        return {**failed(expected, f"{type(e).__name__}: {e}"), "seconds": round(time.monotonic() - started, 1)}
    if save:
        write(SEED / f"{folder.name}.json", result.model_dump(mode="json"))
    return {**score(expected, result), "seconds": round(time.monotonic() - started, 1)}


def convert(files: list[Path], folder: Path) -> list[str]:
    """Sends the originals through the same door as the API and leaves the converted files in `folder`."""
    opened = [f.open("rb") for f in files]
    try:
        with received(folder.parent / "uploads", [(f.name, o) for f, o in zip(files, opened)]) as arrived:
            for path in arrived.folder.iterdir():
                shutil.copy2(path, folder)
    except FilesRefused as e:
        raise FilesRefused("; ".join(f"{x['name']}: {x['problem']}" for x in e.files) or e.message, e.files) from None
    finally:
        for o in opened:
            o.close()
    return sorted(p.name for p in folder.iterdir())


async def one_upload(case: dict, files: Path, client: anthropic.AsyncAnthropic | None) -> dict:
    """What happens when someone uploads these files. With no client it stops after intake."""
    started, by = time.monotonic(), "intake"
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / case["id"]
        folder.mkdir()
        try:
            names = convert(sorted(files.iterdir()), folder)
            by = "reader"
            if client is None:
                return {"refused_by": None, "converted_to": names}
            (folder / "submission.json").write_text(json.dumps({"id": case["id"], "received": case["received"]}))
            result = await prepare(folder, client)
        except anthropic.AuthenticationError:
            raise SystemExit("The API key was not accepted. Check ANTHROPIC_API_KEY in api/.env") from None
        except (FilesRefused, ReadError) as e:
            outcome = {"refused_by": by, "error": f"{e}"}
            scored = {} if case["refuse"] else failed(case["expected"], outcome["error"])
        except anthropic.APIError as e:
            outcome = {"refused_by": None, "error": f"{type(e).__name__}: {e}"}
            scored = {} if case["refuse"] else failed(case["expected"], outcome["error"])
        else:
            outcome, scored = {"refused_by": None}, {} if case["refuse"] else score(case["expected"], result)
    # A call that failed is neither a refusal nor an answer, so it never counts as right.
    right = bool(outcome["refused_by"]) if case["refuse"] else not outcome["refused_by"] and "error" not in outcome
    return {**scored, **outcome, "accepted_or_refused_correctly": right, "seconds": round(time.monotonic() - started, 1)}


def upload_case(folder: Path) -> dict:
    """The answer key of an upload: its own, or that of the sample it repeats."""
    case = {"refuse": False, "id": "TF-39999", "received": "2026-12-30", **json.loads((folder / "case.json").read_text())}
    if key := case.get("key"):
        case |= json.loads((SAMPLES / key / "submission.json").read_text())
        case["expected"] = json.loads((SAMPLES / key / "expected.json").read_text())
    if not case["refuse"]:
        case["expected"]["optional_items"] = [*case["expected"].get("optional_items", []), *case.get("optional_items", [])]
    return case


def upload_table(uploads: list[dict]) -> str:
    wanted = [r for u in uploads if u["refuse"] for r in u["runs"]]
    lines = [f"  {u['id']} run {n}: {'refused by the ' + r['refused_by'] if r['refused_by'] else 'NOT REFUSED'}. {r.get('error', '')}" for u in uploads if u["refuse"] for n, r in enumerate(u["runs"], 1)]
    real = [u for u in uploads if not u["refuse"]]
    return "\n".join(([table(real)] if real else []) + (["", f"Uploads that should be refused: {sum(r['accepted_or_refused_correctly'] for r in wanted)}/{len(wanted)} were", *lines] if wanted else []))


def write(path: Path, data: object) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def measured(runs_each: int, runs: list[dict]) -> dict:
    return {"measured_at": datetime.now(UTC).isoformat(timespec="seconds"), "runs_each": runs_each, "totals": totals(runs)}


async def formats(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    folders = [p.parent for p in sorted(FORMATS.glob("*/case.json")) if not args.only or p.parent.name in args.only]
    if args.only and (unknown := set(args.only) - {f.name for f in folders}):
        parser.error(f"no upload called {', '.join(sorted(unknown))}")
    client, uploads = None if args.intake_only else anthropic.AsyncAnthropic(), []
    for folder in folders:
        case = upload_case(folder)
        runs = []
        for _ in range(1 if args.intake_only else args.runs):
            print(folder.name, flush=True)
            runs.append(await one_upload(case, folder / "files", client))
            if args.intake_only:
                print(f"  {runs[-1].get('error') or 'became ' + ', '.join(runs[-1]['converted_to'])}")
        uploads.append({"id": folder.name, "tests": case["tests"], "refuse": case["refuse"], "must_find": [] if case["refuse"] else case["expected"]["must_find"], "runs": runs})
    if args.intake_only:
        return
    print("\n" + upload_table(uploads))
    if not args.only:
        scored, every = [r for u in uploads if not u["refuse"] for r in u["runs"]], [r for u in uploads for r in u["runs"]]
        right = sum(r["accepted_or_refused_correctly"] for r in every)
        section = {**measured(args.runs, scored), "accepted_or_refused_correctly": right, "uploads_measured": len(every), "uploads": uploads}
        write(ACCURACY, {**(json.loads(ACCURACY.read_text()) if ACCURACY.exists() else {}), "formats": section})


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=1, help="times to prepare each sample")
    parser.add_argument("--only", nargs="+", metavar="ID", help="just these samples. accuracy.json is left alone")
    parser.add_argument("--formats", action="store_true", help="use samples_formats/ and send the files through intake first")
    parser.add_argument("--intake-only", action="store_true", help="with --formats: stop after intake, so no model is called")
    parser.add_argument("--save", action="store_true", help="keep the last good run of each sample as seed/<id>.json")
    parser.add_argument("--saved", action="store_true", help="score seed/<id>.json without calling the model. accuracy.json is left alone")
    args = parser.parse_args()
    if args.formats and (args.save or args.saved) or args.intake_only and not args.formats:
        parser.error("--formats works without --save and --saved, and --intake-only needs --formats")
    if args.formats:
        return await formats(parser, args)
    folders = [p.parent for p in sorted(SAMPLES.glob("*/expected.json")) if not args.only or p.parent.name in args.only]
    if args.only and (unknown := set(args.only) - {f.name for f in folders}):
        parser.error(f"no sample called {', '.join(sorted(unknown))}")
    client, submissions = None if args.saved else anthropic.AsyncAnthropic(), []
    for folder in folders:
        expected = json.loads((folder / "expected.json").read_text())
        if args.saved:
            result = saved(folder)
            runs = [score(expected, result)] if result else []
        else:
            print(folder.name, end=" ", flush=True)
            runs = [await one_run(folder, expected, client, args.save) for _ in range(args.runs)]
            print()
        submissions.append({"id": folder.name, "tests": expected["tests"], "must_find": expected["must_find"], "runs": runs})
    print("\n" + table(submissions))
    if not args.saved and not args.only:
        runs = [r for s in submissions for r in s["runs"]]
        earlier = json.loads(ACCURACY.read_text()) if ACCURACY.exists() else {}
        write(ACCURACY, {**measured(args.runs, runs), "submissions": submissions, **({"formats": earlier["formats"]} if "formats" in earlier else {})})


if __name__ == "__main__":
    asyncio.run(main())
