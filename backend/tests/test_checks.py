from app.checks import review_reasons
from app.schemas import InvoiceExtraction


def invoice(total: str, **changes) -> InvoiceExtraction:
    fields = dict(
        vendor="Acme",
        invoice_number="A-1",
        invoice_date="2026-11-03",
        currency="INR",
        subtotal="1000.00",
        tax="180.00",
        total=total,
        line_items=[{"description": "Paper", "amount": "1000.00"}],
    )
    return InvoiceExtraction.model_validate(fields | changes)


def test_total_off_by_one_rupee_passes() -> None:
    assert review_reasons(invoice("1181.00")) == []
    assert review_reasons(invoice("1179.00")) == []


def test_total_off_by_more_is_flagged() -> None:
    assert review_reasons(invoice("1181.01")) == ["total_mismatch"]


def test_other_charges_count_towards_the_total() -> None:
    assert review_reasons(invoice("1230.00", other_charges="50")) == []


def test_missing_fields_are_flagged_and_not_guessed() -> None:
    reasons = review_reasons(invoice("1180", invoice_number=None, tax=None))

    assert reasons == ["missing_invoice_number", "missing_tax"]
