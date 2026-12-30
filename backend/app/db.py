from dataclasses import asdict, dataclass
from decimal import Decimal
from uuid import UUID

from psycopg_pool import AsyncConnectionPool


def create_pool(database_url: str) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        database_url,
        min_size=1,
        max_size=5,
        open=False,
        # The hosted database sleeps when idle and drops its connections. Without this check the
        # first request afterwards is handed a dead one and fails.
        check=AsyncConnectionPool.check_connection,
    )


@dataclass
class CallRecord:
    """One row of llm_calls: one attempt, successful or not."""

    purpose: str
    model: str
    prompt_version: str
    status: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    cost_usd: Decimal | None = None
    list_price_usd: Decimal | None = None
    error: str | None = None
    visitor_id: UUID | None = None


async def record_call(pool: AsyncConnectionPool, call: CallRecord) -> int:
    values = asdict(call)
    # Column names come from the dataclass above, never from input.
    query = (
        f"INSERT INTO llm_calls ({', '.join(values)}) "
        f"VALUES ({', '.join(['%s'] * len(values))}) RETURNING id"
    )
    async with pool.connection() as conn:
        cursor = await conn.execute(query, list(values.values()))
        return (await cursor.fetchone())[0]
