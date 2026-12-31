"""Checks every request before a route sees it: its size, and whether a change comes from our own pages."""
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from intake.limits import MAX_TOTAL_BYTES

from .errors import Refused, reply

MAX_BYTES = 64 * 1024
MAX_UPLOAD_BYTES = MAX_TOTAL_BYTES + 1024 * 1024  # Room for the form around the files
TOO_LONG = "That is too long. Shorten it and try again."
TOO_LARGE = f"These files add up to more than {MAX_TOTAL_BYTES // 1024 // 1024} MB. Send fewer or smaller files."


def from_our_pages(origin: str, public_origin: str) -> bool:
    if public_origin:
        return origin == public_origin
    return urlsplit(origin).scheme == "http" and urlsplit(origin).hostname in ("localhost", "127.0.0.1")


class Guard:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        public_origin = scope["app"].state.settings.public_origin
        # Browsers always say where a change comes from. SameSite cookies already stop other sites; this doesn't depend on them.
        if scope["method"] not in ("GET", "HEAD") and not from_our_pages(headers.get(b"origin", b"").decode("latin-1"), public_origin):
            return await reply(403, "Something went wrong. Reload the page and try again.")(scope, receive, send)
        uploading = scope["method"] == "POST" and scope["path"] == "/api/submissions"
        limit, message = (MAX_UPLOAD_BYTES, TOO_LARGE) if uploading else (MAX_BYTES, TOO_LONG)
        declared = headers.get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > limit:
            return await reply(400, message)(scope, receive, send)
        seen = 0

        async def counted() -> Message:
            nonlocal seen
            part = await receive()
            seen += len(part.get("body", b""))
            if seen > limit:  # A chunked request doesn't declare its length.
                raise Refused(400, message)
            return part

        await self.app(scope, counted, send)
