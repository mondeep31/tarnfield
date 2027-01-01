"""Starts a private Postgres, the API on port 8100 and a worker. Ctrl+C stops them and deletes the database and uploads.

Run: python -m server.local
"""
import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from psycopg.conninfo import make_conninfo

from . import accounts
from .migrate import migrate
from .settings import API_FOLDER

LOCAL_ACCOUNT = ("demo@example.com", "tarnfield-local")  # Exists only in the throwaway database on this machine
USUAL_PLACES = ("/opt/homebrew/opt/postgresql@*/bin", "/usr/local/opt/postgresql@*/bin", "/usr/lib/postgresql/*/bin")


def _runs(folder: Path) -> bool:
    try:
        return subprocess.run([folder / "postgres", "--version"], capture_output=True).returncode == 0
    except OSError:
        return False


def _postgres_folder() -> Path:
    if given := os.environ.get("PG_BIN"):
        return Path(given)
    found = [Path(p).resolve().parent for p in [shutil.which("initdb")] if p]
    found += [folder for place in USUAL_PLACES for folder in sorted(Path("/").glob(place[1:]), reverse=True)]
    for folder in found:
        if _runs(folder):  # A Homebrew upgrade can leave an install that no longer starts.
            return folder
    raise SystemExit("No working Postgres was found. Install one, for example with: brew install postgresql@18\nOr set PG_BIN to the folder that holds initdb and postgres.")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def private_postgres() -> Iterator[str]:
    """A throwaway server, reachable only from this machine. Gives its address."""
    programs, port = _postgres_folder(), _free_port()
    with tempfile.TemporaryDirectory(prefix="tarnfield-", ignore_cleanup_errors=True) as temporary:
        data = f"{temporary}/data"
        subprocess.run([programs / "initdb", "-D", data, "-U", "tarnfield", "-A", "trust", "-E", "UTF8", "--locale=C"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([programs / "pg_ctl", "-D", data, "-w", "-l", f"{temporary}/log", "-o", f"-p {port} -c listen_addresses=127.0.0.1 -c unix_socket_directories='' -c fsync=off", "start"],
                       check=True, stdout=subprocess.DEVNULL)
        try:
            yield f"postgresql://tarnfield@127.0.0.1:{port}/postgres"
        finally:
            subprocess.run([programs / "pg_ctl", "-D", data, "-m", "immediate", "stop"], check=False, stdout=subprocess.DEVNULL)


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=8100)
    port = options.parse_args().port
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())
    with private_postgres() as url, tempfile.TemporaryDirectory(prefix="tarnfield-uploads-") as uploads:
        app_url = make_conninfo(url, user="tarnfield_app", password="local")
        migrate(url, app_url)
        accounts.save(url, *LOCAL_ACCOUNT)
        env = {**os.environ, "DATABASE_URL": app_url, "UPLOADS": uploads}
        env.pop("PUBLIC_ORIGIN", None)  # Local use: plain HTTP
        without_key = {k: v for k, v in env.items() if k != "ANTHROPIC_API_KEY"}
        parts = [
            subprocess.Popen([sys.executable, "-m", "uvicorn", "server.app:app", "--port", str(port), "--no-access-log"], env=without_key, cwd=API_FOLDER),
            subprocess.Popen([sys.executable, "-m", "server.worker"], env=env, cwd=API_FOLDER),
        ]
        print(f"API: http://127.0.0.1:{port}/api/submissions\nDatabase: {app_url}\nSign in with {LOCAL_ACCOUNT[0]} and {LOCAL_ACCOUNT[1]}", flush=True)
        try:
            while all(p.poll() is None for p in parts):
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            for p in parts:
                p.terminate()
            for p in parts:
                p.wait()


if __name__ == "__main__":
    main()
