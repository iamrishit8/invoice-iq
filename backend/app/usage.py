"""How much of the shared quota one visitor, or one network address, may use in a day."""

import hashlib
import hmac
from ipaddress import IPv6Address, ip_address, ip_network
from typing import Literal
from uuid import UUID

from psycopg_pool import AsyncConnectionPool

from app.llm import QuotaExhausted

Kind = Literal["upload", "question"]
# Any fixed number. It only has to differ from other advisory locks in this database.
LOCK = 721_001


def network_of(address: str) -> str:
    """What one caller's limits are counted against."""
    try:
        parsed = ip_address(address)
    except ValueError:
        parsed = None
    # One IPv6 subscriber has a whole /64 to pick addresses from.
    if isinstance(parsed, IPv6Address):
        return str(ip_network(f"{address}/64", strict=False))
    return address


def hash_ip(address: str, secret: str) -> str:
    """An HMAC, so the table alone cannot be turned back into addresses."""
    return hmac.new(secret.encode(), network_of(address).encode(), hashlib.sha256).hexdigest()


async def take(
    pool: AsyncConnectionPool,
    kind: Kind,
    visitor_id: UUID,
    ip_hash: str,
    *,
    visitor_limit: int,
    ip_limit: int,
) -> None:
    """Records one use, or raises if either limit is reached. The quota day starts at 00:00 UTC."""
    async with pool.connection() as conn, conn.transaction():
        # Without this, requests arriving together would all read the same count.
        await conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
        cursor = await conn.execute(
            "SELECT count(*) FILTER (WHERE visitor_id = %(visitor)s), "
            "count(*) FILTER (WHERE ip_hash = %(ip)s) FROM usage_events "
            "WHERE kind = %(kind)s AND created_at >= date_trunc('day', now(), 'UTC') "
            "AND (visitor_id = %(visitor)s OR ip_hash = %(ip)s)",
            {"visitor": visitor_id, "ip": ip_hash, "kind": kind},
        )
        by_visitor, by_ip = await cursor.fetchone()
        if by_visitor >= visitor_limit:
            raise QuotaExhausted(
                f"You have used your {visitor_limit} {kind}s for today. It resets at 05:30 IST. "
                "The samples and the suggested questions still work."
            )
        if by_ip >= ip_limit:
            raise QuotaExhausted(
                f"Your network has used its {ip_limit} {kind}s for today. It resets at 05:30 IST."
            )
        await conn.execute(
            "INSERT INTO usage_events (visitor_id, ip_hash, kind) VALUES (%s, %s, %s)",
            (visitor_id, ip_hash, kind),
        )
