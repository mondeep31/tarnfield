"""The HTTP API. Run: uvicorn server.app:app --port 8100"""
import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.responses import FileResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile

from intake.limits import MAX_FILES
from tarnfield.contract import RecordEvent, Row, Submission

from . import accounts, actions, cases, errors, files, record, runs, uploads, visitors
from .cases import Case
from .database import Connection, check, open_pool, saving
from .errors import need
from .guard import Guard
from .logs import log
from .people import USERS, User
from .settings import Settings


class Correction(BaseModel):
    value: str = Field("", max_length=500)


class SignIn(BaseModel):
    email: str = Field("", max_length=accounts.MAX_LENGTH)
    password: str = Field("", max_length=accounts.MAX_LENGTH)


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


def visitor_of(request: Request) -> int:
    """Whose workspace this is. Only signing in makes one."""
    token = request.cookies.get(visitors.cookie_name(settings_of(request)))
    with pool_of(request).connection() as conn:
        visitor = visitors.find(conn, token) if token else None
    need(visitor is not None, 401, "Sign in to continue.")
    return visitor


Pool = Annotated[ConnectionPool, Depends(pool_of)]
Config = Annotated[Settings, Depends(settings_of)]
Actor = Annotated[User, Depends(user_of)]
Visitor = Annotated[int, Depends(visitor_of)]

UPLOADS_AT_ONCE, WAITING_UPLOADS = 1, 4  # Opening files takes memory, so one submission at a time
UPLOAD_SECONDS = 120


def change(pool: ConnectionPool, visitor: int, id: str, act: Callable[[Connection, Case], None]) -> Submission:
    """One transaction: lock the submission, check the rules, save, add to the record, and return the result."""
    with saving(pool) as conn:
        case = cases.lock(conn, cases.workspace_of(conn, visitor), id)
        act(conn, case)
        return cases.to_submission(conn, cases.load(conn, case.workspace, id))


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings or Settings.from_env()
        app.state.opening = asyncio.Semaphore(UPLOADS_AT_ONCE)
        app.state.uploads_waiting = 0
        app.state.doorman = visitors.Doorman()
        with open_pool(app.state.settings.database_url) as app.state.pool:
            check(app.state.pool)
            yield

    app = FastAPI(title="Tarnfield submissions", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    errors.install(app)
    app.add_middleware(Guard)

    @app.middleware("http")
    async def log_request(request: Request, call_next: Callable) -> Response:
        started = time.monotonic()
        response = await call_next(request)
        route = request.scope.get("route")  # The pattern, not the address: file names can hold a client's name.
        log("request", method=request.method, route=getattr(route, "path", "none"), status=response.status_code, ms=round((time.monotonic() - started) * 1000))
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "private, no-store"  # Otherwise a cache in front could keep one visitor's PDF for another.
        return response

    add_session_routes(app)
    add_reading_routes(app)
    add_changing_routes(app)
    return app


def check_upload_allowance(pool: ConnectionPool, settings: Settings, visitor: int, user: User) -> None:
    with pool.connection() as conn:
        uploads.check_allowance(conn, settings, visitor, user)


def find_file(pool: ConnectionPool, visitor: int, settings: Settings, id: str, name: str) -> Path:
    with pool.connection() as conn:
        case = cases.load(conn, cases.workspace_of(conn, visitor), id)
    return files.find(files.folder_of(settings, id, case.folder), case.files, name)


def add_session_routes(app: FastAPI) -> None:
    @app.get("/api/session")
    def signed_in(visitor: Visitor) -> dict:
        return {"ok": True}

    @app.post("/api/session")
    def sign_in(body: SignIn, request: Request, response: Response, pool: Pool, settings: Config) -> dict:
        if address := request.headers.get("X-Real-IP"):  # Set by nginx, which overwrites anything the browser sent
            request.app.state.doorman.admit(address)
        with pool.connection() as conn:
            account = accounts.check(conn, body.email, body.password)
        need(account is not None, 401, "That email or password isn't right. Check both and try again.")
        _, token = visitors.welcome(pool, settings, account)
        response.headers["Set-Cookie"] = visitors.cookie(settings, token)
        return {"ok": True}

    @app.delete("/api/session")
    def sign_out(visitor: Visitor, pool: Pool) -> dict:
        visitors.leave(pool, visitor)
        return {"ok": True}


def add_reading_routes(app: FastAPI) -> None:
    @app.get("/api/health")
    def health(pool: Pool) -> dict:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
        return {"ok": True}

    @app.get("/api/submissions")
    def queue(pool: Pool, visitor: Visitor) -> list[Row]:
        with pool.connection() as conn:
            return [cases.to_row(c) for c in cases.load_all(conn, cases.workspace_of(conn, visitor))]

    @app.get("/api/submissions/{id}")
    def submission(id: str, pool: Pool, visitor: Visitor) -> Submission:
        with pool.connection() as conn:
            return cases.to_submission(conn, cases.load(conn, cases.workspace_of(conn, visitor), id))

    @app.get("/api/submissions/{id}/record")
    def events(id: str, pool: Pool, visitor: Visitor, response: Response) -> list[RecordEvent]:
        with pool.connection() as conn:
            chain = record.events(conn, cases.load(conn, cases.workspace_of(conn, visitor), id).workspace, id)
        broken = record.first_break(chain)
        if broken is not None:
            log("record_broken", submission=id, seq=broken)
        response.headers["X-Record-Intact"] = "true" if broken is None else "false"
        return chain

    @app.get("/api/submissions/{id}/files/{name}")
    def file(id: str, name: str, pool: Pool, visitor: Visitor, settings: Config) -> FileResponse:
        path = find_file(pool, visitor, settings, id, name)
        kind = "attachment" if path.suffix == ".xlsx" else "inline"
        return FileResponse(path, filename=name, media_type=files.TYPES[path.suffix.lower()], content_disposition_type=kind, headers=files.SANDBOX)

    @app.get("/api/submissions/{id}/sheets/{name}")
    def sheets(id: str, name: str, pool: Pool, visitor: Visitor, settings: Config) -> dict:
        return files.sheets(find_file(pool, visitor, settings, id, name))

    @app.get("/api/references/{ref}")
    def reference(ref: str, visitor: Visitor) -> dict:
        return files.reference(ref)

    @app.get("/api/accuracy")
    def accuracy(settings: Config, visitor: Visitor) -> Response:
        path = settings.seed / "accuracy.json"
        need(path.is_file(), 404, "There are no accuracy results yet.")
        return Response(json.dumps(json.loads(path.read_text())), media_type="application/json")


async def receive(request: Request, user: User, visitor: int, save: Callable[[list], Submission]) -> Submission:
    """Takes files in, a few people at a time, and hands them to `save`."""
    state = request.app.state
    need(state.uploads_waiting < WAITING_UPLOADS, 429, "Other people are sending files right now. Try again in a minute.")
    state.uploads_waiting += 1
    try:
        await asyncio.to_thread(check_upload_allowance, state.pool, state.settings, visitor, user)  # Before reading the files
        async with asyncio.timeout(UPLOAD_SECONDS):
            form = await request.form(max_files=100, max_fields=10)
        try:
            sent = [(f.filename, f.file) for f in form.getlist("files") if isinstance(f, UploadFile)]
            need(1 <= len(sent) <= MAX_FILES, 400, f"Send between 1 and {MAX_FILES} files.")
            async with state.opening:
                return await asyncio.to_thread(save, sent)
        finally:
            await form.close()
    except TimeoutError:
        raise errors.Refused(400, "Sending the files took too long. Try again.") from None
    finally:
        state.uploads_waiting -= 1


def check_may_reply(pool: ConnectionPool, visitor: int, id: str, user: User) -> None:
    with pool.connection() as conn:
        actions.may_add_reply(cases.load(conn, cases.workspace_of(conn, visitor), id), user)


def add_changing_routes(app: FastAPI) -> None:
    @app.post("/api/submissions", status_code=201)
    async def send_files(request: Request, user: Actor, visitor: Visitor, pool: Pool, settings: Config, reply_to: Annotated[str | None, Query(max_length=40)] = None) -> Submission:
        """A new submission, or a broker's reply to one. One address, because this is the only one that takes more than a little data."""
        if reply_to is None:
            return await receive(request, user, visitor, lambda sent: uploads.add(pool, settings, visitor, user, sent))
        await asyncio.to_thread(check_may_reply, pool, visitor, reply_to, user)  # Before reading the files
        return await receive(request, user, visitor, lambda sent: uploads.add_reply(pool, settings, visitor, user, reply_to, sent))

    @app.patch("/api/submissions/{id}/facts/{fact}")
    def correct(id: str, fact: str, body: Correction, user: Actor, visitor: Visitor, pool: Pool) -> Submission:
        return change(pool, visitor, id, lambda conn, case: actions.correct(conn, case, fact, body.value, user))

    @app.post("/api/submissions/{id}/broker-email")
    def broker_email(id: str, body: BrokerEmail, user: Actor, visitor: Visitor, pool: Pool) -> Submission:
        return change(pool, visitor, id, lambda conn, case: actions.send_email(conn, case, body.items, body.body, user))

    @app.post("/api/submissions/{id}/ready")
    def ready(id: str, user: Actor, visitor: Visitor, pool: Pool) -> Submission:
        return change(pool, visitor, id, lambda conn, case: actions.mark_ready(conn, case, user))

    @app.post("/api/submissions/{id}/items/{item}/acknowledge")
    def acknowledge(id: str, item: str, user: Actor, visitor: Visitor, pool: Pool) -> Submission:
        return change(pool, visitor, id, lambda conn, case: actions.acknowledge(conn, case, item, user))

    @app.post("/api/submissions/{id}/decisions")
    def decide(id: str, body: NewDecision, user: Actor, visitor: Visitor, pool: Pool) -> Submission:
        return change(pool, visitor, id, lambda conn, case: actions.decide(conn, case, body.action, body.reason, body.note, body.to, user))

    @app.post("/api/submissions/{id}/runs")
    def prepare_again(id: str, user: Actor, visitor: Visitor, pool: Pool, settings: Config) -> Submission:
        return change(pool, visitor, id, lambda conn, case: runs.request(conn, case, user, visitor, settings))

    @app.post("/api/reset")
    def reset(user: Actor, visitor: Visitor, pool: Pool, settings: Config) -> dict:
        visitors.reset(pool, settings, visitor)
        return {"ok": True}


app = create_app()
