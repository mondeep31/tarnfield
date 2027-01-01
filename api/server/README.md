# API server

Everything below is run from `api/`.

## Run it all locally

    uv run --env-file .env python -m server.local

This starts a private Postgres in a temporary folder, the API on http://127.0.0.1:8100 and one worker. Ctrl+C stops all three and deletes the database and uploads. Leave out `--env-file .env` to work without a model key: everything works except preparing a file. It needs the Postgres programs (`initdb`, `pg_ctl`); set `PG_BIN` if they are somewhere unusual.

Each sign-in gets its own copy of the samples, kept apart by a cookie. The local database has one account, `demo@example.com` with the password `tarnfield-local`. With curl, keep the cookie in a file and say which site a change comes from:

    curl -s -c jar localhost:8100/api/session -H 'Origin: http://localhost:3000' --json '{"email": "demo@example.com", "password": "tarnfield-local"}'
    curl -s -c jar -b jar localhost:8100/api/submissions
    curl -s -c jar -b jar localhost:8100/api/submissions/TF-20418/ready -X POST -H 'X-User: ines' -H 'Origin: http://localhost:3000'

## Run the parts separately

    ADMIN_DATABASE_URL=postgresql://owner... DATABASE_URL=postgresql://app... python -m server.migrate
    ADMIN_DATABASE_URL=postgresql://owner... python -m server.accounts someone@example.com
    DATABASE_URL=postgresql://app... uvicorn server.app:app --port 8100
    DATABASE_URL=postgresql://app... ANTHROPIC_API_KEY=... python -m server.worker
    DATABASE_URL=postgresql://app... python -m server.record --log saved-output.log

| Variable | Used by | Default |
|---|---|---|
| `ADMIN_DATABASE_URL` | `migrate` only | required. Owns the tables |
| `DATABASE_URL` | all | required. The app's restricted role, which `migrate` creates |
| `PUBLIC_ORIGIN` | API | empty, for local use over plain HTTP. In production, such as `https://example.com` |
| `UPLOADS` | API, worker | a folder in the system's temporary folder. Both need the same one |
| `RUNS_PER_DAY`, `RUNS_PER_VISITOR` | API | 40, 8 |
| `UPLOADS_PER_DAY`, `UPLOADS_PER_VISITOR` | API | 60, 8 |
| `UPLOAD_SPACE_MB` | API | 2000 |
| `ANTHROPIC_API_KEY` | worker only | |

Changes to `samples/` and `seed/` show up for new visitors, and for others after a reset.

## Tests

    uv run pytest server_tests intake_tests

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
| `seed.py` | The starting state of a workspace |
| `accounts.py` | Who may sign in, and the command that adds them |
| `visitors.py` | Sessions, one workspace for each, and reset |
| `uploads.py`, `../intake/` | Submissions people send, and the checks on their files |
| `guard.py` | Request size, and where a change comes from |
| `migrate.py`, `grants.sql` | Tables, and what the app's role may do |

**Changes.** Each change locks the submission's row, checks the rules, saves and adds to the record in one transaction. When two people decide at once, the second sees the first decision and is refused.

**Visitors.** The session cookie holds a random token; the database has only its hash. Every query names the visitor's workspace, so someone else's submission is a 404 like any other missing one. Tokens are only made by signing in, so an unknown one is refused. `X-User` picks the persona inside the workspace and is not security.

**Record.** Each event's hash is `sha256(prev + body)`, where `body` is compact JSON of `seq, at, actor, kind, text, detail` in that order, and the first `prev` is 64 zeros.
- *Prevented:* the app's database role can add events and has no permission to change or delete them. It doesn't own the table, so it can't switch off the triggers, which refuse UPDATE, DELETE and TRUNCATE for the owner too. The API and worker refuse to start with an owner's address.
- *Detected:* an edited or missing event breaks the chain. `GET .../record` checks it and answers in the `X-Record-Intact` header. Events cut off the end leave a chain that still holds, so the newest hash of every change is also written to the log, and `server.record --log` compares the two.
- *Neither:* someone who controls both the database owner and every copy of the log. Keep a copy of the log on another machine.

**Reset.** A reset opens a new workspace for that visitor. Earlier ones keep their records, because a record that can be deleted proves nothing. A reset with nothing to undo does nothing.

**Deleting uploads.** After a visitor has been away for 7 days their session ends, and the worker deletes their files, the steps, and everything the pipeline read from them. It does the same soon after a reset. The record stays whole: it keeps file names, hashes, what people did, and what they typed, including corrections and messages to the broker.

**Uploaded files.** `intake/` treats every file as hostile. The API only copies bytes. A separate process with no secrets in its environment opens them, limited to 25 seconds, 1 GB of memory (on Linux) and 60 MB of output. The type comes from the content, and a name that claims another type is refused. PDFs are rebuilt page by page and spreadsheets are rewritten as values, so scripts, attached files and formulas don't reach the pipeline or another reader. Originals are not kept, only their SHA-256. A formula with no saved result is refused by name, because reading it as blank would hide a gap. Links to other computers that load content are refused; ordinary links are dropped. There is no virus scanner.

**Runs.** The worker claims a run with `FOR UPDATE SKIP LOCKED` and sends a heartbeat every 10 seconds. A run with no heartbeat for a minute is tried once more, then marked failed. So is one that hits an unexpected error, such as the model service being unavailable. The daily caps, for each visitor and for everyone, count attempts in UTC days across workspaces, so a reset doesn't refill them. If preparing again fails, the earlier result stays in use. Preparing again keeps people's corrections and clears accepted items, because the underwriter accepted the earlier version.

**Broker replies.** `POST /api/submissions?reply_to=ID` adds files to a submission and prepares it again. Only an assistant can, and only before a decision or referral. The files get the same checks as an upload, except that a short message doesn't have to mention insurance. The submission's files are copied to a new folder, so the samples never change. The result from before the reply is kept beside the new one, and `tarnfield/changes.py` compares them.

**Corrections and limits.** A correction can raise the authority a file needs and never lower it. Limits use the higher of the prepared and corrected value, and correcting a fact that a referral or decline rule depends on means a senior underwriter has to quote. To lower the value, prepare the file again from new documents.

**Files not prepared yet.** A sample without a saved result has status `preparing` and run state `none`. Nothing runs until someone asks for it.
