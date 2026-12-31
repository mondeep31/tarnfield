"""Every error leaves the API as {"error": "sentence for the user"}."""
import logging
import traceback
from pathlib import Path

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from intake.receive import FilesRefused

from .logs import log


class Refused(HTTPException):
    """A request we understood and turned down. The message is shown to the user."""

    def __init__(self, status: int, message: str):
        super().__init__(status, message)


def need(ok: object, status: int, message: str) -> None:
    if not ok:
        raise Refused(status, message)


def reply(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status)


async def on_files_refused(_: Request, error: FilesRefused) -> JSONResponse:
    log("files_refused", files=len(error.files), unexpected=error.unexpected)
    return JSONResponse({"error": error.message, "files": error.files}, 400)


FRAMEWORK_MESSAGES = {404: "We couldn't find this page.", 405: "That can't be done here."}


async def on_http_error(_: Request, error: HTTPException) -> JSONResponse:
    if isinstance(error, Refused):
        return reply(error.status_code, error.detail)
    return reply(error.status_code, FRAMEWORK_MESSAGES.get(error.status_code, "Something went wrong. Reload the page and try again."))


async def on_invalid(_: Request, error: RequestValidationError) -> JSONResponse:
    too_long = any(e["type"] in ("string_too_long", "too_long") for e in error.errors())
    return reply(400, "That is too long. Shorten it and try again." if too_long else "Some details are missing or not filled in correctly.")


async def on_bad_text(_: Request, error: psycopg.DataError) -> JSONResponse:
    return reply(400, "Some of these characters can't be used. Remove any unusual symbols and try again.")


async def on_database_down(_: Request, error: psycopg.OperationalError) -> JSONResponse:
    log("database_error", error=type(error).__name__)
    return reply(503, "This is taking longer than usual. Try again in a moment.")


async def on_crash(_: Request, error: Exception) -> JSONResponse:
    where = traceback.extract_tb(error.__traceback__)[-1]
    log("unexpected_error", error=type(error).__name__, where=f"{Path(where.filename).name}:{where.lineno}")
    return reply(500, "Something went wrong. Try again.")


def _without_details(entry: logging.LogRecord) -> bool:
    """An error's own message can quote a document or a database row, so the server's log gets the type and line from on_crash instead."""
    entry.exc_info = None
    return True


def install(app: FastAPI) -> None:
    logging.getLogger("uvicorn.error").addFilter(_without_details)
    app.add_exception_handler(FilesRefused, on_files_refused)
    app.add_exception_handler(HTTPException, on_http_error)
    app.add_exception_handler(RequestValidationError, on_invalid)
    app.add_exception_handler(psycopg.DataError, on_bad_text)
    app.add_exception_handler(psycopg.OperationalError, on_database_down)
    app.add_exception_handler(Exception, on_crash)
