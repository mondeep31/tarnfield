from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .logs import log

MIGRATIONS = Path(__file__).parent / "migrations"
MIGRATE_LOCK, SEED_LOCK, CAP_LOCK = 7001, 7002, 7003  # Any fixed numbers, one for each job


def open_pool(url: str) -> ConnectionPool:
    options = "-c timezone=UTC -c lock_timeout=5s -c statement_timeout=15s -c idle_in_transaction_session_timeout=30s"
    pool = ConnectionPool(url, min_size=1, max_size=10, timeout=10, open=False, check=ConnectionPool.check_connection,
                          kwargs={"row_factory": dict_row, "options": options})
    pool.open(wait=True, timeout=30)
    return pool


def migrate(url: str) -> None:
    """Applies new files in number order. The lock makes a second process wait instead of racing."""
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATE_LOCK,))
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {name for (name,) in conn.execute("SELECT name FROM schema_migrations")}
        for file in sorted(MIGRATIONS.glob("*.sql")):
            if file.name in done:
                continue
            with conn.transaction():
                conn.execute(file.read_text())
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.name,))
            log("migrated", file=file.name)
