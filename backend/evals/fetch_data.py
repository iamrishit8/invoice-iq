"""Downloads the tuning and test invoices and builds the digital PDFs. No LLM calls.

Usage, from backend/: uv run python -m evals.fetch_data

Sources, both CC BY 4.0:
  https://huggingface.co/datasets/Divya52/indian-gst-invoices
  https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices
The dataset versions are pinned, so every run produces the same 40 invoices.
"""

import json
import random
from pathlib import Path

import httpx

from evals.make_pdf import make_pdf

ROOT = Path(__file__).resolve().parents[2] / "data"
LABELS = ROOT / "labels"
DOWNLOADS = ROOT / "downloads"
HUB = "https://huggingface.co/datasets"
SYNTHETIC = f"{HUB}/Divya52/indian-gst-invoices/resolve/fece40b9a96ac3949934fc05c714853a5283d730"
REAL_VERSION = "f839f1440dbc4ac688d93730a81c1d4d27494c78"
REAL = f"{HUB}/rajdeepsingh67/indian-pharmacy-invoices/resolve/{REAL_VERSION}"
SEED = 20261229


def to_label(source: dict) -> dict:
    """The synthetic dataset's label, in our schema."""
    totals = source["totals"]
    tax = sum(totals.get(key) or 0 for key in ("cgst", "sgst", "igst"))
    return {
        "vendor": source["supplier"]["name"],
        "invoice_number": source["invoice_number"],
        "invoice_date": source["invoice_date"],
        "currency": "INR",
        "subtotal": totals["taxable_value"],
        "tax": round(tax, 2),
        "other_charges": totals.get("round_off"),
        "total": totals["grand_total"],
        "line_items": [
            {
                "description": item["description"],
                "quantity": item["quantity"],
                "unit_price": item["rate"],
                "amount": item["taxable_value"],
            }
            for item in source["line_items"]
        ],
    }


def _download(http: httpx.Client, url: str, path: Path) -> None:
    if path.exists():
        return
    response = http.get(url)
    response.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)


def _jsonl(http: httpx.Client, url: str) -> list[dict]:
    path = DOWNLOADS / "index" / url.rsplit("/", 1)[-1]
    _download(http, url, path)
    return [json.loads(line) for line in path.read_text().splitlines()]


def main() -> None:
    rng = random.Random(SEED)
    manifest = []
    with httpx.Client(follow_redirects=True, timeout=60) as http:
        rows = _jsonl(http, f"{SYNTHETIC}/synthetic/metadata.jsonl")
        # Tuning and test come from different splits of the dataset.
        for set_name, split, count in (("tune", "val", 3), ("test", "test", 10)):
            pool = [row for row in rows if row["split"] == split]
            scans = rng.sample([r for r in pool if r["level"] != "clean"], count)
            for number, row in enumerate(scans, start=1):
                name = f"{set_name}-scan-{number:02}"
                file = f"{name}{Path(row['file_name']).suffix}"
                _download(http, f"{SYNTHETIC}/synthetic/{row['file_name']}", DOWNLOADS / file)
                _write_label(name, to_label(json.loads(row["label"])))
                manifest.append(_entry(name, set_name, "scan", file, row["file_name"]))

            others = [r for r in pool if r not in scans]
            for number, row in enumerate(rng.sample(others, count), start=1):
                name = f"{set_name}-pdf-{number:02}"
                label = to_label(json.loads(row["label"]))
                (DOWNLOADS / f"{name}.pdf").write_bytes(
                    make_pdf(json.loads(row["label"]), layout=number % 3)
                )
                _write_label(name, label)
                manifest.append(_entry(name, set_name, "pdf", f"{name}.pdf", row["file_name"]))

        # Real invoices: their labels are written by hand, so none are generated here.
        for set_name, part, count in (("tune", "dev", 4), ("test", "blind", 10)):
            bills = rng.sample(_jsonl(http, f"{REAL}/{part}.jsonl"), count)
            for number, bill in enumerate(bills, start=1):
                name = f"{set_name}-real-{number:02}"
                _download(http, f"{REAL}/{bill['image']}", DOWNLOADS / f"{name}.jpg")
                manifest.append(_entry(name, set_name, "real", f"{name}.jpg", bill["image"]))

    (LABELS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{len(manifest)} invoices ready in {DOWNLOADS}")


def _entry(name: str, set_name: str, kind: str, file: str, source: str) -> dict:
    return {"id": name, "set": set_name, "type": kind, "file": file, "source": source}


def _write_label(name: str, label: dict) -> None:
    LABELS.mkdir(parents=True, exist_ok=True)
    (LABELS / f"{name}.json").write_text(json.dumps(label, indent=2) + "\n")


if __name__ == "__main__":
    main()
