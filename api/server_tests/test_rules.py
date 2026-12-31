"""Who may do what, and when."""
import threading
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from server import limits

from .sample import BROKER, LARGE, READY, REFERRED, SMALL, WAITING, prepared

QUOTE = {"action": "quote", "reason": "Fits appetite", "note": "Good risk at this price."}
DECLINE = {**QUOTE, "action": "decline"}
REFER = {**QUOTE, "action": "refer", "to": "Helen Strand"}


def test_starting_state(api):
    rows = {r["id"]: r for r in api.get("/submissions").json()}
    assert {k: (r["status"], r["next"], r["owner"]) for k, r in rows.items()} == {
        SMALL: ("assistant", "Ask the broker about 2 items", "Ines Varga"), LARGE: ("assistant", "Ask the broker about 2 items", "Ines Varga"),
        WAITING: ("preparing", "Not prepared yet", "Ines Varga"), READY: ("ready", "Recommended: quote", "Marcus Oyelaran"),
        REFERRED: ("referred", "Referred by Marcus Oyelaran", "Helen Strand"), BROKER: ("broker", "Asked about 2 items", "Joel Amadi")}
    assert [e["kind"] for e in api.record(REFERRED)] == ["Received", "Prepared", "Handed over", "Decided"]
    assert [e["kind"] for e in api.record(BROKER)] == ["Received", "Prepared", "Sent"]
    assert all(["Origin", "Part of the sample data"] in e["detail"] for id in (BROKER, REFERRED) for e in api.record(id)[1:])
    waiting = api.get(f"/submissions/{WAITING}").json()
    assert (waiting["prepared"], waiting["run"]) == (None, {"state": "none", "steps": [], "error": None})
    assert waiting["files"] == [{"name": "email.txt", "kind": "other"}, {"name": "values.xlsx", "kind": "other"}]
    assert api.get(f"/submissions/{SMALL}").json()["files"][1] == {"name": "values.xlsx", "kind": "schedule"}


def test_changes_need_a_known_person(api):
    api.refused(400, "who you are", "", f"/submissions/{SMALL}/ready")
    api.refused(400, "who you are", "mallory", f"/submissions/{SMALL}/ready")


def test_email(api):
    path, body = f"/submissions/{SMALL}/broker-email", {"items": ["roof", "f1"], "body": "Please send the roof year."}
    api.refused(403, "assistant sends", "marcus", path, body)
    api.refused(403, "assistant sends", "tomasz", path, body)
    api.refused(400, "at least one", "ines", path, {"items": [], "body": "Hi"})
    api.refused(400, "questions have changed", "ines", path, {"items": ["scan"], "body": "Hi"})
    api.refused(400, "questions have changed", "ines", path, {"items": ["nope"], "body": "Hi"})
    api.refused(400, "Write a message", "ines", path, {"items": ["roof"], "body": " "})
    s = api.ok("ines", path, body)
    assert (s["status"], s["next"], s["prepared"]["email"]["sent_by"]) == ("broker", "Asked about 2 items", "Ines Varga")
    assert [i["status"] for i in s["prepared"]["items"]] == ["asked", "open"]
    api.refused(409, "already been sent", "ines", path, body)
    assert api.record(SMALL)[-1]["detail"][1] == ["Message", body["body"]]


def test_email_is_refused_once_an_underwriter_has_the_file(api):
    api.refused(409, "already with an underwriter", "ines", f"/submissions/{READY}/broker-email", {"items": ["roof"], "body": "Hi"})


def test_hand_over(api):
    path = f"/submissions/{SMALL}/ready"
    for user in ("marcus", "helen", "tomasz"):
        api.refused(403, "assistant passes files on", user, path)
    s = api.ok("ines", path)
    assert (s["status"], s["owner"]) == ("ready", "Marcus Oyelaran")
    api.refused(409, "already with an underwriter", "ines", path)


def test_accepting_items(api):
    path = f"/submissions/{READY}/items/roof/acknowledge"
    for user in ("ines", "tomasz"):
        api.refused(403, "Only an underwriter", user, path)
    for missing in ("f1", "nope"):
        api.refused(404, "couldn't find this item", "marcus", f"/submissions/{READY}/items/{missing}/acknowledge")
    item = api.ok("marcus", path)["prepared"]["items"][0]
    assert (item["status"], item["by"]) == ("acknowledged", "Marcus Oyelaran")
    api.ok("marcus", path)
    assert [e["kind"] for e in api.record(READY)].count("Acknowledged") == 1


@pytest.mark.parametrize("body, status, words", [
    ({**QUOTE, "action": "approve"}, 400, "Choose quote"), ({**QUOTE, "reason": " "}, 400, "Choose a reason"), ({**QUOTE, "note": "short"}, 400, "10 characters"),
    ({}, 400, "Choose quote"), ({**REFER, "to": "Ines Varga"}, 400, "higher authority"), ({**REFER, "to": None}, 400, "higher authority"),
    ({**REFER, "to": "Marcus Oyelaran"}, 400, "higher authority"), (QUOTE, 409, "Accept each open item")])
def test_decision_details_are_checked(api, body, status, words):
    api.refused(status, words, "marcus", f"/submissions/{READY}/decisions", body)


def test_who_may_decide(api):
    for user in ("ines", "tomasz"):
        api.refused(403, "Only an underwriter", user, f"/submissions/{READY}/decisions", DECLINE)
    api.refused(403, "with Marcus Oyelaran", "helen", f"/submissions/{READY}/decisions", DECLINE)
    api.refused(409, "hasn't passed", "marcus", f"/submissions/{SMALL}/decisions", DECLINE)


def test_quote_closes_the_file(api):
    api.accept_all(READY, "marcus")
    s = api.ok("marcus", f"/submissions/{READY}/decisions", QUOTE)
    assert (s["status"], s["next"], s["decisions"][0]["agreed"]) == ("decided", "Decided to quote", True)
    closed = "closed to changes"
    api.refused(409, closed, "marcus", f"/submissions/{READY}/decisions", QUOTE)
    api.refused(409, closed, "ines", f"/submissions/{READY}/facts/fein", {"value": "1"}, "PATCH")
    api.refused(409, closed, "ines", f"/submissions/{READY}/ready")
    api.refused(409, closed, "marcus", f"/submissions/{READY}/items/roof/acknowledge")
    api.refused(409, closed, "ines", f"/submissions/{READY}/broker-email", {"items": ["roof"], "body": "x"})
    api.refused(409, closed, "ines", f"/submissions/{READY}/runs")


def test_over_the_limit_is_referred_then_quoted(api):
    path = f"/submissions/{LARGE}/decisions"
    api.ok("ines", f"/submissions/{LARGE}/ready")
    api.refused(403, "$48.2M is over your $25.0M limit", "marcus", path, QUOTE)
    accept = f"/submissions/{LARGE}/items/{api.get(f'/submissions/{LARGE}').json()['prepared']['items'][0]['id']}/acknowledge"
    api.refused(403, "over your $25.0M limit", "marcus", accept)
    s = api.ok("marcus", path, REFER)
    assert (s["status"], s["owner"], s["decisions"][0]["agreed"], s["decisions"][0]["to"]) == ("referred", "Helen Strand", True, "Helen Strand")
    api.refused(403, "with Helen Strand", "marcus", path, DECLINE)
    api.refused(400, "higher authority", "helen", path, REFER)
    api.refused(403, "with Helen Strand", "marcus", accept)
    api.accept_all(LARGE, "helen")
    s = api.ok("helen", path, QUOTE)
    assert (s["status"], s["decisions"][1]["agreed"]) == ("decided", None)
    assert [e["text"] for e in api.record(LARGE)][-1] == "Decided to quote" and "Referred to Helen Strand" in [e["text"] for e in api.record(LARGE)]


def test_correction_is_recorded_with_old_and_new_values(api):
    path = f"/submissions/{SMALL}/facts/named_insured"
    api.refused(403, "Compliance", "tomasz", path, {"value": "X"}, "PATCH")
    api.refused(404, "couldn't find this fact", "ines", f"/submissions/{SMALL}/facts/nope", {"value": "X"}, "PATCH")
    api.refused(400, "Enter a value", "ines", path, {"value": "  "}, "PATCH")
    api.correct(SMALL, "named_insured", "Acme One")
    s = api.correct(SMALL, "named_insured", "Acme Two", "marcus")
    fact = next(f for f in s["prepared"]["facts"] if f["id"] == "named_insured")
    assert (fact["value"], fact["was"], fact["by"], fact["state"], s["insured"]) == ("Acme Two", "Acme Storage", "Marcus Oyelaran", "corrected", "Acme Two")
    assert api.record(SMALL)[-1]["detail"] == [["From", "Acme One"], ["To", "Acme Two"]]


def test_a_corrected_value_can_raise_the_authority_needed_but_not_lower_it(api):
    api.accept_all(READY, "marcus")
    s = api.correct(READY, "schedule_total", "$30.5M")
    assert (s["tiv"], s["prepared"]["authority"]) == (30_500_000, "Senior underwriter")
    api.refused(403, "over your $25.0M limit", "marcus", f"/submissions/{READY}/decisions", QUOTE)
    s = api.correct(LARGE, "schedule_total", "1,000,000")
    assert (s["tiv"], s["prepared"]["authority"]) == (48_200_000, "Senior underwriter")
    api.refused(400, "dollar amount", "ines", f"/submissions/{LARGE}/facts/schedule_total", {"value": "lots"}, "PATCH")


def test_correcting_a_fact_behind_a_rule_needs_a_senior(api):
    api.accept_all(READY, "marcus")
    api.correct(READY, "largest_loss", "$900,000")
    api.refused(403, "needs a senior underwriter", "marcus", f"/submissions/{READY}/decisions", QUOTE)


def test_nobody_quotes_an_unknown_or_forbidden_value():
    assert limits.value_to_use(prepared("x", None), None) is None
    assert limits.authority_needed(prepared("x", 60_000_000), 60_000_000, set()) is None
    assert limits.authority_needed(prepared("x", authority=None), 1, set()) is None


@pytest.mark.parametrize("text, amount", [("$48,200,000", 48_200_000), ("48200000", 48_200_000), ("$48.2M", 48_200_000), ("1.5 million", 1_500_000), ("0", None), ("-5", None), ("1,2", None), ("9" * 400, None), ("nan", None)])
def test_reading_dollars(text, amount):
    assert limits.dollars(text) == amount


def test_two_decisions_at_once(api):
    """Both requests are held at the row lock, then let go together. Only one can win."""
    path = f"/submissions/{READY}/decisions"
    with api.pool.connection() as holder, ThreadPoolExecutor(2) as both:
        holder.execute("SELECT 1 FROM submissions WHERE id = %s FOR UPDATE", (READY,))
        replies = [both.submit(api.send, "marcus", path, body) for body in (DECLINE, REFER)]
        for _ in range(100):
            waiting = holder.execute("SELECT count(*) AS n FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()").fetchone()["n"]
            holder.execute("SELECT pg_stat_clear_snapshot()")
            if waiting == 2:
                break
            threading.Event().wait(0.02)
        assert waiting == 2
        holder.commit()
        codes = sorted(r.result().status_code for r in replies)
    assert codes[0] == 200 and codes[1] in (403, 409)
    assert len(api.get(f"/submissions/{READY}").json()["decisions"]) == 1


def test_the_database_itself_refuses_a_second_final_decision(api):
    insert = "INSERT INTO decisions (workspace, submission, action, by, role, reason, note, at) VALUES (1, %s, 'decline', 'a', 'b', 'c', 'd', now())"
    with pytest.raises(psycopg.errors.UniqueViolation), api.pool.connection() as conn:
        conn.execute(insert, (SMALL,))
        conn.execute(insert, (SMALL,))


def test_quoting_against_a_decline_takes_a_senior_and_says_so(api):
    advised = prepared(REFERRED, 38_000_000, "Senior underwriter", "decline")
    with api.pool.connection() as conn:
        result = conn.execute("INSERT INTO results (prepared) VALUES (%s) RETURNING id", (Jsonb(advised.model_dump()),)).fetchone()["id"]
        conn.execute("UPDATE submissions SET result = %s WHERE id = %s", (result, REFERRED))
    path = f"/submissions/{REFERRED}/decisions"
    api.accept_all(REFERRED, "helen")
    api.refused(409, "Exception to the guide", "helen", path, QUOTE)
    assert api.ok("helen", path, {**QUOTE, "reason": "Exception to the guide"})["status"] == "decided"


def test_nobody_accepts_items_before_the_file_is_handed_over(api):
    api.refused(409, "hasn't passed this file on", "marcus", f"/submissions/{SMALL}/items/roof/acknowledge")


def test_one_address_cannot_use_up_every_new_visit(api):
    fresh = lambda address: TestClient(api.client.app).get("/api/submissions", headers={"X-Real-IP": address}).status_code  # noqa: E731
    assert [fresh("203.0.113.9") for _ in range(31)] == [200] * 30 + [429]
    assert fresh("203.0.113.10") == 200
