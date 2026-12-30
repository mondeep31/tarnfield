# Tarnfield API

Prepares a broker submission for an underwriter: read, check, apply the rules, investigate, present.

    uv sync
    cp .env.example .env     # then add ANTHROPIC_API_KEY
    uv run --env-file .env python -m tarnfield.prepare samples/TF-20418
    uv run pytest

| Step | Who does it | File |
|---|---|---|
| Sort the files, read each one | Model | `tarnfield/read.py`, `schema.py` |
| Read scanned pages a second time | Code (Tesseract) | `tarnfield/ocr.py` |
| Check every value against the printed words | Code | `tarnfield/verify.py`, `evidence.py` |
| Read the schedule's cells, redo the sums | Code | `tarnfield/schedule.py` |
| Find conflicts, gaps and stale documents | Code | `tarnfield/compare.py` |
| Apply the appetite guide | Code | `tarnfield/rules.py`, `guide.py` |
| Follow leads in the records and the guide | Agent, read-only tools | `tarnfield/investigate.py` |
| Check its quotes and its questions for the broker | Code | `tarnfield/findings.py` |
| Recommend, and draft the broker email | Code | `tarnfield/recommend.py`, `broker_email.py` |

Without Tesseract (`brew install tesseract`) everything still runs, and scanned values wait for a person to check them.

The sample files and appetite rules are invented. Remake the files with `uv run python samples/make_calloway.py`.
