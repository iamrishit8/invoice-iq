import copy
import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    WithJsonSchema,
    field_validator,
    model_validator,
)


def _clean_number(value: Any) -> Any:
    """Models sometimes send "1,23,456.00" or "Rs. 500" where a number was asked for."""
    if isinstance(value, str):
        text = value.replace(",", "").replace("₹", "").replace("Rs.", "").strip()
        return text or None
    return value


def _number(places: str, limit: str) -> Any:
    """A Decimal that fits its numeric(…) column and appears as a plain number in the schema."""

    def rounded(value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        if not value.is_finite() or abs(value) >= Decimal(limit):
            raise ValueError("number out of range")
        return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)

    return Annotated[
        Decimal | None,
        BeforeValidator(_clean_number),
        WithJsonSchema({"anyOf": [{"type": "number"}, {"type": "null"}]}),
        AfterValidator(rounded),
    ]


Money = _number("0.01", "1e12")
Quantity = _number("0.001", "1e11")
UnitPrice = _number("0.0001", "1e10")


class LineItem(BaseModel):
    description: str | None = None
    quantity: Quantity = None
    unit_price: UnitPrice = None
    amount: Money = None


class InvoiceFields(BaseModel):
    """The fields of an invoice, as extracted or as stored."""

    vendor: str | None = None
    invoice_number: str | None = None
    invoice_date: dt.date | None = None
    currency: str | None = None
    subtotal: Money = None
    tax: Money = None
    other_charges: Money = None
    total: Money = None
    line_items: list[LineItem] = Field(default_factory=list, max_length=200)

    @field_validator("currency")
    @classmethod
    def currency_code(cls, value: str | None) -> str | None:
        if not value:
            return None
        code = value.strip().upper()
        code = "INR" if code in {"₹", "RS", "RS.", "RUPEES"} else code
        return code if len(code) == 3 and code.isalpha() else None


class InvoiceExtraction(InvoiceFields):
    """What the model must return. Field meanings are explained in the extraction prompt."""

    @model_validator(mode="after")
    def reject_empty(self) -> "InvoiceExtraction":
        if self.vendor is None and self.total is None and not self.line_items:
            raise ValueError("reply contains no invoice data")
        return self


def strict_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic's schema, adjusted for strict mode: all keys required, no extra keys."""

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("title", None)
            node.pop("default", None)
            node.pop("maxItems", None)
            node.pop("description", None)
            if node.get("type") == "object":
                node["required"] = list(node.get("properties", {}))
                node["additionalProperties"] = False
            for key, value in node.items():
                # Property names are data, so walk their schemas and not the mapping itself.
                if key in ("properties", "$defs"):
                    for child in value.values():
                        walk(child)
                else:
                    walk(value)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    schema = copy.deepcopy(model.model_json_schema())
    walk(schema)
    return schema
