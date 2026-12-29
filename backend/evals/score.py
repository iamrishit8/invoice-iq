"""Compares extracted invoices with the correct values (decision D-06). No LLM calls."""

from decimal import Decimal

from app.schemas import InvoiceFields

FIELDS = (
    "vendor",
    "invoice_number",
    "invoice_date",
    "currency",
    "subtotal",
    "tax",
    "other_charges",
    "total",
    "line_items",
)


def _text(value: str | None) -> str:
    """Text ignores case, spaces and punctuation."""
    return "".join(ch for ch in (value or "").lower() if ch.isalnum())


def _comparable(invoice: InvoiceFields, field: str) -> object:
    value = getattr(invoice, field)
    if field in ("vendor", "invoice_number"):
        return _text(value)
    if field == "other_charges":  # not printed and zero mean the same
        return value or Decimal(0)
    if field == "line_items":  # descriptions are not scored
        return [(item.quantity, item.unit_price, item.amount) for item in value]
    return value


def wrong_fields(predicted: InvoiceFields, correct: InvoiceFields) -> list[str]:
    return [f for f in FIELDS if _comparable(predicted, f) != _comparable(correct, f)]
