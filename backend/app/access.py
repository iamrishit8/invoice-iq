"""The access code that keeps strangers from using up the day's quota."""

from secrets import compare_digest

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

HEADER = "X-Access-Code"
OPEN_PATHS = {"/health"}  # the host's health check cannot send a code


class RequireAccessCode:
    """Plain ASGI middleware, so a request is refused before its body is read."""

    def __init__(self, app: ASGIApp, code: str) -> None:
        self.app = app
        self.code = code.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in OPEN_PATHS:
            given = Headers(scope=scope).get(HEADER, "").encode()
            # compare_digest takes the same time however much of a guess is right.
            if not self.code or not compare_digest(given, self.code):
                response = JSONResponse({"detail": "Wrong access code."}, status_code=401)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
