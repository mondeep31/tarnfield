import json
from hashlib import sha256

import psycopg
import pytest

from server import record

from .sample import READY, SMALL


def test_hashes_follow_the_documented_recipe(api):
    prev = "0" * 64
    for e in api.record(READY):
        body = json.dumps({k: e[k] for k in ("seq", "at", "actor", "kind", "text", "detail")}, ensure_ascii=False, separators=(",", ":"))
        assert e["prev"] == prev and e["hash"] == sha256((prev + body).encode()).hexdigest()
        prev = e["hash"]


@pytest.mark.parametrize("table", ["record", "corrections", "emails", "decisions"])
@pytest.mark.parametrize("change", ["UPDATE {} SET submission = 'x'", "DELETE FROM {}", "TRUNCATE {} CASCADE"])
def test_history_cannot_be_changed(api, table, change):
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"), api.pool.connection() as conn:
        conn.execute(change.format(table))


def test_tampering_is_noticed(api):
    with api.pool.connection() as conn:
        assert record.check_all(conn)[1] == []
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
    assert api.get(f"/submissions/{SMALL}").json() == before
    with api.pool.connection() as conn:
        assert [e.kind for e in record.events(conn, 1, SMALL)] == ["Received", "Prepared", "Corrected"]
        assert conn.execute("SELECT count(*) AS n FROM workspaces").fetchone()["n"] == 2
