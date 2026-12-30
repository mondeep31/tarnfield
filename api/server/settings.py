import os
from dataclasses import dataclass
from pathlib import Path

API_FOLDER = Path(__file__).parent.parent
SAMPLES = API_FOLDER / "samples"
SEED = API_FOLDER / "seed"


@dataclass(frozen=True)
class Settings:
    database_url: str
    runs_per_day: int = 40
    samples: Path = SAMPLES
    seed: Path = SEED

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(database_url=os.environ["DATABASE_URL"], runs_per_day=int(os.environ.get("RUNS_PER_DAY", "40")))
