# Tarnfield API

Prepares a broker submission for an underwriter. So far: read, check, compare.

    uv sync
    cp .env.example .env     # then add ANTHROPIC_API_KEY
    uv run --env-file .env python -m tarnfield.prepare samples/TF-20418
    uv run pytest

| Step | Who does it | File |
|---|---|---|
| Sort the files, read each one | Model | `tarnfield/read.py` |
| Check every quote and cell, redo the sums | Code | `tarnfield/verify.py` |
| Find conflicts, gaps and stale documents | Code | `tarnfield/compare.py` |

The sample files and appetite rules are invented. Remake the files with `uv run python samples/make_calloway.py`.
