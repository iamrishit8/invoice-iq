"""Who is calling: the access code, and the visitor ID that decides which rows they see."""

from secrets import compare_digest
from uuid import UUID

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

HEADER = "X-Access-Code"
VISITOR_HEADER = "X-Visitor-Id"
OPEN_PATHS = {"/health"}  # the host's health check cannot send headers of ours


def parse_visitor_id(value: str) -> UUID | None:
    """The all-zero UUID is refused: it is reserved for the demo invoices."""
    try:
        visitor = UUID(value)
    except ValueError:
        return None
    return visitor if visitor.int else None


class IdentifyCaller:
    """Plain ASGI middleware, so a request is refused before its body is read."""

    def __init__(self, app: ASGIApp, code: str) -> None:
        self.app = app
        self.code = code.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in OPEN_PATHS:
            headers = Headers(scope=scope)
            given = headers.get(HEADER, "").encode()
            # compare_digest takes the same time however much of a guess is right.
            if not self.code or not compare_digest(given, self.code):
                await _refuse(401, "Wrong access code.", scope, receive, send)
                return
            visitor = parse_visitor_id(headers.get(VISITOR_HEADER, ""))
            if visitor is None:
                await _refuse(400, f"Send a UUID in {VISITOR_HEADER}.", scope, receive, send)
                return
            scope.setdefault("state", {})["visitor_id"] = visitor
        await self.app(scope, receive, send)


async def _refuse(status: int, detail: str, scope: Scope, receive: Receive, send: Send) -> None:
    await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)
