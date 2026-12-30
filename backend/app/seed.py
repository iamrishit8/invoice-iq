"""Loads the demo invoices: made-up samples whose extraction was saved once. No LLM calls."""

import json
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg import sql

from app.checks import review_reasons
from app.invoices import HEADER, ITEM
from app.schemas import InvoiceExtraction

DEMO_DIR = Path(__file__).resolve().parent / "demo"
# Demo rows are filed under an ID no browser can send. A null would collide with a row saved
# before visitors existed, if somebody had uploaded a sample then.
DEMO_VISITOR = UUID(int=0)


def seed_demo(conn: psycopg.Connection) -> None:
    """Adds the demo invoices that are missing. Safe to run on every start."""
    for path in sorted(DEMO_DIR.glob("*.json")):
        entry = json.loads(path.read_text())
        invoice = InvoiceExtraction.model_validate(entry["invoice"])
        reasons = review_reasons(invoice)
        columns = (
            *HEADER,
            "file_sha256",
            "source_kind",
            "status",
            "review_reasons",
            "visitor_id",
            "is_demo",
        )
        values = [getattr(invoice, name) for name in HEADER]
        values += [entry["sha256"], "pdf_text", "needs_review" if reasons else "ok", reasons]
        values += [DEMO_VISITOR, True]
        query = sql.SQL(
            "INSERT INTO invoices ({}) VALUES ({}) "
            "ON CONFLICT (visitor_id, file_sha256) DO NOTHING RETURNING id"
        ).format(
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() * len(columns)),
        )
        row = conn.execute(query, values).fetchone()
        if row is None:  # already there
            continue
        for position, item in enumerate(invoice.line_items, start=1):
            conn.execute(
                "INSERT INTO line_items (invoice_id, position, description, quantity, "
                "unit_price, amount) VALUES (%s, %s, %s, %s, %s, %s)",
                (row[0], position, *(getattr(item, name) for name in ITEM)),
            )
