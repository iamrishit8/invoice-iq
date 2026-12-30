"""Who is calling: a visitor, known by a random ID, or the owner, who also has the access code."""

import time
from secrets import compare_digest
from uuid import UUID

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.usage import network_of

HEADER = "X-Access-Code"
VISITOR_HEADER = "X-Visitor-Id"
OPEN_PATHS = {"/health"}  # the host's health check cannot send headers of ours
# This many wrong codes from one address, and it may not try again for a while.
MAX_WRONG_CODES = 5
LOCKOUT_SECONDS = 900
MAX_TRACKED = 10_000  # so that many addresses cannot fill the memory


def client_address(scope: Scope, header: str) -> str:
    """The caller's address as the host's proxy states it, or else the connection's."""
    client = scope.get("client")
    return Headers(scope=scope).get(header) or (client[0] if client else "")


class WrongCodes:
    """Recent wrong guesses per address. Kept in memory, so a restart forgets them."""

    def __init__(self) -> None:
        self._seen: dict[str, list[float]] = {}

    def locked(self, address: str) -> bool:
        return len(self._recent(address)) >= MAX_WRONG_CODES

    def add(self, address: str) -> None:
        recent = [*self._recent(address), time.monotonic()]
        self._seen.pop(address, None)  # so the dict stays ordered by the latest guess
        if len(self._seen) >= MAX_TRACKED:
            del self._seen[next(iter(self._seen))]
        self._seen[address] = recent

    def _recent(self, address: str) -> list[float]:
        oldest = time.monotonic() - LOCKOUT_SECONDS
        return [at for at in self._seen.get(address, []) if at > oldest]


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

    def __init__(self, app: ASGIApp, code: str, ip_header: str) -> None:
        self.app = app
        self.code = code.encode()  # empty means there is no owner mode
        self.ip_header = ip_header
        self.wrong = WrongCodes()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in OPEN_PATHS:
            headers = Headers(scope=scope)
            given = headers.get(HEADER, "").encode()
            owner = bool(given)
            if owner:
                address = network_of(client_address(scope, self.ip_header))
                # Even the right code is refused now, or the guesser would learn it.
                if self.wrong.locked(address):
                    message = "Too many wrong access codes. Try again in 15 minutes."
                    await _refuse(429, message, scope, receive, send)
                    return
                # A wrong code is an error, not a quiet fall back to being a visitor.
                # compare_digest takes the same time however much of a guess is right.
                if not self.code or not compare_digest(given, self.code):
                    self.wrong.add(address)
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
