"""Draws the made-up invoices used by the demo, into data/samples/. No LLM calls.

Usage, from backend/: uv run python -m evals.make_samples
Every business, number and GSTIN here is invented.
"""

from decimal import Decimal
from pathlib import Path

from evals.make_pdf import make_pdf

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"
NOT_REAL = "SAMPLE-NOT-A-GSTIN"
BUYER = {"name": "Demo Buyer Stores (made up)", "gstin": None}


def invoice(
    supplier: str, number: str, date: str, items: list[tuple], *, overcharge: str = "0"
) -> dict:
    """`items` are (description, quantity, rate). `overcharge` makes the printed total wrong."""
    lines = []
    for description, quantity, rate in items:
        lines.append(
            {
                "description": description,
                "hsn_sac": "0000",
                "quantity": quantity,
                "rate": float(rate),
                "gst_rate": 18,
                "taxable_value": float(quantity * Decimal(rate)),
            }
        )
    taxable = sum(quantity * Decimal(rate) for _, quantity, rate in items)
    half = (taxable * Decimal("0.09")).quantize(Decimal("0.01"))
    exact = taxable + 2 * half
    total = exact.quantize(Decimal(1))
    return {
        "supplier": {"name": supplier, "address": "Made-up address, Surat", "gstin": NOT_REAL},
        "buyer": BUYER,
        "invoice_number": number,
        "invoice_date": date,
        "place_of_supply": "Gujarat",
        "line_items": lines,
        "totals": {
            "taxable_value": float(taxable),
            "cgst": float(half),
            "sgst": float(half),
            "round_off": float(total - exact),
            "grand_total": float(total + Decimal(overcharge)),
        },
    }


INVOICES = [
    invoice(
        "Sample Paper Mart",
        "SPM-101",
        "2026-10-06",
        [("A4 paper ream", 20, "245.00"), ("Box files", 12, "85.50")],
    ),
    invoice(
        "Demo Electricals",
        "DE-2291",
        "2026-11-14",
        [("LED tube light", 15, "180.00"), ("Extension board", 4, "420.00")],
    ),
    invoice(
        "Sample Paper Mart",
        "SPM-118",
        "2026-11-28",
        [("A4 paper ream", 30, "245.00"), ("Stapler", 6, "110.00")],
    ),
    invoice(
        "Example Cleaning Supplies",
        "ECS/77",
        "2026-12-09",
        [("Floor cleaner 5 L", 8, "310.00"), ("Mop set", 5, "265.00")],
    ),
    # The printed total is too high by Rs. 250, so the app should flag it for review.
    invoice(
        "Demo Electricals",
        "DE-2410",
        "2026-12-18",
        [("Ceiling fan", 3, "1650.00")],
        overcharge="250",
    ),
]


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    for number, data in enumerate(INVOICES, start=1):
        (SAMPLES / f"sample-{number:02}.pdf").write_bytes(make_pdf(data, layout=number % 3))
    print(f"{len(INVOICES)} sample invoices written to {SAMPLES}")


if __name__ == "__main__":
    main()
