"""The HTTP API described in CONTRACT.md. Run: uvicorn server.app:app --port 8100"""
import json
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.responses import FileResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from tarnfield.contract import RecordEvent, Row, Submission

from . import actions, cases, errors, files, record, runs, seed
from .body_limit import BodyLimit
from .cases import Case
from .database import migrate, open_pool
from .errors import need
from .logs import log
from .people import USERS, User
from .settings import Settings


class Correction(BaseModel):
    value: str = Field("", max_length=500)


class BrokerEmail(BaseModel):
    items: list[Annotated[str, Field(max_length=100)]] = Field([], max_length=100)
    body: str = Field("", max_length=10_000)


class NewDecision(BaseModel):
    action: str = Field("", max_length=20)
    reason: str = Field("", max_length=200)
    note: str = Field("", max_length=2_000)
    to: str | None = Field(None, max_length=100)


def pool_of(request: Request) -> ConnectionPool:
    return request.app.state.pool


def settings_of(request: Request) -> Settings:
    return request.app.state.settings


def user_of(x_user: Annotated[str, Header()] = "") -> User:
    """Only changes need this. A file opened in a browser frame can't send a header."""
    need(x_user in USERS, 400, "Choose who you are working as.")
    return USERS[x_user]


Pool = Annotated[ConnectionPool, Depends(pool_of)]
Config = Annotated[Settings, Depends(settings_of)]
Actor = Annotated[User, Depends(user_of)]


def change(pool: ConnectionPool, id: str, act: Callable[[psycopg.Connection, Case], None]) -> Submission:
    """One transaction: lock the submission, check the rules, save, add to the record, and return the result."""
    with pool.connection() as conn:
        case = cases.lock(conn, id)
        act(conn, case)
        return cases.to_submission(conn, cases.load(conn, id, case.workspace))


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings or Settings.from_env()
        migrate(app.state.settings.database_url)
        app.state.pool = open_pool(app.state.settings.database_url)
        seed.start(app.state.pool, app.state.settings)
        yield
        app.state.pool.close()

    app = FastAPI(title="Tarnfield submissions", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    errors.install(app)
    app.add_middleware(BodyLimit)

    @app.middleware("http")
    async def log_request(request: Request, call_next: Callable) -> Response:
        started = time.monotonic()
        response = await call_next(request)
        route = request.scope.get("route")  # The pattern, not the address: file names can hold a client's name.
        log("request", method=request.method, route=getattr(route, "path", "none"), status=response.status_code, ms=round((time.monotonic() - started) * 1000))
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    add_reading_routes(app)
    add_changing_routes(app)
    return app


def add_reading_routes(app: FastAPI) -> None:
    @app.get("/api/health")
    def health(pool: Pool) -> dict:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
        return {"ok": True}

    @app.get("/api/submissions")
    def queue(pool: Pool) -> list[Row]:
        with pool.connection() as conn:
            return [cases.to_row(c) for c in cases.load_all(conn)]

    @app.get("/api/submissions/{id}")
    def submission(id: str, pool: Pool) -> Submission:
        with pool.connection() as conn:
            return cases.to_submission(conn, cases.load(conn, id))

    @app.get("/api/submissions/{id}/record")
    def events(id: str, pool: Pool, response: Response) -> list[RecordEvent]:
        with pool.connection() as conn:
            chain = record.events(conn, cases.load(conn, id).workspace, id)
        broken = record.first_break(chain)
        if broken is not None:
            log("record_broken", submission=id, seq=broken)
        response.headers["X-Record-Intact"] = "true" if broken is None else "false"
        return chain

    @app.get("/api/submissions/{id}/files/{name}")
    def file(id: str, name: str, pool: Pool, settings: Config) -> FileResponse:
        with pool.connection() as conn:
            allowed = cases.load(conn, id).files
        return FileResponse(files.find(settings.samples, id, allowed, name), filename=name, content_disposition_type="inline")

    @app.get("/api/submissions/{id}/sheets/{name}")
    def sheets(id: str, name: str, pool: Pool, settings: Config) -> dict:
        with pool.connection() as conn:
            allowed = cases.load(conn, id).files
        return files.sheets(files.find(settings.samples, id, allowed, name))

    @app.get("/api/references/{ref}")
    def reference(ref: str) -> dict:
        return files.reference(ref)

    @app.get("/api/accuracy")
    def accuracy(settings: Config) -> Response:
        path = settings.seed / "accuracy.json"
        need(path.is_file(), 404, "Accuracy has not been measured yet.")
        return Response(json.dumps(json.loads(path.read_text())), media_type="application/json")


def add_changing_routes(app: FastAPI) -> None:
    @app.patch("/api/submissions/{id}/facts/{fact}")
    def correct(id: str, fact: str, body: Correction, user: Actor, pool: Pool) -> Submission:
        return change(pool, id, lambda conn, case: actions.correct(conn, case, fact, body.value, user))

    @app.post("/api/submissions/{id}/broker-email")
    def broker_email(id: str, body: BrokerEmail, user: Actor, pool: Pool) -> Submission:
        return change(pool, id, lambda conn, case: actions.send_email(conn, case, body.items, body.body, user))

    @app.post("/api/submissions/{id}/ready")
    def ready(id: str, user: Actor, pool: Pool) -> Submission:
        return change(pool, id, lambda conn, case: actions.mark_ready(conn, case, user))

    @app.post("/api/submissions/{id}/items/{item}/acknowledge")
    def acknowledge(id: str, item: str, user: Actor, pool: Pool) -> Submission:
        return change(pool, id, lambda conn, case: actions.acknowledge(conn, case, item, user))

    @app.post("/api/submissions/{id}/decisions")
    def decide(id: str, body: NewDecision, user: Actor, pool: Pool) -> Submission:
        return change(pool, id, lambda conn, case: actions.decide(conn, case, body.action, body.reason, body.note, body.to, user))

    @app.post("/api/submissions/{id}/runs")
    def prepare_again(id: str, user: Actor, pool: Pool, settings: Config) -> Submission:
        return change(pool, id, lambda conn, case: runs.request(conn, case, user, settings.runs_per_day))

    @app.post("/api/reset")
    def reset(user: Actor, pool: Pool, settings: Config) -> dict:
        seed.reset(pool, settings)
        return {"ok": True}


app = create_app()
