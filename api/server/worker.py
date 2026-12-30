"""Prepares files from the queue, one at a time. The only process that needs the model key.

Run: python -m server.worker
"""
import asyncio
import signal
import time
import traceback
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool

from tarnfield.contract import Prepared, Step
from tarnfield.read import ReadError

from . import runs, uploads
from .database import check, open_pool
from .files import folder_of
from .logs import log
from .runs import Claim
from .settings import Settings

POLL_SECONDS = 1
HEARTBEAT_SECONDS = 10
SWEEP_SECONDS = 600
TIME_LIMIT_SECONDS = 15 * 60
TECHNICAL_PROBLEM = "A technical problem stopped this file from being prepared. Try again in a few minutes."

Prepare = Callable[[Path, object, Callable[[Step], Awaitable[None]]], Awaitable[Prepared]]


class Replaced(Exception):
    """A reset or another worker has taken over this run."""


async def _keep_alive(pool: ConnectionPool, claim: Claim) -> None:
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        try:
            await asyncio.to_thread(runs.heartbeat, pool, claim)
        except psycopg.Error as e:
            log("heartbeat_missed", run=claim.id, error=type(e).__name__)


async def carry_out(pool: ConnectionPool, claim: Claim, folder: Path, prepare: Prepare, make_client: Callable[[], object]) -> None:
    async def on_step(step: Step) -> None:
        if not await asyncio.to_thread(runs.add_step, pool, claim, step):
            raise Replaced

    log("run_started", run=claim.id, submission=claim.submission, attempt=claim.attempt)
    alive = asyncio.create_task(_keep_alive(pool, claim))
    try:
        async with asyncio.timeout(TIME_LIMIT_SECONDS):
            prepared = await prepare(folder, make_client(), on_step)
        await asyncio.to_thread(runs.succeed, pool, claim, prepared)
    except asyncio.CancelledError:
        runs.put_back(pool, claim)
        raise
    except Replaced:
        log("run_replaced", run=claim.id, attempt=claim.attempt)
    except ReadError as e:
        await asyncio.to_thread(runs.fail, pool, claim, str(e))
    except Exception as e:
        # The message could quote a document, so log only where it happened.
        where = traceback.extract_tb(e.__traceback__)[-1]
        log("run_error", run=claim.id, attempt=claim.attempt, error=type(e).__name__, status=getattr(e, "status_code", None), at_line=f"{Path(where.filename).name}:{where.lineno}")
        if claim.attempt < runs.MAX_ATTEMPTS:
            await asyncio.to_thread(runs.put_back, pool, claim)
        else:
            await asyncio.to_thread(runs.fail, pool, claim, TECHNICAL_PROBLEM)
    finally:
        alive.cancel()


async def work_once(pool: ConnectionPool, settings: Settings, prepare: Prepare, make_client: Callable[[], object]) -> bool:
    """Prepares the next file. False when the queue is empty."""
    await asyncio.to_thread(runs.give_up_on_stale, pool)
    claim = await asyncio.to_thread(runs.claim, pool)
    if claim:
        await carry_out(pool, claim, folder_of(settings, claim.submission, claim.folder), prepare, make_client)
    return bool(claim)


async def work(settings: Settings, prepare: Prepare, make_client: Callable[[], object]) -> None:
    this = asyncio.current_task()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, this.cancel)
    with open_pool(settings.database_url) as pool:
        check(pool)
        swept_at = -SWEEP_SECONDS
        log("worker_started")
        while True:
            try:
                if time.monotonic() - swept_at > SWEEP_SECONDS:
                    swept_at = time.monotonic()
                    await asyncio.to_thread(uploads.sweep, pool, settings.uploads)
                busy = await work_once(pool, settings, prepare, make_client)
            except (psycopg.Error, OSError) as e:
                log("worker_error", error=type(e).__name__)
                busy = False
            if not busy:
                await asyncio.sleep(POLL_SECONDS)


def main() -> None:
    import anthropic

    from tarnfield.prepare import prepare
    with suppress(asyncio.CancelledError, KeyboardInterrupt):
        asyncio.run(work(Settings.from_env(), prepare, anthropic.AsyncAnthropic))


if __name__ == "__main__":
    main()
