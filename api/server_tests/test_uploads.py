import asyncio
import json
import logging
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from intake_tests import make
from server import runs, uploads
from server.app import create_app
from server.worker import work_once

from .conftest import Api
from .sample import prepared
from .test_visitors import owner_sql

APPLICATION = ("Application.pdf", make.pdf())


def folders_in(settings) -> list[str]:
    return sorted(p.name for p in settings.uploads.iterdir()) if settings.uploads.exists() else []


def test_an_upload_is_checked_stored_queued_and_prepared(api, settings):
    reply = api.upload(APPLICATION, ("../../SOV <2027>.csv", b"Insured location,Total insured value\nMacon,100\n"))
    s = reply.json()
    assert reply.status_code == 201 and (s["id"], s["status"], s["owner"], s["insured"], s["run"]["state"]) == ("TF-20410", "preparing", "Ines Varga", "", "queued")
    event = api.record("TF-20410")[0]
    assert (event["kind"], event["actor"]) == ("Received", "Ines Varga")
    assert event["detail"][1][0] == "Application.pdf" and len(event["detail"][1][1].split()[-1]) == 64
    assert event["detail"][2][0] == "SOV 2027_.csv" and "CSV file turned into .xlsx. Saved as SOV 2027_.xlsx" in event["detail"][2][1]

    async def prepare(folder, client, on_step):
        assert json.loads((folder / "submission.json").read_text())["id"] == "TF-20410"
        assert sorted(p.suffix for p in folder.iterdir()) == [".json", ".pdf", ".xlsx"]
        return prepared("TF-20410")

    asyncio.run(work_once(api.pool, settings, prepare, lambda: None))
    assert api.get("/submissions/TF-20410").json()["status"] == "assistant"
    file = api.get("/submissions/TF-20410/files/Application.pdf")
    assert file.content.startswith(b"%PDF-") and file.headers["content-type"] == "application/pdf"
    assert "sandbox" in file.headers["content-security-policy"] and file.headers["x-content-type-options"] == "nosniff"
    assert api.get("/submissions/TF-20410/sheets/SOV 2027_.xlsx").json()["sheets"][0]["rows"][1]["cells"][1] == {"ref": "B2", "value": 100}
    assert api.get("/submissions/TF-20410/files/submission.json").status_code == 404


def test_another_visitors_upload_is_not_found_in_any_way(api):
    api.upload(APPLICATION)
    other = api.another_browser()
    missing = other.get("/submissions/TF-1234567").json()
    for path in ("", "/record", "/files/Application.pdf", "/sheets/Application.pdf"):
        reply = other.get(f"/submissions/TF-20410{path}")
        assert (reply.status_code, reply.json()) == (404, missing)
    for method, path, body in (("PATCH", "/facts/fein", {"value": "1"}), ("POST", "/ready", None), ("POST", "/runs", None), ("POST", "/items/roof/acknowledge", None),
                               ("POST", "/decisions", {"action": "decline"}), ("POST", "/broker-email", {"items": ["roof"], "body": "x"})):
        reply = other.send("ines", f"/submissions/TF-20410{path}", body, method)
        assert (reply.status_code, reply.json()) == (404, missing)
    assert "TF-20410" not in other.get("/submissions").text


def test_nothing_is_saved_when_a_file_is_refused(api, settings, capsys):
    before = api.get("/submissions").json()
    reply = api.upload(APPLICATION, ("secret-client.pdf", make.EXE))
    assert reply.status_code == 400 and list(reply.json()) == ["error", "files"]
    assert [f["name"] for f in reply.json()["files"]] == ["secret-client.pdf"]
    assert api.get("/submissions").json() == before and folders_in(settings) == []
    assert "secret-client" not in capsys.readouterr().out


def test_who_and_how_many(api):
    assert api.upload(APPLICATION, user="tomasz").status_code == 403
    assert api.upload(APPLICATION, user="mallory").status_code == 400
    assert "between 1 and 10" in api.upload(*[APPLICATION] * 11).json()["error"]
    reply = api.client.post("/api/submissions", data={"files": "text, not a file"}, headers={"X-User": "ines"})
    assert reply.status_code == 400 and "between 1 and 10" in reply.json()["error"]
    big = api.client.post("/api/submissions", content=(b"x" * 1_000_000 for _ in range(30)), headers={"X-User": "ines", "Content-Type": "multipart/form-data; boundary=x"})
    assert big.status_code == 400


def test_limits_per_visitor_and_for_everyone(api, admin_url):
    owner_sql(admin_url, "UPDATE visitors SET last_seen_at = now()")
    for _ in range(3):
        assert api.upload(APPLICATION).status_code == 201
        owner_sql(admin_url, "UPDATE runs SET state = 'failed', attempts = 0")
    assert "3 submissions a day" in api.upload(APPLICATION).json()["error"]
    api.ok("ines", "/reset")
    assert api.upload(APPLICATION).status_code == 429  # A reset doesn't refill it
    other = api.another_browser()
    assert other.upload(APPLICATION).status_code == 201
    assert "limit of submissions for today" in api.another_browser().upload(APPLICATION).json()["error"]


@pytest.mark.parametrize("change, words", [({"upload_space_mb": 0}, "no room"), ({"runs_per_visitor": 0}, "0 files prepared a day"), ({"runs_per_day": 0}, "limit of 0")])
def test_full_disk_and_run_limits_refuse_uploads(settings, change, words):
    with TestClient(create_app(replace(settings, **change))) as client:
        reply = Api(client).upload(APPLICATION)
    assert reply.status_code == 429 and words in reply.json()["error"] and folders_in(settings) == []


def test_a_failed_save_leaves_no_files(api, settings, monkeypatch):
    monkeypatch.setattr(runs, "request", lambda *_: 1 / 0)
    assert api.upload(APPLICATION).status_code == 500
    assert folders_in(settings) == [] and "TF-20410" not in api.get("/submissions").text


def test_files_go_after_a_week_away_and_the_record_stays(api, settings, admin_url):
    api.upload(APPLICATION)
    claim = runs.claim(api.pool)
    runs.succeed(api.pool, claim, prepared("TF-20410", insured="Private Client Ltd"))
    assert uploads.sweep(api.pool, settings.uploads) == 0 and len(folders_in(settings)) == 1
    owner_sql(admin_url, "UPDATE visitors SET last_seen_at = now() - interval '8 days'")
    assert uploads.sweep(api.pool, settings.uploads) == 1 and folders_in(settings) == []
    assert owner_sql(admin_url, "SELECT count(*) FROM results WHERE prepared::text LIKE %s", "%Private Client%") == [(0,)]
    assert owner_sql(admin_url, "SELECT kind FROM record WHERE submission = 'TF-20410' ORDER BY seq") == [("Received",), ("Prepared",)]
    assert owner_sql(admin_url, "SELECT count(*) > 0 FROM results") == [(True,)]  # The samples' results are shared and stay


def test_reset_deletes_uploads_and_an_active_visitor_keeps_theirs(api, settings):
    other = api.another_browser()
    api.upload(APPLICATION)
    other.upload(APPLICATION)
    api.ok("ines", "/reset")
    assert uploads.sweep(api.pool, settings.uploads) == 1
    assert other.get("/submissions/TF-20410/files/Application.pdf").status_code == 200
    assert api.get("/submissions/TF-20410").status_code == 404


def test_the_servers_own_log_leaves_out_error_messages(api, monkeypatch, caplog, capsys):
    def fail(*_):
        raise ValueError("Private Client Ltd")

    monkeypatch.setattr("server.files.reference", fail)
    assert api.get("/references/P-03").status_code == 500
    out = capsys.readouterr().out
    assert "Private Client" not in out and '"where": "test_uploads.py:' in out
    entry = logging.LogRecord("uvicorn.error", logging.ERROR, "", 0, "Exception in ASGI application", (), (ValueError, ValueError("x"), None))
    assert all(f(entry) if callable(f) else f.filter(entry) for f in logging.getLogger("uvicorn.error").filters) and entry.exc_info is None
