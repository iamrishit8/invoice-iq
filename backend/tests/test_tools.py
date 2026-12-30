import asyncio

import psycopg
import pytest

from app.db import create_pool
from app.tools import run_tool
from tests.conftest import VISITOR

INVOICES = [
    ("a", "Acme Traders", "2026-11-03", "1180.00", "ok"),
    ("b", "ACME TRADERS", "2026-11-30", "0.10", "needs_review"),
    ("c", "Acme Traders", "2026-12-01", "500.00", "ok"),
    ("d", "Zed 100% Cotton", "2026-11-10", "70.00", "ok"),
    ("e", "Acme Traders", None, "9.00", "needs_review"),
]


def seed(database_url: str) -> None:
    with psycopg.connect(database_url) as conn:
        for key, vendor, date, total, status in INVOICES:
            conn.execute(
                "INSERT INTO invoices (file_sha256, vendor, invoice_date, currency, total, status, "
                "source_kind, visitor_id) VALUES (%s, %s, %s, 'INR', %s, %s, 'image', %s)",
                (key * 64, vendor, date, total, status, VISITOR),
            )


def call(settings, name: str, arguments, visitor=VISITOR) -> dict:
    async def run() -> dict:
        async with create_pool(settings.database_readonly_url) as pool:
            return await run_tool(pool, name, arguments, visitor)

    return asyncio.run(run())


def test_spend_is_added_in_sql_for_one_vendor_and_month(settings) -> None:
    seed(settings.database_url)
    result = call(
        settings,
        "sum_spend",
        {"vendor": "acme", "date_from": "2026-11-01", "date_to": "2026-11-30"},
    )

    assert result["totals"] == [
        {
            "currency": "INR",
            "total": "1180.10",
            "invoices": 2,
            "needs_review": 1,
            "missing_total": 0,
        }
    ]
    assert result["matched_vendors"] == ["ACME TRADERS", "Acme Traders"]
    assert result["undated_invoices_not_counted"] == 1


def test_spend_can_be_grouped_and_wildcards_are_plain_text(settings) -> None:
    seed(settings.database_url)
    by_month = call(settings, "sum_spend", {"group_by": "month", "vendor": ""})
    percent = call(settings, "list_invoices", {"vendor": "%"})

    assert [group["group_name"] for group in by_month["groups"]] == ["2026-12", "2026-11", None]
    assert [row["vendor"] for row in percent["invoices"]] == ["Zed 100% Cotton"]


def test_one_invoice_can_be_fetched(settings) -> None:
    seed(settings.database_url)
    rows = call(settings, "list_invoices", {"limit": 1})
    invoice = call(settings, "get_invoice", {"invoice_id": rows["invoices"][0]["id"]})

    assert (rows["total_matching"], invoice["total"], invoice["line_item_count"]) == (
        5,
        "500.00",
        0,
    )


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("sum_spend", {"date_from": "November"}),
        ("sum_spend", {"date_from": "2026-12-01", "date_to": "2026-11-01"}),
        ("sum_spend", {"sql": "DROP TABLE invoices"}),
        ("list_invoices", {"limit": 500}),
        ("get_invoice", {}),
        ("get_invoice", "not an object"),
        ("delete_invoices", {}),
    ],
)
def test_bad_tool_arguments_are_rejected(settings, name, arguments) -> None:
    assert "error" in call(settings, name, arguments)


@pytest.mark.parametrize(
    "statement",
    ["DELETE FROM invoices", "SELECT * FROM llm_calls", "CREATE TABLE x (y int)"],
)
def test_the_tools_database_user_can_only_read_invoices(settings, statement) -> None:
    with psycopg.connect(settings.database_readonly_url, autocommit=True) as conn:
        # Even with the read-only default switched off, the grants still refuse.
        conn.execute("SET default_transaction_read_only = off")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(statement)
