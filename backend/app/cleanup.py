"""Deletes what visitors uploaded more than a day ago."""

import asyncio
import logging

from psycopg_pool import AsyncConnectionPool

log = logging.getLogger(__name__)

EVERY_SECONDS = 3600


async def delete_expired(pool: AsyncConnectionPool) -> None:
    async with pool.connection() as conn, conn.transaction():
        # Demo rows stay. So do rows from before visitors existed, which have no visitor.
        await conn.execute(
            "DELETE FROM invoices WHERE NOT is_demo AND visitor_id IS NOT NULL "
            "AND created_at < now() - interval '24 hours'"
        )
        # Only today's usage is ever counted.
        await conn.execute(
            "DELETE FROM usage_events WHERE created_at < now() - interval '48 hours'"
        )


async def delete_expired_hourly(pool: AsyncConnectionPool) -> None:
    while True:
        await asyncio.sleep(EVERY_SECONDS)
        try:
            await delete_expired(pool)
        except Exception as error:  # a lost connection must not end the loop
            log.warning("clean-up failed: %s", type(error).__name__)
