"""Whose data is whose."""
import pytest

from server import visitors
from server.guard import from_our_pages
from server.settings import Settings

from .sample import READY, SMALL


def owner_sql(admin_url, query, *values):
    import psycopg
    with psycopg.connect(admin_url) as conn:
        cursor = conn.execute(query, values)
        return cursor.fetchall() if cursor.description else None


def test_each_browser_has_its_own_workspace(api):
    other = api.another_browser()
    api.correct(SMALL, "fein", "00-MINE")
    assert "00-MINE" not in other.get(f"/submissions/{SMALL}").text
    api.ok("ines", "/reset")
    other.correct(SMALL, "fein", "00-THEIRS")
    api.ok("ines", "/reset")
    assert "00-THEIRS" in other.get(f"/submissions/{SMALL}").text


def test_the_token_is_random_hidden_from_scripts_and_not_stored(api, admin_url, capsys):
    header = api.another_browser().client.get("/api/health", headers={"Cookie": ""})
    assert "set-cookie" not in header.headers  # Health checks don't create workspaces
    api.client.cookies.clear()
    cookie = api.get("/submissions").headers["set-cookie"]
    token = cookie.split("=", 1)[1].split(";")[0]
    assert len(token) == 43 and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert token.encode() not in b"".join(bytes(h) for (h,) in owner_sql(admin_url, "SELECT token_hash FROM visitors WHERE token_hash IS NOT NULL"))
    assert token not in capsys.readouterr().out
    assert "set-cookie" not in api.get("/submissions").headers


def test_the_public_cookie_cannot_be_planted_by_a_neighbouring_site():
    cookie = visitors.cookie(Settings("", None, "https://example.com"), "x")
    assert cookie.startswith("__Host-") and "; Secure" in cookie and "; Path=/" in cookie and "Domain" not in cookie


def test_a_token_chosen_by_someone_else_is_replaced(api):
    api.client.cookies.clear()
    reply = api.client.get("/api/submissions", headers={"Cookie": "tarnfield=chosen-by-an-attacker"})
    assert reply.status_code == 200 and "chosen-by-an-attacker" not in reply.headers["set-cookie"]


def test_an_error_still_sends_the_new_session(api):
    api.client.cookies.clear()
    reply = api.get("/submissions/TF-999")
    assert reply.status_code == 404 and "set-cookie" in reply.headers


@pytest.mark.parametrize("origin", [None, "", "null", "https://evil.example", "http://localhost.evil.example", "https://localhost"])
def test_changes_from_other_sites_are_refused(api, origin):
    del api.client.headers["Origin"]
    headers = {"X-User": "marcus"} | ({"Origin": origin} if origin is not None else {})
    for method, path in (("POST", "/reset"), ("PATCH", f"/submissions/{SMALL}/facts/fein"), ("POST", f"/submissions/{READY}/decisions"), ("POST", "/submissions")):
        reply = api.client.request(method, f"/api{path}", headers=headers)
        assert reply.status_code == 403 and "did not come from this site" in reply.json()["error"]


def test_only_the_public_address_counts_once_it_is_set():
    ours = "https://example.com"
    assert from_our_pages(ours, ours)
    assert not any(from_our_pages(o, ours) for o in ("http://example.com", "https://example.com.evil.example", "https://sub.example.com", "http://localhost:3000", ""))


def test_replies_are_never_cached(api):
    for path in ("/submissions", f"/submissions/{SMALL}/files/email.txt", "/submissions/none"):
        assert api.get(path).headers["cache-control"] == "private, no-store"


def test_a_visitor_away_for_a_week_starts_again(api, admin_url):
    api.correct(SMALL, "fein", "00-MINE")
    owner_sql(admin_url, "UPDATE visitors SET last_seen_at = now() - interval '8 days'")
    with api.pool.connection() as conn:
        visitors.forget_idle(conn)
    reply = api.get(f"/submissions/{SMALL}")
    assert "set-cookie" in reply.headers and "00-MINE" not in reply.text


def test_new_visitors_and_resets_are_limited(api, monkeypatch):
    monkeypatch.setattr(visitors, "RESETS_PER_DAY", 1)
    api.correct(SMALL, "fein", "1")
    api.ok("ines", "/reset")
    api.correct(SMALL, "fein", "1")
    api.refused(429, "reset the demo too many times", "ines", "/reset")
    monkeypatch.setattr(visitors, "NEW_PER_DAY", 1)
    api.client.cookies.clear()
    assert api.get("/submissions").status_code == 429
