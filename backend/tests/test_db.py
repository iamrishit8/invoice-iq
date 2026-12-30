import asyncio

import psycopg

from app.db import create_pool


def test_a_connection_the_database_dropped_is_replaced(test_database: str) -> None:
    """A hosted database that goes to sleep closes connections the pool still holds."""

    async def run() -> None:
        async with create_pool(test_database) as pool:
            await pool.wait()
            async with pool.connection() as conn:
                dropped = conn.info.backend_pid
            with psycopg.connect(test_database, autocommit=True) as admin:
                admin.execute("SELECT pg_terminate_backend(%s, 5000)", (dropped,))

            async with pool.connection() as conn:
                cursor = await conn.execute("SELECT 1")
                assert await cursor.fetchone() == (1,)

    asyncio.run(run())
