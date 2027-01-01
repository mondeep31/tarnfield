"""A broker's reply: its files join the submission, which is prepared again."""
import asyncio
import json
from datetime import UTC, datetime

import pytest

from server import uploads
from server.worker import work_once

from .sample import BROKER, READY, SMALL, WAITING, fact, prepared
from .test_uploads import APPLICATION, folders_in
from .test_visitors import owner_sql

REPLY = ("Reply.txt", b"The roof was replaced in 2019.")


def add(api, id, *files, user="ines"):
    return api.client.post(f"/api/submissions?reply_to={id}", files=[("files", f) for f in files], headers={"X-User": user})


@pytest.fixture
def work(api, settings):
    def once(**more):
        seen = {}

        async def prepare(folder, client, on_step):
            meta = json.loads((folder / "submission.json").read_text())
            seen.update(meta=meta, names=sorted(p.name for p in folder.iterdir()))
            result = prepared(meta["id"], **more)
            result.files = [f.model_copy(update={"name": n}) for f in result.files[:1] for n in seen["names"] if n != "submission.json"]
            return result
        assert asyncio.run(work_once(api.pool, settings, prepare, lambda: None))
        return seen
    return once


def without_roof(**more):
    items = [i.model_dump() for i in prepared("x").items if i.id != "roof"]
    return {"items": items, "facts": [fact("roof_years", "2019", sources=[{"file": "Reply.txt", "label": "Broker's reply"}]), fact("fein", "00-1 reworded")], **more}


def test_a_reply_joins_the_files_and_shows_what_it_changed(api, settings, work):
    waiting = api.get(f"/submissions/{BROKER}").json()
    assert waiting["status"] == "broker" and waiting["reply"] is None and waiting["prepared"]["email"]["sent_by"]
    reply = add(api, BROKER, REPLY)
    assert reply.status_code == 201, reply.text
    s = reply.json()
    assert (s["status"], s["run"]["state"], s["reply"]) == ("preparing", "queued", None) and "Reply.txt" in [f["name"] for f in s["files"]]
    seen = work(**{"action": "refer", **without_roof()})
    waited = datetime.now(UTC).date() - datetime.fromisoformat(waiting["received"]).date()
    assert seen["names"] == ["Reply.txt", "email.txt", "submission.json", "values.xlsx"]
    assert seen["meta"]["replies"] == [{"received": (datetime(2026, 12, 30) + waited).date().isoformat(), "files": ["Reply.txt"]}]
    s = api.get(f"/submissions/{BROKER}").json()
    assert s["status"] == "assistant" and s["prepared"]["email"]["sent_by"] is None
    assert s["reply"]["files"] == ["Reply.txt"] and [(c["kind"], c["was"], c["now"]) for c in s["reply"]["changes"]] == [
        ("recommendation", "Quote it", "Refer it"), ("settled", "Roof year missing", ""), ("answer", "Not given", "2019")]
    added, again = api.record(BROKER)[-2:]
    assert (added["kind"], added["text"], added["actor"]) == ("Received", "Broker\u2019s reply added", "Ines Varga") and len(added["detail"][1][1]) == 64
    assert ["Changed by the reply", "Settled: Roof year missing"] in again["detail"]
    assert api.get(f"/submissions/{BROKER}/files/Reply.txt").content == REPLY[1]
    assert not (settings.samples / BROKER / "Reply.txt").exists()


def test_what_is_still_open_can_be_asked_again_and_answered_again(api, settings, work):
    add(api, BROKER, REPLY)
    work()
    assert api.get(f"/submissions/{BROKER}").json()["prepared"]["items"][0]["status"] == "open"
    s = api.ok("ines", f"/submissions/{BROKER}/broker-email", {"items": ["roof"], "body": "Which roof?"})
    assert (s["status"], s["prepared"]["email"]["body"]) == ("broker", "Which roof?")
    api.refused(409, "already been sent", "ines", f"/submissions/{BROKER}/broker-email", {"items": ["roof"], "body": "Again"})
    assert add(api, BROKER, ("reply.txt", b"All of them.")).status_code == 201
    names = work(**without_roof())["names"]
    assert "Reply.txt" in names and "reply (2).txt" in names
    s = api.get(f"/submissions/{BROKER}").json()
    assert s["reply"]["files"] == ["reply (2).txt"] and len(folders_in(settings)) == 1


def test_a_reply_to_an_uploaded_file(api, settings, work):
    api.upload(APPLICATION)
    work()
    assert add(api, "TF-20415", REPLY).status_code == 201
    assert work()["names"] == ["Application.pdf", "Reply.txt", "submission.json"] and len(folders_in(settings)) == 1


def test_a_file_that_is_already_there_adds_nothing(api, settings):
    before = api.get(f"/submissions/{BROKER}").json()
    reply = add(api, BROKER, ("Copy.txt", b"Hello"))
    assert reply.status_code == 400 and "already in the submission" in reply.json()["error"]
    assert api.get(f"/submissions/{BROKER}").json() == before and folders_in(settings) == []


def test_a_reply_that_comes_while_an_underwriter_has_the_file(api, work):
    api.accept_all(READY, "marcus")
    assert add(api, READY, REPLY).status_code == 201
    work()
    s = api.get(f"/submissions/{READY}").json()
    assert s["status"] == "ready" and {i["status"] for i in s["prepared"]["items"]} == {"open"}


def test_who_may_add_a_reply_and_when(api):
    assert add(api, BROKER, REPLY, user="tomasz").status_code == 403
    assert add(api, BROKER, REPLY, user="marcus").status_code == 403
    assert add(api, "TF-404", REPLY).status_code == 404
    assert add(api, WAITING, REPLY).status_code == 409
    api.ok("marcus", f"/submissions/{READY}/decisions", {"action": "refer", "reason": "Outside my experience", "note": "Helen knows this trade better.", "to": "Helen Strand"})
    assert "referral is recorded" in add(api, READY, REPLY).json()["error"]
    assert add(api, BROKER, REPLY).status_code == 201
    assert "still being prepared" in add(api, BROKER, ("More.txt", b"More")).json()["error"]
    assert add(api.another_browser(), "TF-20415", REPLY).status_code == 404


def test_a_failed_run_after_a_reply_keeps_the_earlier_result_and_can_be_tried_again(api, settings, work):
    from tarnfield.read import ReadError

    async def fail(folder, client, on_step):
        raise ReadError("Cut short.")

    add(api, BROKER, REPLY)
    asyncio.run(work_once(api.pool, settings, fail, lambda: None))
    s = api.get(f"/submissions/{BROKER}").json()
    assert s["run"]["error"] == "Cut short." and s["prepared"] and s["reply"] is None
    api.ok("ines", f"/submissions/{BROKER}/runs")
    work(**without_roof())
    assert api.get(f"/submissions/{BROKER}").json()["reply"]["changes"]


def test_replies_are_deleted_with_the_visitor_and_the_record_stays(api, settings, work, admin_url):
    add(api, SMALL, REPLY)
    work(insured="Private Client Ltd")
    add(api, SMALL, ("Second.txt", b"Second"))
    work(insured="Private Client Ltd")
    owner_sql(admin_url, "UPDATE visitors SET last_seen_at = now() - interval '8 days'")
    assert uploads.sweep(api.pool, settings.uploads) == 1 and folders_in(settings) == []
    assert owner_sql(admin_url, "SELECT count(*) FROM results WHERE prepared::text LIKE %s", "%Private Client%") == [(0,)]
    assert owner_sql(admin_url, "SELECT count(*) FROM record WHERE submission = %s AND kind = 'Received'", SMALL) == [(3,)]
