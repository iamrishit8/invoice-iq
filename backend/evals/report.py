"""Builds the accuracy report from saved results. No LLM calls."""

import json
import math
from decimal import Decimal
from pathlib import Path
from statistics import median

from app.schemas import InvoiceFields
from evals.score import FIELDS, wrong_fields


def _load(
    entries: list[dict], results: Path, labels: Path
) -> list[tuple[dict, dict, InvoiceFields | None, InvoiceFields]]:
    """(entry, saved result, extracted, correct) for each invoice that has a result."""
    rows = []
    for entry in entries:
        path = results / f"{entry['id']}.json"
        if not path.exists():
            continue
        result = json.loads(path.read_text())
        correct = InvoiceFields.model_validate_json((labels / f"{entry['id']}.json").read_text())
        got = result["invoice"]
        predicted = None if got is None else InvoiceFields.model_validate(got)
        rows.append((entry, result, predicted, correct))
    return rows


def _wrong(predicted: InvoiceFields | None, correct: InvoiceFields) -> list[str]:
    return list(FIELDS) if predicted is None else wrong_fields(predicted, correct)


def _share(right: int, total: int) -> str:
    return f"{right}/{total} ({100 * right / total:.1f}%)"


def _percentile(values: list[int], percent: int) -> int:
    """Nearest rank: always a latency that was really measured."""
    return sorted(values)[math.ceil(len(values) * percent / 100) - 1]


def _dollars(results: list[dict], key: str) -> str:
    values = [r[key] for r in results]
    if None in values:
        return "unknown (not reported for every invoice)"
    total = sum(map(Decimal, values))
    return f"${total:.6f} in all, ${total / len(values):.6f} an invoice"


def build_report(
    entries: list[dict], results: Path, labels: Path, prompt_version: str, model: str
) -> str:
    """A Markdown summary of one set of invoices."""
    rows = _load(entries, results, labels)
    if not rows:
        return "no results yet"
    wrong = [_wrong(predicted, correct) for _, _, predicted, correct in rows]
    saved = [result for _, result, _, _ in rows]
    types = dict.fromkeys(entry["type"] for entry, *_ in rows)

    lines = [f"Prompt `{prompt_version}`, model `{model}`, {len(rows)} invoices."]
    if len(rows) < len(entries):
        lines.append(
            f"\n**Incomplete: {len(rows)} of {len(entries)} have results. Do not quote these.**"
        )
    unusable = sum(predicted is None for _, _, predicted, _ in rows)
    lines += [
        f"\nFully correct: **{_share(sum(not w for w in wrong), len(rows))}**. "
        f"Unusable replies, counted as wrong: {unusable}.",
        "\n| Type | Fully correct |\n|---|---|",
    ]
    for kind in types:
        of_kind = [w for (entry, *_), w in zip(rows, wrong, strict=True) if entry["type"] == kind]
        lines.append(f"| {kind} | {_share(sum(not w for w in of_kind), len(of_kind))} |")
    lines.append("\n| Field | Correct |\n|---|---|")
    for field in FIELDS:
        lines.append(f"| {field} | {_share(sum(field not in w for w in wrong), len(rows))} |")

    latencies = [r["latency_ms"] for r in saved]
    tokens_in = sum(r["input_tokens"] for r in saved)
    tokens_out = sum(r["output_tokens"] for r in saved)
    lines += [
        f"\n- Latency per invoice: median {median(latencies) / 1000:.1f} s, "
        f"95th percentile {_percentile(latencies, 95) / 1000:.1f} s",
        f"- Tokens: {tokens_in} in, {tokens_out} out "
        f"({tokens_in // len(rows)} and {tokens_out // len(rows)} an invoice)",
        f"- Cost charged: {_dollars(saved, 'cost_usd')}",
        f"- List price on the paid version of the model: {_dollars(saved, 'list_price_usd')}",
    ]
    return "\n".join(lines)


def wrong_values(entries: list[dict], results: Path, labels: Path) -> str:
    """Every wrong value beside the right one, for reading through the failures."""
    lines = []
    for entry, result, predicted, correct in _load(entries, results, labels):
        if predicted is None:
            lines.append(f"{entry['id']}: unusable reply ({result['failure']})")
            continue
        got, want = predicted.model_dump(mode="json"), correct.model_dump(mode="json")
        for field in wrong_fields(predicted, correct):
            lines.append(f"{entry['id']} {field}:\n    got  {got[field]}\n    want {want[field]}")
    return "\n".join(lines) or "nothing wrong"
