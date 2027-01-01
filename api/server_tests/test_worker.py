import asyncio
import os
import subprocess
import sys

import pytest

from server import runs
from server.settings import API_FOLDER
from server.worker import TECHNICAL_PROBLEM, carry_out, work_once
from tarnfield.contract import Step
from tarnfield.read import ReadError

from .sample import LARGE, READY, SMALL, WAITING, prepared

STEP = Step(at="2026-12-30T10:00:00Z", actor="Model", text="Sorted the files", detail="", outcome="done")


@pytest.fixture
def work(api, settings):
    def once(prepare) -> bool:
        return asyncio.run(work_once(api.pool, settings, prepare, lambda: "client"))
    return once


async def good(folder, client, on_step):
    await on_step(STEP)
    return prepared(folder.name)


def ask(api, id=WAITING):
    return api.ok("ines", f"/submissions/{id}/runs")


def sql(api, query):
    with api.pool.connection() as conn:
        return conn.execute(query)


def test_success_shows_steps_as_they_happen(api, work):
    seen = []

    async def prepare(folder, client, on_step):
        await on_step(STEP)
        seen.append((await asyncio.to_thread(api.get, f"/submissions/{WAITING}")).json())
        return prepared(folder.name)

    assert ask(api)["status"] == "preparing"
    assert work(prepare) and not work(prepare)
    assert (seen[0]["status"], seen[0]["run"]["state"], len(seen[0]["run"]["steps"])) == ("preparing", "running", 1)
    s = api.get(f"/submissions/{WAITING}").json()
    assert (s["status"], s["insured"], s["run"]["state"]) == ("assistant", "Acme Storage", "done")
    assert [e["kind"] for e in api.record(WAITING)] == ["Received", "Prepared"]


def test_read_error_reaches_a_person(api, work):
    async def prepare(folder, client, on_step):
        raise ReadError("Page 3 is a scan, so a person needs to read it.")

    ask(api)
    work(prepare)
    s = api.get(f"/submissions/{WAITING}").json()
    assert (s["status"], s["run"]["error"]) == ("failed", "Page 3 is a scan, so a person needs to read it.")
    assert api.record(WAITING)[-1]["kind"] == "Failed"
    api.refused(409, "could not be prepared", "ines", f"/submissions/{WAITING}/ready")
    ask(api)
    work(good)
    assert api.get(f"/submissions/{WAITING}").json()["status"] == "assistant"


def test_a_failed_rerun_leaves_the_earlier_result_in_use(api, work):
    async def prepare(folder, client, on_step):
        raise ReadError("The model gave no answer.")

    before = api.get(f"/submissions/{READY}").json()
    ask(api, READY)
    work(prepare)
    after = api.get(f"/submissions/{READY}").json()
    assert (after["run"]["state"], after["run"]["error"]) == ("failed", "The model gave no answer.")
    assert {k: after[k] for k in ("status", "next", "prepared")} == {k: before[k] for k in ("status", "next", "prepared")}
    api.ok("marcus", f"/submissions/{READY}/decisions", {"action": "decline", "reason": "Outside appetite", "note": "Not for us this year."})


def test_unexpected_errors_keep_their_text_to_themselves(api, work, capsys):
    async def prepare(folder, client, on_step):
        raise RuntimeError("FEIN 00-4418207")

    ask(api)
    assert work(prepare) and work(prepare) and not work(prepare)
    assert api.get(f"/submissions/{WAITING}").json()["run"]["error"] == TECHNICAL_PROBLEM
    assert "4418207" not in capsys.readouterr().out


def test_an_unexpected_error_is_tried_once_more(api, work):
    async def prepare(folder, client, on_step):
        raise ConnectionError

    ask(api)
    work(prepare)
    assert api.get(f"/submissions/{WAITING}").json()["status"] == "preparing"
    work(good)
    assert api.get(f"/submissions/{WAITING}").json()["status"] == "assistant"
    assert [e["kind"] for e in api.record(WAITING)] == ["Received", "Prepared"]


def test_a_crashed_run_is_tried_once_more_then_failed(api, work):
    ask(api)
    first = runs.claim(api.pool)
    assert runs.claim(api.pool) is None  # Still alive as far as anyone knows
    runs.add_step(api.pool, first, STEP)
    sql(api, "UPDATE runs SET heartbeat_at = now() - interval '5 minutes'")
    second = runs.claim(api.pool)
    assert (second.id, second.attempt) == (first.id, 2)
    assert api.get(f"/submissions/{WAITING}").json()["run"]["steps"] == []
    runs.succeed(api.pool, first, prepared(WAITING))  # The first worker wakes up too late
    assert not runs.add_step(api.pool, first, STEP)
    assert api.get(f"/submissions/{WAITING}").json()["prepared"] is None
    sql(api, "UPDATE runs SET heartbeat_at = now() - interval '5 minutes'")
    assert not work(good)
    s = api.get(f"/submissions/{WAITING}").json()
    assert s["status"] == "failed" and "couldn't be prepared" in s["run"]["error"]


def test_a_worker_told_to_stop_puts_the_run_back(api, settings):
    async def stop_midway():
        started = asyncio.Event()

        async def prepare(folder, client, on_step):
            started.set()
            await asyncio.sleep(60)

        task = asyncio.create_task(carry_out(api.pool, runs.claim(api.pool), settings.samples, prepare, lambda: None))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    ask(api)
    asyncio.run(stop_midway())
    assert runs.claim(api.pool).attempt == 2


def test_reset_stops_a_run(api, work):
    after_reset = []

    async def prepare(folder, client, on_step):
        await asyncio.to_thread(api.ok, "ines", "/reset")
        await on_step(STEP)
        after_reset.append("kept spending")

    ask(api)
    work(prepare)
    assert after_reset == [] and api.get(f"/submissions/{WAITING}").json()["next"] == "Not prepared yet"


def test_preparing_again_keeps_corrections_and_reopens_accepted_items(api, work):
    api.accept_all(READY, "marcus")
    api.correct(READY, "fein", "00-9")
    ask(api, READY)
    api.refused(409, "still being prepared", "ines", f"/submissions/{READY}/facts/fein", {"value": "1"}, "PATCH")
    api.refused(409, "still being prepared", "marcus", f"/submissions/{READY}/decisions", {"action": "decline", "reason": "x", "note": "Not for us at all"})
    work(good)
    s = api.get(f"/submissions/{READY}").json()
    assert s["status"] == "ready" and {i["status"] for i in s["prepared"]["items"]} == {"open"}
    assert next(f["value"] for f in s["prepared"]["facts"] if f["id"] == "fein") == "00-9"


def test_who_and_when(api):
    api.refused(403, "Compliance", "tomasz", f"/submissions/{SMALL}/runs")
    api.ok("marcus", f"/submissions/{READY}/decisions", {"action": "refer", "reason": "Outside my experience", "note": "Helen knows this trade better.", "to": "Helen Strand"})
    api.refused(409, "been referred", "helen", f"/submissions/{READY}/runs")
    ask(api)
    api.refused(409, "already being prepared", "ines", f"/submissions/{WAITING}/runs")


def test_daily_cap_counts_retries_and_survives_a_reset(api):
    ask(api)
    runs.claim(api.pool)
    sql(api, "UPDATE runs SET heartbeat_at = now() - interval '5 minutes'")
    runs.claim(api.pool)
    ask(api, SMALL)  # Two attempts and one waiting: the limit for preparing files is used
    api.refused(429, "limit for preparing files", "ines", f"/submissions/{LARGE}/runs")
    runs.claim(api.pool)
    api.ok("ines", "/reset")
    api.refused(429, "limit for preparing files", "ines", f"/submissions/{LARGE}/runs")
    sql(api, "UPDATE runs SET requested_at = now() - interval '1 day'")
    ask(api, LARGE)


def test_the_api_never_loads_the_model_library():
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    subprocess.run([sys.executable, "-c", "import server.app, sys; assert 'anthropic' not in sys.modules"], cwd=API_FOLDER, env=env, check=True)
