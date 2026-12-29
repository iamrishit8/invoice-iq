"""Saving, reading and correcting invoices."""

import asyncio
import datetime as dt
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


class InvoiceOut(InvoiceFields):
    id: UUID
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


HEADER = tuple(name for name in InvoiceFields.model_fields if name != "line_items")
ITEM = tuple(LineItem.model_fields)


async def process_upload(
    pool: AsyncConnectionPool,
    llm: LLMClient,
    data: bytes,
    *,
    purpose: str = "extract",
    models: list[str] | None = None,
) -> tuple[InvoiceOut, bool]:
    """Returns the invoice and whether it is new. A file seen before costs no LLM call."""
    document = await asyncio.to_thread(ingest, data)
    existing = await _id_for_hash(pool, document.sha256)
    if existing:
        return await get_invoice(pool, existing), False

    result = await extract(llm, document, purpose=purpose, models=models)
    invoice_id, created = await _save(pool, document, result.value)
    async with pool.connection() as conn:
        await conn.execute(
            "UPDATE llm_calls SET invoice_id = %s WHERE id = ANY(%s)", (invoice_id, result.call_ids)
        )
    return await get_invoice(pool, invoice_id), created


async def _id_for_hash(pool: AsyncConnectionPool, sha256: str) -> UUID | None:
    async with pool.connection() as conn:
        cursor = await conn.execute("SELECT id FROM invoices WHERE file_sha256 = %s", (sha256,))
        row = await cursor.fetchone()
        return row[0] if row else None


async def _save(
    pool: AsyncConnectionPool, document: Document, extracted: InvoiceExtraction
) -> tuple[UUID, bool]:
    async with pool.connection() as conn, conn.transaction():
        reasons = review_reasons(extracted)
        if await _is_possible_duplicate(conn, extracted):
            reasons.append("possible_duplicate")
        columns = (*HEADER, "file_sha256", "source_kind", "status", "review_reasons")
        values = [getattr(extracted, name) for name in HEADER]
        values += [document.sha256, document.source_kind]
        values += ["needs_review" if reasons else "ok", reasons]
        query = sql.SQL(
            "INSERT INTO invoices ({}) VALUES ({}) "
            "ON CONFLICT (file_sha256) DO NOTHING RETURNING id"
        ).format(
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() * len(columns)),
        )
        row = await (await conn.execute(query, values)).fetchone()
        if row is None:  # the same file was uploaded twice at once
            cursor = await conn.execute(
                "SELECT id FROM invoices WHERE file_sha256 = %s", (document.sha256,)
            )
            return (await cursor.fetchone())[0], False
        await _insert_items(conn, row[0], extracted.line_items)
        return row[0], True


async def _is_possible_duplicate(
    conn: AsyncConnection, invoice: InvoiceExtraction, excluding: UUID | None = None
) -> bool:
    if not invoice.vendor or not invoice.invoice_number:
        return False
    cursor = await conn.execute(
        "SELECT 1 FROM invoices WHERE lower(vendor) = lower(%s) AND invoice_number = %s "
        "AND id IS DISTINCT FROM %s LIMIT 1",
        (invoice.vendor, invoice.invoice_number, excluding),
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


async def get_invoice(pool: AsyncConnectionPool, invoice_id: UUID) -> InvoiceOut | None:
    async with pool.connection() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        await cursor.execute("SELECT * FROM invoices WHERE id = %s", (invoice_id,))
        row = await cursor.fetchone()
        if row is None:
            return None
        await cursor.execute(
            "SELECT description, quantity, unit_price, amount FROM line_items "
            "WHERE invoice_id = %s ORDER BY position",
            (invoice_id,),
        )
        return InvoiceOut.model_validate(row | {"line_items": await cursor.fetchall()})


async def list_invoices(
    pool: AsyncConnectionPool, status: str | None, limit: int
) -> list[InvoiceSummary]:
    async with pool.connection() as conn:
        cursor = conn.cursor(row_factory=dict_row)
        await cursor.execute(
            "SELECT * FROM invoices WHERE (%(status)s::text IS NULL OR status = %(status)s) "
            "ORDER BY created_at DESC LIMIT %(limit)s",
            {"status": status, "limit": limit},
        )
        return [InvoiceSummary.model_validate(row) for row in await cursor.fetchall()]


async def update_invoice(
    pool: AsyncConnectionPool, invoice_id: UUID, update: InvoiceUpdate
) -> InvoiceOut | None:
    current = await get_invoice(pool, invoice_id)
    if current is None:
        return None
    changes = update.model_dump(exclude_unset=True)
    if changes.get("line_items") is None:  # "line_items": null means "leave them"
        changes.pop("line_items", None)
    merged = InvoiceOut.model_validate(current.model_dump() | changes)

    async with pool.connection() as conn, conn.transaction():
        reasons = review_reasons(merged)
        if await _is_possible_duplicate(conn, merged, excluding=invoice_id):
            reasons.append("possible_duplicate")
        # A person has looked, so the status is "reviewed". Remaining reasons stay visible.
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(name)) for name in HEADER
        )
        query = sql.SQL(
            "UPDATE invoices SET {}, status = 'reviewed', review_reasons = %s WHERE id = %s"
        ).format(assignments)
        await conn.execute(
            query, [*(getattr(merged, name) for name in HEADER), reasons, invoice_id]
        )
        if changes.get("line_items") is not None:
            await conn.execute("DELETE FROM line_items WHERE invoice_id = %s", (invoice_id,))
            await _insert_items(conn, invoice_id, merged.line_items)
    return await get_invoice(pool, invoice_id)
