# API server

Everything below is run from `api/`.

## Run it all locally

    uv run --env-file .env python -m server.local

This starts a private Postgres in a temporary folder, the API on http://127.0.0.1:8100 and one worker. Ctrl+C stops all three and deletes the database. Leave out `--env-file .env` to work without a model key: everything works except preparing a file. It needs the Postgres programs (`initdb`, `pg_ctl`); set `PG_BIN` if they are somewhere unusual.

    curl -s localhost:8100/api/submissions
    curl -s -X POST localhost:8100/api/submissions/TF-20418/ready -H 'X-User: ines'

## Run the parts separately

    DATABASE_URL=postgresql://... uvicorn server.app:app --port 8100
    DATABASE_URL=postgresql://... ANTHROPIC_API_KEY=... python -m server.worker
    DATABASE_URL=postgresql://... python -m server.record     # check every record chain

| Variable | Used by | Default |
|---|---|---|
| `DATABASE_URL` | both | required |
| `RUNS_PER_DAY` | API | 40 |
| `ANTHROPIC_API_KEY` | worker only | |

Both processes apply migrations at start, one at a time. The first API start loads `samples/` and `seed/`. Later changes to those folders show up after a reset.

## Tests

    uv run pytest server_tests

They start their own Postgres. Set `TEST_DATABASE_URL` to use an existing server instead; each test creates and drops its own database there.

## How it works

| File | Does |
|---|---|
| `app.py` | Routes and error format |
| `actions.py` | What people can do, and the rules that stop them |
| `cases.py` | Loads a submission and works out what to show |
| `limits.py` | Who may quote, given the value and any corrections |
| `runs.py`, `worker.py` | The queue of files to prepare, and the process that empties it |
| `record.py` | The hash-chained record |
| `seed.py` | The starting state and reset |

**Changes.** Each change locks the submission's row, checks the rules, saves and adds to the record in one transaction. When two people decide at once, the second sees the first decision and is refused.

**Record.** Each event's hash is `sha256(prev + body)`, where `body` is compact JSON of `seq, at, actor, kind, text, detail` in that order, and the first `prev` is 64 zeros. Triggers refuse UPDATE, DELETE and TRUNCATE. `GET .../record` checks the chain and answers in the `X-Record-Intact` header, `true` or `false`. A chain shows that something was edited. It can't show that the newest events were cut off, and a database owner can remove triggers.

**Reset.** A reset opens a new workspace and shows that one. Earlier workspaces and their records stay in the database, because deleting them would break the promise the record makes. A reset with nothing to undo does nothing.

**Runs.** The worker claims a run with `FOR UPDATE SKIP LOCKED` and sends a heartbeat every 10 seconds. A run with no heartbeat for a minute is tried once more, then marked failed. The daily cap counts attempts in UTC days, across workspaces, so a reset doesn't refill it. Preparing again keeps people's corrections and clears accepted items, because the underwriter accepted the earlier version.

**Corrections and limits.** A correction can raise the authority a file needs and never lower it. Limits use the higher of the prepared and corrected value, and correcting a fact that a referral or decline rule depends on means a senior underwriter has to quote. To lower the value, prepare the file again from new documents.

**Waiting files.** A sample without a saved result has status `preparing`, run state `queued` and no steps. Nothing runs until someone asks for it.
