"""Reading the call log."""

import datetime as dt
from decimal import Decimal
from uuid import UUID

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel


class Call(BaseModel):
    """One attempt. The table holds no prompt or invoice text, so all of it can be shown."""

    id: int
    created_at: dt.datetime
    purpose: str
    model: str
    prompt_version: str
    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None
    cost_usd: Decimal | None
    list_price_usd: Decimal | None
    latency_ms: int
    status: str
    error: str | None


class Quota(BaseModel):
    used: int
    limit: int
    remaining: int


class CallLog(BaseModel):
    calls: list[Call]
    quota: Quota | None  # None when OpenRouter could not be asked


async def list_calls(
    pool: AsyncConnectionPool, limit: int, visitor_id: UUID | None, *, everyone: bool = False
) -> list[Call]:
    """This visitor's calls only, unless `everyone`, which is for the owner."""
    async with pool.connection() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        await cursor.execute(
            "SELECT * FROM llm_calls WHERE %(everyone)s OR visitor_id = %(visitor_id)s::uuid "
            "ORDER BY id DESC LIMIT %(limit)s",
            {"everyone": everyone, "visitor_id": visitor_id, "limit": limit},
        )
        return [Call.model_validate(row) for row in await cursor.fetchall()]
