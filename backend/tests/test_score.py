from app.schemas import InvoiceFields
from evals.score import wrong_fields

CORRECT = InvoiceFields(
    vendor="Acme Traders Pvt. Ltd.",
    total="118.00",
    line_items=[{"description": "Paper", "quantity": 1, "unit_price": 100, "amount": 100}],
)


def test_spelling_of_text_and_zero_charges_do_not_count() -> None:
    predicted = CORRECT.model_copy(update={"vendor": "ACME TRADERS PVT LTD", "other_charges": 0})

    assert wrong_fields(predicted, CORRECT) == []


def test_one_paise_or_one_wrong_line_counts() -> None:
    predicted = InvoiceFields.model_validate(
        CORRECT.model_dump() | {"total": "118.01", "line_items": []}
    )

    assert wrong_fields(predicted, CORRECT) == ["total", "line_items"]
