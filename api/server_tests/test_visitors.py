"""Whose data is whose."""
import pytest
from psycopg.errors import InsufficientPrivilege

from server import accounts, visitors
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


def test_nothing_opens_without_signing_in(api):
    api.client.cookies.clear()
    open_to_all = {("GET", "/api/health"), ("POST", "/api/session")}
    routes = {(m, r.path) for r in api.client.app.routes for m in r.methods - {"HEAD"}}
    assert open_to_all < routes and len(routes) > 12
    for method, path in sorted(routes - open_to_all):
        reply = api.client.request(method, path.format(id=SMALL, name="email.txt", fact="fein", item="roof", ref="U-05"), headers={"X-User": "ines"}, json={} if method in ("POST", "PATCH") else None)
        assert (reply.status_code, reply.json()) == (401, {"error": "Sign in to continue."}), (method, path)
        assert "set-cookie" not in reply.headers


@pytest.mark.parametrize("email, password", [("reader@example.com", "wrong password"), ("nobody@example.com", "a long test password"), ("", ""), ("reader@example.com", "")])
def test_a_wrong_email_and_a_wrong_password_look_the_same(api, email, password):
    api.client.cookies.clear()
    reply = api.sign_in(email, password)
    assert reply.status_code == 401 and "isn't right" in reply.json()["error"] and "set-cookie" not in reply.headers


def test_signing_out_ends_the_session_itself(api):
    old = dict(api.client.cookies)
    api.ok("ines", "/session", method="DELETE")
    api.client.cookies.update(old)
    assert api.get("/submissions").status_code == 401
    assert api.sign_in(" Reader@Example.com ").status_code == 200  # Capitals and spaces don't matter in an address
    assert api.get("/submissions").status_code == 200


def test_a_new_password_replaces_the_old_one_and_ends_sessions(api, admin_url):
    accounts.save(admin_url, "reader@example.com", "another long password")
    assert api.get("/submissions").status_code == 401
    assert api.sign_in().status_code == 401
    assert api.sign_in(password="another long password").status_code == 200
    with pytest.raises(ValueError):
        accounts.save(admin_url, "reader@example.com", "short")


def test_the_app_itself_cannot_make_or_change_accounts(api):
    for query in ("UPDATE accounts SET password_hash = ''", "INSERT INTO accounts (email, password_hash) VALUES ('a@b', '')", "DELETE FROM accounts"):
        with pytest.raises(InsufficientPrivilege), api.pool.connection() as conn:
            conn.execute(query)


def test_guessing_from_one_address_is_stopped(api):
    tried = [api.sign_in(password="wrong password", **{"X-Real-IP": "203.0.113.9"}).status_code for _ in range(31)]
    assert tried == [401] * 30 + [429]
    assert api.sign_in(**{"X-Real-IP": "203.0.113.9"}).status_code == 429
    assert api.sign_in(**{"X-Real-IP": "203.0.113.10"}).status_code == 200


def test_the_token_is_random_hidden_from_scripts_and_not_stored(api, admin_url, capsys):
    cookie = api.sign_in().headers["set-cookie"]
    token = cookie.split("=", 1)[1].split(";")[0]
    assert len(token) == 43 and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert token.encode() not in b"".join(bytes(h) for (h,) in owner_sql(admin_url, "SELECT token_hash FROM visitors WHERE token_hash IS NOT NULL"))
    printed = capsys.readouterr().out
    assert token not in printed and "a long test password" not in printed


def test_the_public_cookie_cannot_be_planted_by_a_neighbouring_site():
    cookie = visitors.cookie(Settings("", None, "https://example.com"), "x")
    assert cookie.startswith("__Host-") and "; Secure" in cookie and "; Path=/" in cookie and "Domain" not in cookie


def test_a_token_chosen_by_someone_else_is_refused(api):
    api.client.cookies.clear()
    assert api.client.get("/api/submissions", headers={"Cookie": "tarnfield=chosen-by-an-attacker"}).status_code == 401
    assert "chosen-by-an-attacker" not in api.client.post("/api/session", json={"email": "reader@example.com", "password": "a long test password"}, headers={"Cookie": "tarnfield=chosen-by-an-attacker"}).headers["set-cookie"]


@pytest.mark.parametrize("origin", [None, "", "null", "https://evil.example", "http://localhost.evil.example", "https://localhost"])
def test_changes_from_other_sites_are_refused(api, origin):
    del api.client.headers["Origin"]
    headers = {"X-User": "marcus"} | ({"Origin": origin} if origin is not None else {})
    for method, path in (("POST", "/session"), ("DELETE", "/session"), ("POST", "/reset"), ("PATCH", f"/submissions/{SMALL}/facts/fein"), ("POST", f"/submissions/{READY}/decisions"), ("POST", "/submissions")):
        reply = api.client.request(method, f"/api{path}", headers=headers)
        assert reply.status_code == 403 and "Reload the page" in reply.json()["error"]


def test_only_the_public_address_counts_once_it_is_set():
    ours = "https://example.com"
    assert from_our_pages(ours, ours)
    assert not any(from_our_pages(o, ours) for o in ("http://example.com", "https://example.com.evil.example", "https://sub.example.com", "http://localhost:3000", ""))


def test_replies_are_never_cached(api):
    for path in ("/submissions", f"/submissions/{SMALL}/files/email.txt", "/submissions/none"):
        assert api.get(path).headers["cache-control"] == "private, no-store"


def test_a_visitor_away_for_a_week_signs_in_again(api, admin_url):
    api.correct(SMALL, "fein", "00-MINE")
    owner_sql(admin_url, "UPDATE visitors SET last_seen_at = now() - interval '8 days'")
    with api.pool.connection() as conn:
        visitors.forget_idle(conn)
    assert api.get(f"/submissions/{SMALL}").status_code == 401
    api.sign_in()
    assert "00-MINE" not in api.get(f"/submissions/{SMALL}").text


def test_new_visitors_and_resets_are_limited(api, monkeypatch):
    monkeypatch.setattr(visitors, "RESETS_PER_DAY", 1)
    api.correct(SMALL, "fein", "1")
    api.ok("ines", "/reset")
    api.correct(SMALL, "fein", "1")
    api.refused(429, "reset the demo too many times", "ines", "/reset")
    monkeypatch.setattr(visitors, "NEW_PER_DAY", 1)
    assert api.sign_in().status_code == 429
