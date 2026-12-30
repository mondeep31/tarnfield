import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

API_FOLDER = Path(__file__).parent.parent
SAMPLES = API_FOLDER / "samples"
SEED = API_FOLDER / "seed"


@dataclass(frozen=True)
class Settings:
    database_url: str  # The restricted role. See migrate.py
    uploads: Path
    public_origin: str = ""  # Such as https://example.com. Empty means local use: plain HTTP on this machine only
    runs_per_day: int = 40
    runs_per_visitor: int = 8
    uploads_per_day: int = 60
    uploads_per_visitor: int = 8
    upload_space_mb: int = 2_000
    samples: Path = SAMPLES
    seed: Path = SEED

    @classmethod
    def from_env(cls) -> "Settings":
        numbers = ("runs_per_day", "runs_per_visitor", "uploads_per_day", "uploads_per_visitor", "upload_space_mb")
        return cls(database_url=os.environ["DATABASE_URL"], uploads=Path(os.environ.get("UPLOADS") or Path(tempfile.gettempdir()) / "tarnfield-uploads"),
                   public_origin=os.environ.get("PUBLIC_ORIGIN", "").rstrip("/"), **{n: int(os.environ[n.upper()]) for n in numbers if os.environ.get(n.upper())})
