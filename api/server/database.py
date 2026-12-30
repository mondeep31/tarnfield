from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .logs import log

MIGRATIONS = Path(__file__).parent / "migrations"
MIGRATE_LOCK, VISITOR_LOCK, CAP_LOCK, UPLOAD_LOCK = 7001, 7002, 7003, 7004  # Any fixed numbers, one for each job


class Connection(psycopg.Connection):
    """Remembers the newest record entry of each submission it changed, so `saving` can log it."""
    newest: dict[tuple[int, str], tuple[int, str]]


def open_pool(url: str) -> ConnectionPool:
    options = "-c timezone=UTC -c lock_timeout=5s -c statement_timeout=15s -c idle_in_transaction_session_timeout=30s"
    pool = ConnectionPool(url, connection_class=Connection, min_size=1, max_size=10, timeout=10, open=False, check=ConnectionPool.check_connection,
                          kwargs={"row_factory": dict_row, "options": options})
    pool.open(wait=True, timeout=30)
    return pool


def check(pool: ConnectionPool) -> None:
    """Stops a process that would run on the wrong tables, or with the power to rewrite the record."""
    with pool.connection() as conn:
        if not conn.execute("SELECT to_regclass('schema_migrations') AS found").fetchone()["found"]:
            raise RuntimeError("The database is empty. Run python -m server.migrate first.")
        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
        if missing := {f.name for f in MIGRATIONS.glob("*.sql")} - done:
            raise RuntimeError(f"The database is missing {', '.join(sorted(missing))}. Run python -m server.migrate first.")
        if conn.execute("SELECT pg_has_role(relowner, 'USAGE') AS owns FROM pg_class WHERE oid = 'record'::regclass").fetchone()["owns"]:
            raise RuntimeError("DATABASE_URL signs in as the owner of the record. Use the restricted role.")


@contextmanager
def saving(pool: ConnectionPool) -> Iterator[Connection]:
    """One transaction. Once it's saved, the newest hash of each record it added to goes to the log.

    The chain alone can't show that its last entries were deleted. A hash kept outside the database can.
    """
    with pool.connection() as conn:
        conn.newest = {}
        yield conn
        newest = conn.newest
    for (workspace, submission), (seq, digest) in newest.items():
        log("record_head", workspace=workspace, submission=submission, seq=seq, hash=digest)
