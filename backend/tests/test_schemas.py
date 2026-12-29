from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas import InvoiceExtraction, strict_json_schema


def test_amounts_become_exact_decimals() -> None:
    parsed = InvoiceExtraction.model_validate_json(
        '{"vendor": "Acme", "currency": "₹", "subtotal": 0.1, "tax": 0.2, "total": "1,23,456.50"}'
    )

    assert parsed.subtotal + parsed.tax == Decimal("0.30")
    assert parsed.total == Decimal("123456.50")
    assert parsed.currency == "INR"


def test_empty_reply_is_rejected() -> None:
    with pytest.raises(ValidationError):
        InvoiceExtraction.model_validate_json("{}")


def test_strict_schema_requires_every_field() -> None:
    schema = strict_json_schema(InvoiceExtraction)

    assert set(schema["required"]) == set(InvoiceExtraction.model_fields)
    assert schema["additionalProperties"] is False
    assert schema["$defs"]["LineItem"]["required"] == [
        "description",
        "quantity",
        "unit_price",
        "amount",
    ]
    assert "description" in schema["$defs"]["LineItem"]["properties"]
