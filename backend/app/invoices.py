"""Saving, reading and correcting invoices."""

import asyncio
import datetime as dt
from collections.abc import Awaitable, Callable
from uuid import UUID

from psycopg import AsyncConnection, sql
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict

from app.checks import review_reasons
from app.extract import extract
from app.ingest import Document, ingest
from app.llm import LLMClient
from app.schemas import InvoiceExtraction, InvoiceFields, LineItem, Money


class DemoReadOnly(Exception):
    """The demo invoices are shared by everyone, so nobody may change them."""


class InvoiceOut(InvoiceFields):
    id: UUID
    is_demo: bool
    status: str
    review_reasons: list[str]
    source_kind: str
    created_at: dt.datetime


class InvoiceSummary(BaseModel):
    id: UUID
    vendor: str | None
    invoice_number: str | None
    invoice_date: dt.date | None
    currency: str | None
    total: Money
    status: str
    review_reasons: list[str]
    is_demo: bool


class InvoiceUpdate(BaseModel):
    """A person's corrections. Only the fields that are sent are changed."""

    model_config = ConfigDict(extra="forbid")

    vendor: str | None = None
    invoice_number: str | None = None
    invoice_date: dt.date | None = None
    currency: str | None = None
    subtotal: Money = None
    tax: Money = None
    other_charges: Money = None
    total: Money = None
    line_items: list[LineItem] | None = None


# Who may see a row: its uploader, and everyone for the demo invoices. A row with no visitor
# that is not a demo (saved before visitors existed) matches nobody. Every query on invoices
# must include this.
VISIBLE = sql.SQL("(is_demo OR visitor_id = %(visitor_id)s::uuid)")

HEADER = tuple(name for name in InvoiceFields.model_fields if name != "line_items")
ITEM = tuple(LineItem.model_fields)


async def process_upload(
    pool: AsyncConnectionPool,
    llm: LLMClient,
    data: bytes,
    visitor_id: UUID,
    *,
    purpose: str = "extract",
    models: list[str] | None = None,
    before_model_call: Callable[[], Awaitable[None]] | None = None,
) -> tuple[InvoiceOut, bool]:
    """Returns the invoice and whether it is new. A file this visitor has seen costs no call.

    `before_model_call` runs only if a model is about to be asked, and raises to stop it.
    """
    document = await asyncio.to_thread(ingest, data)
    async with pool.connection() as conn:
        existing = await _id_for_hash(conn, document.sha256, visitor_id)
    if existing:
        return await get_invoice(pool, existing, visitor_id), False

    if before_model_call:
        await before_model_call()
    result = await extract(llm, document, purpose=purpose, models=models, visitor_id=visitor_id)
    invoice_id, created = await _save(pool, document, result.value, visitor_id)
    async with pool.connection() as conn:
        await conn.execute(
            "UPDATE llm_calls SET invoice_id = %s WHERE id = ANY(%s)", (invoice_id, result.call_ids)
        )
    return await get_invoice(pool, invoice_id, visitor_id), created


async def _id_for_hash(conn: AsyncConnection, sha256: str, visitor_id: UUID) -> UUID | None:
    query = sql.SQL(
        "SELECT id FROM invoices WHERE file_sha256 = %(sha256)s AND {} "
        "ORDER BY is_demo DESC LIMIT 1"
    ).format(VISIBLE)
    cursor = await conn.execute(query, {"sha256": sha256, "visitor_id": visitor_id})
    row = await cursor.fetchone()
    return row[0] if row else None


async def _save(
    pool: AsyncConnectionPool, document: Document, extracted: InvoiceExtraction, visitor_id: UUID
) -> tuple[UUID, bool]:
    async with pool.connection() as conn, conn.transaction():
        reasons = review_reasons(extracted)
        if await _is_possible_duplicate(conn, extracted, visitor_id):
            reasons.append("possible_duplicate")
        columns = (*HEADER, "file_sha256", "source_kind", "status", "review_reasons", "visitor_id")
        values = [getattr(extracted, name) for name in HEADER]
        values += [document.sha256, document.source_kind]
        values += ["needs_review" if reasons else "ok", reasons, visitor_id]
        query = sql.SQL(
            "INSERT INTO invoices ({}) VALUES ({}) "
            "ON CONFLICT (visitor_id, file_sha256) DO NOTHING RETURNING id"
        ).format(
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() * len(columns)),
        )
        row = await (await conn.execute(query, values)).fetchone()
        if row is None:  # the same file was uploaded twice at once
            return await _id_for_hash(conn, document.sha256, visitor_id), False
        await _insert_items(conn, row[0], extracted.line_items)
        return row[0], True


async def _is_possible_duplicate(
    conn: AsyncConnection,
    invoice: InvoiceExtraction,
    visitor_id: UUID | None,
    excluding: UUID | None = None,
) -> bool:
    if not invoice.vendor or not invoice.invoice_number:
        return False
    query = sql.SQL(
        "SELECT 1 FROM invoices WHERE lower(vendor) = lower(%(vendor)s) "
        "AND invoice_number = %(number)s AND id IS DISTINCT FROM %(excluding)s AND {} LIMIT 1"
    ).format(VISIBLE)
    cursor = await conn.execute(
        query,
        {
            "vendor": invoice.vendor,
            "number": invoice.invoice_number,
            "excluding": excluding,
            "visitor_id": visitor_id,
        },
    )
    return await cursor.fetchone() is not None


async def _insert_items(conn: AsyncConnection, invoice_id: UUID, items: list[LineItem]) -> None:
    async with conn.cursor() as cursor:
        await cursor.executemany(
            "INSERT INTO line_items (invoice_id, position, description, quantity, unit_price, "
            "amount) VALUES (%s, %s, %s, %s, %s, %s)",
            [
                (invoice_id, position, *(getattr(item, name) for name in ITEM))
                for position, item in enumerate(items, start=1)
            ],
        )


async def read_invoice(
    conn: AsyncConnection, invoice_id: UUID, visitor_id: UUID | None
) -> InvoiceOut | None:
    """None both for an invoice that does not exist and for one this visitor may not see."""
    cursor = conn.cursor(row_factory=dict_row)
    query = sql.SQL("SELECT * FROM invoices WHERE id = %(id)s AND {}").format(VISIBLE)
    await cursor.execute(query, {"id": invoice_id, "visitor_id": visitor_id})
    row = await cursor.fetchone()
    if row is None:
        return None
    # Safe to read by invoice alone: the invoice passed the check above.
    await cursor.execute(
        "SELECT description, quantity, unit_price, amount FROM line_items "
        "WHERE invoice_id = %s ORDER BY position",
        (invoice_id,),
    )
    return InvoiceOut.model_validate(row | {"line_items": await cursor.fetchall()})


async def get_invoice(
    pool: AsyncConnectionPool, invoice_id: UUID, visitor_id: UUID | None
) -> InvoiceOut | None:
    async with pool.connection() as conn:
        return await read_invoice(conn, invoice_id, visitor_id)


async def list_invoices(
    pool: AsyncConnectionPool, visitor_id: UUID | None, status: str | None, limit: int
) -> list[InvoiceSummary]:
    async with pool.connection() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        query = sql.SQL(
            "SELECT * FROM invoices WHERE {} "
            "AND (%(status)s::text IS NULL OR status = %(status)s) "
            "ORDER BY is_demo, created_at DESC LIMIT %(limit)s"
        ).format(VISIBLE)
        await cursor.execute(query, {"visitor_id": visitor_id, "status": status, "limit": limit})
        return [InvoiceSummary.model_validate(row) for row in await cursor.fetchall()]


async def update_invoice(
    pool: AsyncConnectionPool, invoice_id: UUID, update: InvoiceUpdate, visitor_id: UUID | None
) -> InvoiceOut | None:
    current = await get_invoice(pool, invoice_id, visitor_id)
    if current is None:
        return None
    if current.is_demo:
        raise DemoReadOnly("Sample invoices can't be changed.")
    changes = update.model_dump(exclude_unset=True)
    if changes.get("line_items") is None:  # "line_items": null means "leave them"
        changes.pop("line_items", None)
    merged = InvoiceOut.model_validate(current.model_dump() | changes)

    async with pool.connection() as conn, conn.transaction():
        reasons = review_reasons(merged)
        if await _is_possible_duplicate(conn, merged, visitor_id, excluding=invoice_id):
            reasons.append("possible_duplicate")
        # A person has looked, so the status is "reviewed". Remaining reasons stay visible.
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(name)) for name in HEADER
        )
        query = sql.SQL(
            "UPDATE invoices SET {}, status = 'reviewed', review_reasons = %s "
            "WHERE id = %s AND visitor_id = %s AND NOT is_demo"
        ).format(assignments)
        cursor = await conn.execute(
            query,
            [*(getattr(merged, name) for name in HEADER), reasons, invoice_id, visitor_id],
        )
        if cursor.rowcount == 0:
            return None
        if changes.get("line_items") is not None:
            await conn.execute("DELETE FROM line_items WHERE invoice_id = %s", (invoice_id,))
            await _insert_items(conn, invoice_id, merged.line_items)
    return await get_invoice(pool, invoice_id, visitor_id)


async def delete_invoice(
    pool: AsyncConnectionPool, invoice_id: UUID, visitor_id: UUID | None
) -> bool:
    """False if there is no such invoice for this visitor. Line items go with it."""
    current = await get_invoice(pool, invoice_id, visitor_id)
    if current is None:
        return False
    if current.is_demo:
        raise DemoReadOnly("Sample invoices can't be deleted.")
    async with pool.connection() as conn:
        cursor = await conn.execute(
            "DELETE FROM invoices WHERE id = %s AND visitor_id = %s AND NOT is_demo",
            (invoice_id, visitor_id),
        )
        return cursor.rowcount == 1
