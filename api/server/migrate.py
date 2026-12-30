"""Prepares the database: tables, triggers, and the restricted role the running app signs in with.

Run: ADMIN_DATABASE_URL=... DATABASE_URL=... python -m server.migrate
The first address owns the tables. The second is the app's own: its role is created here, with the password in the address.
"""
import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from .database import MIGRATE_LOCK, MIGRATIONS
from .logs import log

GRANTS = Path(__file__).parent / "grants.sql"


def migrate(admin_url: str, app_url: str) -> None:
    app = conninfo_to_dict(app_url)
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATE_LOCK,))  # A second process waits instead of racing.
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {name for (name,) in conn.execute("SELECT name FROM schema_migrations")}
        for file in sorted(MIGRATIONS.glob("*.sql")):
            if file.name in done:
                continue
            with conn.transaction():
                conn.execute(file.read_text())
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.name,))
            log("migrated", file=file.name)
        with conn.transaction():
            _grant(conn, app["user"], app.get("password"))


def _grant(conn: psycopg.Connection, role: str, password: str | None) -> None:
    # Roles belong to the whole server, so two databases being set up at once must take turns.
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATE_LOCK,))
    name = sql.Identifier(role)
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
        conn.execute(sql.SQL("CREATE ROLE {}").format(name))
    conn.execute(sql.SQL("ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}").format(name, sql.Literal(password)))
    for statement in GRANTS.read_text().split(";"):
        if statement.strip():
            conn.execute(sql.SQL(statement.replace("app_role", "{role}")).format(role=name))


if __name__ == "__main__":
    migrate(os.environ["ADMIN_DATABASE_URL"], os.environ["DATABASE_URL"])
