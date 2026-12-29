"""Checks done in code, because code adds correctly and costs no requests."""

from decimal import Decimal

from app.schemas import InvoiceExtraction

TOLERANCE = Decimal("1.00")
REQUIRED = ("vendor", "invoice_number", "invoice_date", "currency", "subtotal", "tax", "total")


def review_reasons(invoice: InvoiceExtraction) -> list[str]:
    reasons = [f"missing_{name}" for name in REQUIRED if getattr(invoice, name) is None]
    if not invoice.line_items:
        reasons.append("missing_line_items")
    if None not in (invoice.subtotal, invoice.tax, invoice.total):
        expected = invoice.subtotal + invoice.tax + (invoice.other_charges or 0)
        if abs(expected - invoice.total) > TOLERANCE:
            reasons.append("total_mismatch")
    return reasons
