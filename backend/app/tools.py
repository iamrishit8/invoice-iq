"""The chat tools: typed arguments and one fixed query each.

The model chooses a tool and its arguments. It never writes SQL: the query text here never
changes, and arguments reach Postgres only as parameters.
"""

import datetime as dt
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from psycopg import AsyncConnection, sql
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from pydantic_core import to_jsonable_python

from app.invoices import VISIBLE, read_invoice

MAX_ROWS = 20  # the queries say LIMIT 21: one extra row shows there were more


# Vendor names and descriptions come from uploaded files. Cutting them short saves tokens and
# leaves less room for planted text.
MAX_TEXT = 200


def _shortened(value: Any) -> Any:
    if isinstance(value, str):
        return value[:MAX_TEXT]
    if isinstance(value, list):
        return [_shortened(item) for item in value]
    if isinstance(value, dict):
        return {key: _shortened(item) for key, item in value.items()}
    return value


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def blank_is_missing(cls, value: Any) -> Any:
        """Models often send "" for an argument they mean to leave out."""
        return None if value == "" else value


class Filters(ToolArguments):
    vendor: str | None = Field(None, max_length=200, description="Vendor name or part of it")
    date_from: dt.date | None = Field(None, description="First invoice date, YYYY-MM-DD")
    date_to: dt.date | None = Field(None, description="Last invoice date, YYYY-MM-DD, included")

    @model_validator(mode="after")
    def dates_in_order(self) -> "Filters":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from is after date_to")
        return self


class SumSpend(Filters):
    group_by: Literal["vendor", "month"] | None = None


class ListInvoices(Filters):
    status: Literal["ok", "needs_review", "reviewed"] | None = None
    limit: int = Field(MAX_ROWS, ge=1, le=MAX_ROWS)


class GetInvoice(ToolArguments):
    invoice_id: UUID


# position() rather than LIKE, so that "%" or "_" in a vendor name is an ordinary character.
# Every query below starts from this, so none can count another visitor's invoices.
VENDOR_MATCHES = sql.SQL(
    "{visible} AND (%(vendor)s::text IS NULL "
    "OR position(lower(%(vendor)s::text) IN lower(vendor)) > 0)"
).format(visible=VISIBLE)
MATCHES = sql.SQL(
    "{vendor} AND (%(date_from)s::date IS NULL OR invoice_date >= %(date_from)s) "
    "AND (%(date_to)s::date IS NULL OR invoice_date <= %(date_to)s)"
).format(vendor=VENDOR_MATCHES)


def _fixed(query: str) -> sql.Composed:
    """Puts the shared conditions into a query. Only the constants above are ever inserted."""
    return sql.SQL(query).format(matches=MATCHES, vendor_matches=VENDOR_MATCHES)


TOTALS = _fixed("""
SELECT currency, sum(total) AS total, count(*) AS invoices,
       count(*) FILTER (WHERE status = 'needs_review') AS needs_review,
       count(*) FILTER (WHERE total IS NULL) AS missing_total
FROM invoices WHERE {matches}
GROUP BY currency ORDER BY currency
""")

GROUPS = _fixed("""
SELECT CASE %(group_by)s::text
           WHEN 'vendor' THEN vendor
           ELSE to_char(invoice_date, 'YYYY-MM')
       END AS group_name,
       currency, sum(total) AS total, count(*) AS invoices
FROM invoices WHERE {matches}
GROUP BY 1, 2
ORDER BY CASE WHEN %(group_by)s::text = 'month' THEN to_char(min(invoice_date), 'YYYY-MM') END
             DESC NULLS LAST,
         sum(total) DESC NULLS LAST
LIMIT 21
""")

VENDORS = _fixed("""
SELECT DISTINCT vendor FROM invoices
WHERE {matches} AND vendor IS NOT NULL
ORDER BY vendor LIMIT 21
""")

# A date filter silently drops invoices with no date, so the answer is told how many.
UNDATED = _fixed(
    "SELECT count(*) AS count FROM invoices WHERE {vendor_matches} AND invoice_date IS NULL"
)

ROWS = _fixed("""
SELECT id, vendor, invoice_number, invoice_date, currency, total, status,
       count(*) OVER () AS total_matching
FROM invoices WHERE {matches} AND (%(status)s::text IS NULL OR status = %(status)s)
ORDER BY invoice_date DESC NULLS LAST, created_at DESC
LIMIT %(limit)s
""")


async def _query(conn: AsyncConnection, query: sql.Composed, params: dict) -> list[dict]:
    cursor = conn.cursor(row_factory=dict_row)
    await cursor.execute(query, params)
    return await cursor.fetchall()


async def _matched_vendors(conn: AsyncConnection, params: dict) -> dict:
    """So the answer can say which "Acme" it counted."""
    rows = await _query(conn, VENDORS, params)
    return {
        "matched_vendors": [row["vendor"] for row in rows[:MAX_ROWS]],
        "more_vendors": len(rows) > MAX_ROWS,
    }


async def sum_spend(conn: AsyncConnection, args: SumSpend, visitor_id: UUID | None) -> dict:
    params = args.model_dump() | {"visitor_id": visitor_id}
    result: dict[str, Any] = {"totals": await _query(conn, TOTALS, params)}
    if args.group_by:
        groups = await _query(conn, GROUPS, params)
        result["groups"] = groups[:MAX_ROWS]
        result["more_groups"] = len(groups) > MAX_ROWS
    if args.date_from or args.date_to:
        result["undated_invoices_not_counted"] = (await _query(conn, UNDATED, params))[0]["count"]
    return result | await _matched_vendors(conn, params)


async def list_invoices(conn: AsyncConnection, args: ListInvoices, visitor_id: UUID | None) -> dict:
    params = args.model_dump() | {"visitor_id": visitor_id}
    rows = await _query(conn, ROWS, params)
    matching = rows[0]["total_matching"] if rows else 0
    for row in rows:
        del row["total_matching"]
    return {"invoices": rows, "total_matching": matching} | await _matched_vendors(conn, params)


async def get_one_invoice(conn: AsyncConnection, args: GetInvoice, visitor_id: UUID | None) -> dict:
    invoice = await read_invoice(conn, args.invoice_id, visitor_id)
    if invoice is None:
        return {"error": "There is no invoice with that id."}
    result = invoice.model_dump()
    result["line_item_count"] = len(invoice.line_items)
    result["line_items"] = result["line_items"][:MAX_ROWS]
    return result


@dataclass(frozen=True)
class Tool:
    description: str
    arguments: type[ToolArguments]
    run: Callable[[AsyncConnection, Any, UUID | None], Awaitable[dict]]


TOOLS = {
    "sum_spend": Tool(
        "Total amount spent, per currency. Can be filtered by vendor and invoice date, and "
        "broken down by vendor or by month.",
        SumSpend,
        sum_spend,
    ),
    "list_invoices": Tool(
        "Invoices, newest first, one short row each. Can be filtered by vendor, date and status.",
        ListInvoices,
        list_invoices,
    ),
    "get_invoice": Tool(
        "One invoice in full, with its line items. The id comes from list_invoices.",
        GetInvoice,
        get_one_invoice,
    ),
}


def tool_definitions() -> list[dict]:
    """The tools in the format the chat API expects."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": tool.description,
                "parameters": tool.arguments.model_json_schema(),
            },
        }
        for name, tool in TOOLS.items()
    ]


async def run_tool(
    pool: AsyncConnectionPool, name: str, arguments: Any, visitor_id: UUID | None
) -> dict:
    """Checks the arguments, then runs the tool. A bad request is answered, not raised.

    `pool` must be the read-only one. `visitor_id` comes from the request, never from the model.
    """
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": f"There is no tool called {name[:50]!r}."}
    try:
        args = tool.arguments.model_validate(arguments)
    except ValidationError as error:
        problems = [
            f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in error.errors()
        ]
        return {"error": "Invalid arguments. " + "; ".join(problems)[:300]}
    async with pool.connection() as conn, conn.transaction():
        # Row-level security reads this. It lasts for this transaction only, so the next
        # request to use the pooled connection does not inherit it.
        await conn.execute(
            "SELECT set_config('app.visitor_id', %s, true)", (str(visitor_id or ""),)
        )
        result = await tool.run(conn, args, visitor_id)
    return _shortened(to_jsonable_python(result))
