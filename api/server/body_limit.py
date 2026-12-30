from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .errors import Refused, reply

MAX_BYTES = 64 * 1024
TOO_LONG = "That is too long. Shorten it and try again."


class BodyLimit:
    """Refuses large requests before they are read into memory."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > MAX_BYTES:
            return await reply(400, TOO_LONG)(scope, receive, send)
        seen = 0

        async def counted() -> Message:
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > MAX_BYTES:  # A chunked request doesn't declare its length.
                raise Refused(400, TOO_LONG)
            return message

        await self.app(scope, counted, send)
