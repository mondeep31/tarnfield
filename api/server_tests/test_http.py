import pytest

from server import seed
from server.migrate import migrate

from .sample import SMALL


def test_health_and_references(api):
    assert api.get("/health").json() == {"ok": True}
    assert api.get("/references/P-03").json()["title"] == "Ammonia refrigeration"
    found = api.get("/references/SUB-24-3381").json()
    assert found["title"] == "CCS Logistics, LLC" and ["FEIN", "00-7730164"] in found["lines"]
    assert api.get("/references/NOPE").status_code == 404
    assert api.get("/accuracy").status_code == 404


def test_files_and_sheets(api):
    file = api.get(f"/submissions/{SMALL}/files/email.txt")
    assert (file.text, file.headers["content-disposition"][:6]) == ("Hello", "inline")
    sheet = api.get(f"/submissions/{SMALL}/sheets/values.xlsx").json()["sheets"][0]
    assert sheet == {"name": "Values", "rows": [{"row": 1, "cells": [{"ref": "A1", "value": "Total"}, {"ref": "B1", "value": 10_000_000}]}]}
    assert api.get(f"/submissions/{SMALL}/sheets/email.txt").status_code == 404


@pytest.mark.parametrize("name", ["expected.json", "submission.json", "../TF-2/email.txt", "..%2FTF-2%2Femail.txt", "%2e%2e%2f%2e%2e%2fseed%2fTF-1.json", "%2Fetc%2Fpasswd", "%2e%2e", "email.txt%00", "%00"])
@pytest.mark.parametrize("kind", ["files", "sheets"])
def test_only_the_submissions_own_files(api, kind, name):
    reply = api.get(f"/submissions/{SMALL}/{kind}/{name}")
    assert reply.status_code == 404 and list(reply.json()) == ["error"]


@pytest.mark.parametrize("path", ["/nowhere", "/submissions/TF-999", "/submissions/TF-999/record"])
def test_unknown_addresses(api, path):
    reply = api.get(path)
    assert reply.status_code == 404 and list(reply.json()) == ["error"]


def test_size_limits(api):
    path = f"/submissions/{SMALL}/facts/fein"
    api.refused(400, "too long", "ines", path, {"value": "x" * 501}, "PATCH")
    api.refused(400, "too long", "ines", path, {"value": "x" * 100_000}, "PATCH")
    chunks = (b"x" * 10_000 for _ in range(10))
    reply = api.client.patch(f"/api{path}", content=chunks, headers={"X-User": "ines", "content-type": "application/json"})
    assert reply.status_code == 400 and "too long" in reply.json()["error"]


@pytest.mark.parametrize("raw", [b"{", b"[]", b'{"value": 5}', b'{"value": "a\\u0000b"}', b'{"value": "\\ud800"}'])
def test_malformed_requests(api, raw):
    reply = api.client.patch(f"/api/submissions/{SMALL}/facts/fein", content=raw, headers={"X-User": "ines", "content-type": "application/json"})
    assert reply.status_code == 400 and list(reply.json()) == ["error"]


def test_a_crash_shows_no_details(api, monkeypatch):
    monkeypatch.setattr("server.files.reference", lambda ref: 1 / 0)
    reply = api.get("/references/P-03")
    assert reply.status_code == 500 and reply.json() == {"error": "Something went wrong on our side. Try again."}


def test_migrating_twice_changes_nothing(api, admin_url, settings):
    before = api.get("/submissions").json()
    migrate(admin_url, settings.database_url)
    assert api.get("/submissions").json() == before


def test_a_broken_saved_result_waits_instead_of_stopping_the_server(folders, tmp_path):
    (tmp_path / "TF-1.json").write_text('{"id": "TF-1"}')
    assert seed._saved_result(tmp_path, "TF-1") is None
