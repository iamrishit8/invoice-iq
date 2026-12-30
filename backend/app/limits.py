"""Limits that protect the day's quota and the server."""

from psycopg_pool import AsyncConnectionPool
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.ingest import MAX_BYTES
from app.llm import LLMClient, QuotaExhausted

# A multipart upload is a little larger than the file inside it.
MAX_BODY_BYTES = MAX_BYTES + 100_000
TOO_LARGE = "The file is larger than 10 MB."


async def check_daily_limit(pool: AsyncConnectionPool, limit: int) -> None:
    """Raises once the app has spent its share of today's requests.

    Only attempts that reached a model are counted: a busy host (429, 503) or a failed
    connection did not use up quota. Accuracy runs are deliberate, so they are not counted.
    The quota day starts at 00:00 UTC.
    """
    async with pool.connection() as conn:
        cursor = await conn.execute(
            "SELECT count(*) FROM llm_calls WHERE purpose IN ('extract', 'chat') "
            "AND status IN ('ok', 'invalid_reply', 'timeout', 'cancelled', 'stream_error') "
            "AND created_at >= date_trunc('day', now(), 'UTC')"
        )
        used = (await cursor.fetchone())[0]
    if used >= limit:
        raise QuotaExhausted(
            f"This app has used its {limit} model requests for today. It resets at 05:30 IST."
        )


async def check_shared_quota(llm: LLMClient, reserve: int) -> None:
    """Raises when the account's requests for today are down to the reserve.

    This also sees requests made outside this app, which the local count cannot. If OpenRouter
    cannot be asked, the local count is the only guard.
    """
    quota = await llm.daily_quota()
    if quota and quota.get("remaining", reserve + 1) <= reserve:
        raise QuotaExhausted(
            "Today's shared free requests are nearly used up. They reset at 05:30 IST. "
            "The samples and the suggested questions still work."
        )


class LimitBodySize:
    """Stops reading a body that is too large.

    A request that announces its size is refused before any of it is read. A chunked one has no
    Content-Length, so the bytes are also counted as they arrive.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        length = Headers(scope=scope).get("content-length", "")
        if length.isdigit() and int(length) > MAX_BODY_BYTES:
            response = JSONResponse({"detail": TOO_LARGE}, status_code=413)
            await response(scope, receive, send)
            return
        read = 0

        async def counted() -> Message:
            nonlocal read
            message = await receive()
            read += len(message.get("body", b""))
            if read > MAX_BODY_BYTES:
                # Raised inside whatever is reading the body, and answered as a normal error.
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)
