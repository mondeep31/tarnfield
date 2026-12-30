"""Tests the scoring, and checks that the answer keys agree with the sample files. No model runs here."""
import asyncio
import json
from datetime import date
from pathlib import Path

import anthropic
import httpx
import pytest

import evaluate
from evaluate import FORMATS, failed, matches, score, table, totals, upload_case, upload_table
from intake.receive import FilesRefused
from tarnfield.contract import Fact, Finding, Item, ModelCall, Prepared, Recommendation, Source
from tarnfield.documents import open_folder
from tarnfield.read import ReadError
from tarnfield.records import RECORDS

SAMPLES = Path(__file__).parent
FOLDERS = sorted(p.parent for p in SAMPLES.glob("*/expected.json"))
KEY = {"facts": {"fein": "00-1", "schedule_total": 48200000, "process_safety_plan": None}, "items": ["values"], "action": "refer", "authority": "Senior underwriter", "must_find": ["SUB-1"], "tests": ""}


def fact(id, value, state="verified", sources=()):
    return Fact(id=id, group="Insured", label=id, value=value, state=state, sources=list(sources))


def record(id):
    return Source(kind="record", file=id, label=id)


def item(id, *sources):
    return Item(id=id, kind="conflict", title=id, detail="", sources=list(sources), ask=None)


def finding(id, checked=True):
    return Finding(id="finding_1", headline="", detail="", link="certain", rules=[], sources=[record(id)], ask=None, quotes_checked=checked)


def prepared(facts=(), items=("values",), findings=(), action="refer"):
    return Prepared.model_construct(facts=list(facts), items=[i if isinstance(i, Item) else item(i) for i in items], findings=list(findings), recommendation=Recommendation(action=action, summary="", because=[]),
                                    authority="Senior underwriter", calls=[ModelCall(step="", model="", request_id=None, input_tokens=100, output_tokens=5)])


RIGHT = [fact("fein", "00-1"), fact("schedule_total", "$48,200,000", "conflict"), fact("process_safety_plan", "Not given", "missing")]


@pytest.mark.parametrize("expected, shown, same", [
    (412000, "$412,000, Ammonia release, Macon, 8 Mar 2024, open", True), (412000, "$41,200", False), (7, "7", True), (7, "17", False), (18, "18%", True),
    ("2027-02-01", "1 Feb 2027", True), ("2027-02-01", "2 Jan 2027", False), ("2027-02-01", "02/01/27", False),
    ("6 of 7", "6 of 7 locations. Not at Augusta", True), ("6 of 7", "16 of 7 locations", False), ("5 of 9", "5 of 9", True),
    ("48.6%", "48.6% on $1,066,000 premium", True), ("48.6%", "8.6%", False),
    ("Calloway Cold Storage, Inc.", "Calloway Cold Storage, Inc.", True), ("Self storage", "Self storage, drive-up and climate controlled units", True), ("Brandt Precision Castings", "Brandt Castings", False),
    ("Yes", "Yes, dated 14 May 2025", True), ("No", "Not given", False), ("No", None, False), (None, None, True), (None, "18%", False),
])
def test_matches(expected, shown, same):
    assert matches(expected, shown) is same


def test_a_right_result():
    s = score(KEY, prepared(RIGHT, findings=[finding("SUB-1")]))
    assert (s["facts_right"], s["facts_total"], s["wrongly_verified"], s["items_missed"], s["items_extra"]) == (3, 3, [], [], [])
    assert s["action_right"] and s["authority_right"] and not s["must_find_missed"] and (s["tokens_in"], s["tokens_out"]) == (100, 5)


def test_a_wrong_value_counts_most_when_it_is_marked_verified():
    s = score(KEY, prepared([fact("fein", "00-2"), fact("schedule_total", "$41,000,000", "unverified"), RIGHT[2]]))
    assert s["facts_right"] == 1 and s["wrongly_verified"] == ["fein"] and s["needs_a_person"] == ["schedule_total"]


def test_a_value_where_the_key_says_blank_is_wrong():
    s = score(KEY, prepared([*RIGHT[:2], fact("process_safety_plan", "Yes")]))
    assert s["wrongly_verified"] == ["process_safety_plan"]


def test_a_fact_left_out_is_wrong_only_when_the_key_has_a_value():
    s = score(KEY, prepared(RIGHT[1:2]))
    assert [w["id"] for w in s["facts_wrong"]] == ["fein"] and s["wrongly_verified"] == []


def test_an_optional_item_is_neither_missed_nor_extra():
    key = {**KEY, "optional_items": ["scan"]}
    for items in (("values",), ("values", "scan")):
        s = score(key, prepared(RIGHT, items=items))
        assert (s["items_missed"], s["items_extra"]) == ([], [])
    assert score(KEY, prepared(RIGHT, items=("values", "scan")))["items_extra"] == ["scan"]


def test_items_ignore_the_values_to_check():
    s = score(KEY, prepared(RIGHT, items=("roof", "check_fein")))
    assert (s["items_missed"], s["items_extra"]) == (["values"], ["roof"])


def test_a_record_counts_only_when_its_quotes_were_checked():
    assert score(KEY, prepared(RIGHT, findings=[finding("SUB-1", checked=False)]))["must_find_missed"] == ["SUB-1"]
    assert score(KEY, prepared(RIGHT, items=(item("duplicate", record("SUB-1")),)))["must_find_missed"] == []
    assert score(KEY, prepared(RIGHT, findings=[finding("SUB-9")]))["other_records_cited"] == ["SUB-9"]


def test_totals_and_table_include_failed_runs():
    runs = [score(KEY, prepared(RIGHT)), failed(KEY, "ReadError: no answer")]
    t = totals(runs)
    assert (t["runs"], t["failed"], t["facts_right"], t["facts_total"], t["action_right"], t["must_find_missed"]) == (2, 1, 3, 6, 1, 2)
    printed = table([{"id": "TF-1", "must_find": ["SUB-1"], "runs": runs}])
    assert "3/3" in printed and "no result" in printed and "ReadError: no answer" in printed


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda f: f.name)
def test_the_key_agrees_with_the_schedule_and_the_records(folder):
    key, facts = json.loads((folder / "expected.json").read_text()), json.loads((folder / "expected.json").read_text())["facts"]
    sheets = [s for d in open_folder(folder) for s in d.sheets.values()]
    assert any(facts["schedule_total"] in cells.values() for cells in sheets)
    assert facts["fein"].startswith("00-")
    assert set(key["must_find"]) <= RECORDS.keys()
    limit = facts["schedule_total"] > 25_000_000 or (facts["largest_loss"] or 0) > 250_000
    assert (key["authority"] == "Senior underwriter") == (limit or key["action"] == "refer")
    received = date.fromisoformat(json.loads((folder / "submission.json").read_text())["received"])
    stale = facts["valued"] is None or (received - date.fromisoformat(facts["valued"])).days > 90
    assert ("loss_runs" in key["items"]) == stale


UPLOADS = sorted(p.parent for p in FORMATS.glob("*/case.json"))


@pytest.mark.parametrize("folder", UPLOADS, ids=lambda f: f.name)
def test_every_upload_has_files_and_an_answer(folder):
    case, sizes = upload_case(folder), [p.stat().st_size for p in (folder / "files").iterdir()]
    assert 1 <= len(sizes) <= 10 and max(sizes) < 10_000_000
    assert case["refuse"] != ("expected" in case)
    if not case["refuse"]:
        assert set(case["expected"]["must_find"]) <= RECORDS.keys() and case["expected"]["facts"]["fein"].startswith("00-")


def upload(monkeypatch, refuse, converts, prepares):
    async def fake_prepare(folder, client):
        return prepares() if callable(prepares) else prepares
    monkeypatch.setattr(evaluate, "convert", converts)
    monkeypatch.setattr(evaluate, "prepare", fake_prepare)
    case = {"id": "TF-1", "received": "2026-12-30", "refuse": refuse, "expected": KEY}
    return asyncio.run(evaluate.one_upload(case, SAMPLES / "TF-20418", client=object()))


def say(error):
    def fail(*_):
        raise error
    return fail


def test_a_menu_is_right_only_when_refused(monkeypatch):
    fine = lambda files, folder: ["menu.pdf"]  # noqa: E731
    assert upload(monkeypatch, True, say(FilesRefused("Not insurance", [])), None)["accepted_or_refused_correctly"]
    late = upload(monkeypatch, True, fine, say(ReadError("No insurance document")))
    assert late["accepted_or_refused_correctly"] and late["refused_by"] == "reader"
    assert not upload(monkeypatch, True, fine, prepared())["accepted_or_refused_correctly"]


def test_a_good_upload_that_is_refused_scores_nothing(monkeypatch):
    r = upload(monkeypatch, False, say(FilesRefused("Damaged", [])), None)
    assert not r["accepted_or_refused_correctly"] and r["facts_right"] == 0 and r["facts_total"] == 3 and r["error"] == "Damaged"
    good = upload(monkeypatch, False, lambda files, folder: [], prepared(RIGHT, findings=[finding("SUB-1")]))
    assert good["accepted_or_refused_correctly"] and good["facts_right"] == 3


def test_a_failed_call_is_not_a_refusal(monkeypatch):
    error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://example.com"))
    assert not upload(monkeypatch, True, lambda files, folder: [], say(error))["accepted_or_refused_correctly"]


def test_the_upload_table_shows_what_got_through(monkeypatch):
    row = upload(monkeypatch, True, lambda files, folder: [], prepared())
    assert "0/1 were" in upload_table([{"id": "refuse-menu", "refuse": True, "must_find": [], "runs": [row]}])
