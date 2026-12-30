import json
from hashlib import sha256

import psycopg
import pytest

from server import database, record

from .sample import LARGE, READY, SMALL


def test_hashes_follow_the_documented_recipe(api):
    prev = "0" * 64
    for e in api.record(READY):
        body = json.dumps({k: e[k] for k in ("seq", "at", "actor", "kind", "text", "detail")}, ensure_ascii=False, separators=(",", ":"))
        assert e["prev"] == prev and e["hash"] == sha256((prev + body).encode()).hexdigest()
        prev = e["hash"]


@pytest.mark.parametrize("table", ["record", "corrections", "emails", "decisions"])
@pytest.mark.parametrize("change", ["UPDATE {} SET submission = 'x'", "DELETE FROM {}", "TRUNCATE {} CASCADE"])
def test_history_cannot_be_changed(api, admin_url, table, change):
    """The app's role lacks the permission. The triggers also stop the owner's ordinary mistakes."""
    with pytest.raises(psycopg.errors.InsufficientPrivilege), api.pool.connection() as conn:
        conn.execute(change.format(table))
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), psycopg.connect(admin_url) as conn:
        conn.execute(change.format(table))


@pytest.mark.parametrize("attempt", ["ALTER TABLE record DISABLE TRIGGER append_only", "DROP TRIGGER append_only ON record", "DROP TABLE record CASCADE", "CREATE TABLE mine (x int)",
                                     "CREATE OR REPLACE FUNCTION refuse_change() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NULL; END'", "SET session_replication_role = replica", "SET ROLE tarnfield"])
def test_the_app_cannot_switch_the_protection_off(api, attempt):
    with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.InvalidParameterValue)), api.pool.connection() as conn:
        conn.execute(attempt)


def test_the_app_refuses_to_run_as_the_owner(admin_url, settings):
    with database.open_pool(admin_url) as pool, pytest.raises(RuntimeError, match="restricted role"):
        database.check(pool)


def test_an_event_cut_off_the_end_is_noticed_from_the_log(api, admin_url, capsys):
    capsys.readouterr()
    api.correct(SMALL, "fein", "00-2")
    lines = [f"api-1  | {line}" for line in capsys.readouterr().out.splitlines()]
    with psycopg.connect(admin_url, row_factory=psycopg.rows.dict_row) as conn:
        assert record.missing_from(conn, lines) == []
        conn.execute("ALTER TABLE record DISABLE TRIGGER append_only")
        conn.execute("DELETE FROM record WHERE submission = %s AND seq = 3", (SMALL,))
        assert record.check_all(conn)[1] == []  # The shorter chain still holds together
        assert [(m["submission"], m["seq"]) for m in record.missing_from(conn, lines)] == [(SMALL, 3)]


def test_tampering_is_noticed(api, admin_url):
    with psycopg.connect(admin_url) as conn:
        conn.execute("ALTER TABLE record DISABLE TRIGGER append_only")
        conn.execute("UPDATE record SET text = 'Something else' WHERE submission = %s AND seq = 2", (READY,))
        conn.execute("ALTER TABLE record ENABLE TRIGGER append_only")
    assert api.get(f"/submissions/{READY}/record").headers["X-Record-Intact"] == "false"
    with api.pool.connection() as conn:
        assert record.check_all(conn)[1] == [(1, READY, 2)]


def test_reset_starts_again_and_keeps_the_old_record(api):
    before = api.get(f"/submissions/{SMALL}").json()
    api.ok("ines", "/reset")  # Nothing to undo yet
    api.correct(SMALL, "fein", "00-2")
    assert api.ok("ines", "/reset") == {"ok": True}
    after = api.get(f"/submissions/{SMALL}").json()
    assert after | {"received": ""} == before | {"received": ""}  # Samples always arrived a set time before the visitor did
    with api.pool.connection() as conn:
        assert [e.kind for e in record.events(conn, 1, SMALL)] == ["Received", "Prepared", "Corrected"]
        assert conn.execute("SELECT count(*) AS n FROM workspaces").fetchone()["n"] == 2


def test_the_record_holds_the_information_and_the_reasons(api):
    p = api.get(f"/submissions/{LARGE}").json()["prepared"]
    told = next(e for e in api.record(LARGE) if e["kind"] == "Prepared")["detail"]
    text = "\n".join(v for _, v in told)
    for words in (*(f"{f['label']}: {f['value']}" for f in p["facts"]), *(i["title"] for i in p["items"]), *(f["headline"] for f in p["findings"]), *(r["text"] for r in p["recommendation"]["because"])):
        assert words in text
    assert [k for k, _ in told].count("Rule") == len(p["rules"])
