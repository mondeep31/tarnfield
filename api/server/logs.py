"""One JSON object per line. Never pass document contents, messages to brokers or notes."""
import json
import sys
from datetime import UTC, datetime


def log(event: str, **fields: object) -> None:
    print(json.dumps({"at": datetime.now(UTC).isoformat(timespec="milliseconds"), "event": event, **fields}, default=str), file=sys.stdout, flush=True)
