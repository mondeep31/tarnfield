"""Takes uploaded files as far as a clean folder on disk. Runs in the API, so it copies bytes and never opens a file."""
import json
import os
import shutil
import signal
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import mkdtemp
from typing import BinaryIO

from pydantic import BaseModel, TypeAdapter

from . import limits
from .names import clean
from .problems import TOO_MUCH

CODE = Path(__file__).parent.parent
CHUNK = 64 * 1024
WORK_PREFIX = "work-"


class Kept(BaseModel):
    name: str
    inside: str  # The email it was attached to
    saved_as: str
    sha256: str  # Of the original, which is not kept
    done: str  # What was converted and what was left out


@dataclass(frozen=True)
class Received:
    folder: Path
    files: list[Kept]
    bytes: int


class FilesRefused(Exception):
    def __init__(self, message: str, files: list[dict[str, str]], unexpected: list[str] = []):
        super().__init__(message)
        self.message, self.files = message, files
        self.unexpected = unexpected  # Types of errors nobody planned for. For the log


@contextmanager
def received(uploads: Path, files: list[tuple[str | None, BinaryIO]], reply: bool = False) -> Iterator[Received]:
    """Gives a folder of checked files. The caller moves it somewhere permanent; whatever is left is deleted."""
    uploads.mkdir(parents=True, exist_ok=True)
    work = Path(mkdtemp(prefix=WORK_PREFIX, dir=uploads))
    try:
        names = [clean(name) for name, _ in files]
        _copy_in(work / "in", names, [f for _, f in files])
        (work / "names.json").write_text(json.dumps(names))
        _convert(work, names, reply)
        result = json.loads((work / "result.json").read_text())
        if problems := result["problems"]:
            raise FilesRefused("Nothing was saved, because some files can't be used." if len(names) > 1 else problems[0]["problem"], problems, result["unexpected"])
        kept = TypeAdapter(list[Kept]).validate_python(result["kept"])
        yield Received(work / "out", kept, sum(p.stat().st_size for p in (work / "out").iterdir()))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _copy_in(inbox: Path, names: list[str], files: list[BinaryIO]) -> None:
    inbox.mkdir()
    total, problems = 0, []
    for number, (name, file) in enumerate(zip(names, files), 1):
        size = 0
        with (inbox / str(number)).open("xb") as copy:
            while size <= limits.MAX_FILE_BYTES and (chunk := file.read(CHUNK)):
                copy.write(chunk)
                size += len(chunk)
        total += size
        if size > limits.MAX_FILE_BYTES:
            problems.append({"name": name, "problem": f"This file is over {limits.MAX_FILE_BYTES // limits.MB} MB."})
    if problems:
        raise FilesRefused("Nothing was saved, because some files are too large.", problems)
    if total > limits.MAX_TOTAL_BYTES:
        raise FilesRefused(f"These files add up to more than {limits.MAX_TOTAL_BYTES // limits.MB} MB. Send fewer or smaller files.", [])


def _convert(work: Path, names: list[str], reply: bool) -> None:
    environment = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "TMPDIR": str(work), "HOME": str(work)}  # No secrets
    child = subprocess.Popen([sys.executable, "-m", "intake.child", str(work), *(["--reply"] if reply else [])], cwd=CODE, env=environment, start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        code = child.wait(limits.CHILD_SECONDS + 5)
    except subprocess.TimeoutExpired:
        code = None
    finally:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(child.pid, signal.SIGKILL)
        child.wait()
    if code != 0:
        raise FilesRefused("These files are too large or complicated to open. Try sending fewer at a time.", [{"name": n, "problem": TOO_MUCH} for n in names])
