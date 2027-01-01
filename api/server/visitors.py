"""One session and one workspace for each sign-in. The session decides whose data you see; X-User only picks the persona inside it."""
import secrets
import time
from collections import Counter
from hashlib import sha256
from threading import Lock

import psycopg
from psycopg_pool import ConnectionPool

from . import seed
from .cases import workspace_of
from .database import VISITOR_LOCK
from .errors import need
from .settings import Settings

NEW_PER_DAY = 3_000
ATTEMPTS_PER_ADDRESS = 30  # Sign-ins an hour, right or wrong. Slows guessing, and stops one script using up the whole day's allowance
RESETS_PER_DAY = 50
IDLE_DAYS = 7
COOKIE_DAYS = 30


def cookie_name(settings: Settings) -> str:
    # Browsers accept a __Host- cookie only from this exact host over HTTPS, so another site on the same domain can't plant one.
    return "__Host-tarnfield" if settings.public_origin else "tarnfield"


def cookie(settings: Settings, token: str) -> str:
    secure = "; Secure" if settings.public_origin else ""
    return f"{cookie_name(settings)}={token}; Path=/; Max-Age={COOKIE_DAYS * 86400}; HttpOnly; SameSite=Lax{secure}"


def _hash(token: str) -> bytes:
    return sha256(token.encode()).digest()


def find(conn: psycopg.Connection, token: str) -> int | None:
    row = conn.execute("SELECT id, last_seen_at < now() - interval '1 hour' AS stale FROM visitors WHERE token_hash = %s", (_hash(token),)).fetchone()
    if row and row["stale"]:
        conn.execute("UPDATE visitors SET last_seen_at = now() WHERE id = %s", (row["id"],))
    return row["id"] if row else None


class Doorman:
    """Counts sign-in attempts by network address, in memory only: addresses are never stored."""
    def __init__(self) -> None:
        self.hour, self.seen, self.lock = 0, Counter(), Lock()

    def admit(self, address: str) -> None:
        with self.lock:
            if (hour := int(time.time() // 3600)) != self.hour:
                self.hour, self.seen = hour, Counter()
            self.seen[address] += 1
            need(self.seen[address] <= ATTEMPTS_PER_ADDRESS, 429, "Too many sign-in attempts. Try again in an hour.")


def welcome(pool: ConnectionPool, settings: Settings, account: int) -> tuple[int, str]:
    """A new session and its token. Tokens are only ever made here, never taken from the browser, so nobody can choose another person's."""
    token = secrets.token_urlsafe(32)
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (VISITOR_LOCK,))
        today = conn.execute("SELECT count(*) AS n FROM visitors WHERE created_at >= date_trunc('day', now())").fetchone()["n"]
        need(today < NEW_PER_DAY, 429, "The demo has had too many visitors today. Try again tomorrow.")
        visitor = conn.execute("INSERT INTO visitors (token_hash, account) VALUES (%s, %s) RETURNING id", (_hash(token), account)).fetchone()["id"]
        seed.open_workspace(conn, settings, visitor)
    return visitor, token


def leave(pool: ConnectionPool, visitor: int) -> None:
    with pool.connection() as conn:
        conn.execute("UPDATE visitors SET token_hash = NULL WHERE id = %s", (visitor,))


def reset(pool: ConnectionPool, settings: Settings, visitor: int) -> None:
    """Opens a fresh workspace for this visitor. The old one keeps its record, because a record that can be deleted proves nothing."""
    with pool.connection() as conn:
        conn.execute("SELECT 1 FROM visitors WHERE id = %s FOR UPDATE", (visitor,))
        workspace = workspace_of(conn, visitor)
        now = conn.execute("""
            SELECT (SELECT count(*) FROM record WHERE workspace = w.id) > events_at_start OR EXISTS (SELECT 1 FROM runs WHERE workspace = w.id) AS changed,
                   (SELECT count(*) FROM workspaces WHERE visitor = w.visitor AND opened_at >= date_trunc('day', now())) AS today
            FROM workspaces w WHERE id = %s""", (workspace,)).fetchone()
        if not now["changed"]:
            return
        need(now["today"] <= RESETS_PER_DAY, 429, "You have reset the demo too many times today. Try again tomorrow.")
        conn.execute("UPDATE runs SET state = 'failed', error = 'Stopped by a reset', finished_at = now() WHERE workspace = %s AND state IN ('queued', 'running')", (workspace,))
        seed.open_workspace(conn, settings, visitor)


def forget_idle(conn: psycopg.Connection) -> None:
    """Ends sessions nobody has used for a week. Their files are then deleted by uploads.sweep."""
    conn.execute(f"UPDATE visitors SET token_hash = NULL WHERE token_hash IS NOT NULL AND last_seen_at < now() - interval '{IDLE_DAYS} days'")
