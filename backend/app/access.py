"""Who is calling: a visitor, known by a random ID, or the owner, who also has the access code."""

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
    """Plain ASGI middleware, so a request is refused before its body is read.

    Sets `state.owner` and `state.visitor_id`. The ID is None only for an owner who sent none.
    """

    def __init__(self, app: ASGIApp, code: str) -> None:
        self.app = app
        self.code = code.encode()  # empty means there is no owner mode

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in OPEN_PATHS:
            headers = Headers(scope=scope)
            given = headers.get(HEADER, "").encode()
            owner = bool(given)
            # A wrong code is an error, not a quiet fall back to being a visitor.
            # compare_digest takes the same time however much of a guess is right.
            if owner and (not self.code or not compare_digest(given, self.code)):
                await _refuse(401, "Wrong access code.", scope, receive, send)
                return
            sent = headers.get(VISITOR_HEADER)
            visitor = parse_visitor_id(sent) if sent is not None else None
            if visitor is None and (sent is not None or not owner):
                await _refuse(400, f"Send a UUID in {VISITOR_HEADER}.", scope, receive, send)
                return
            state = scope.setdefault("state", {})
            state["owner"] = owner
            state["visitor_id"] = visitor
        await self.app(scope, receive, send)


async def _refuse(status: int, detail: str, scope: Scope, receive: Receive, send: Send) -> None:
    await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)
