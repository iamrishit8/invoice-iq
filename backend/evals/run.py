"""Runs one set of invoices through the real upload flow and scores the results.

Usage, from backend/:
  uv run python -m evals.run tune            # extract what has no saved result, then score
  uv run python -m evals.run tune --report   # score saved results only, no LLM calls

Only the default model is used. Results are saved per prompt version, so an interrupted
run continues where it stopped.
"""

import argparse
import asyncio
import json
from functools import partial
from pathlib import Path

from app.config import get_settings
from app.db import create_pool, record_call
from app.extract import PROMPT_VERSION
from app.invoices import process_upload
from app.llm import LLMClient, LLMError, QuotaExhausted, create_api, load_catalog
from app.schemas import InvoiceFields
from evals.score import FIELDS, wrong_fields

DATA = Path(__file__).resolve().parents[2] / "data"
RESULTS = Path(__file__).resolve().parent / "results"
PAUSE_SECONDS = 4  # stays under 20 requests a minute


def _result_path(model: str, name: str) -> Path:
    return RESULTS / PROMPT_VERSION / model.split("/")[-1].removesuffix(":free") / f"{name}.json"


async def extract_missing(entries: list[dict], model: str) -> None:
    settings = get_settings()
    todo = [e for e in entries if not _result_path(model, e["id"]).exists()]
    if not todo:
        return
    print(f"extracting {len(todo)} invoices with {model}: {len(todo)} requests")
    async with create_pool(settings.database_url) as pool:
        llm = LLMClient(
            [model],
            await load_catalog([model]),
            create_api(settings.openrouter_api_key.get_secret_value()),
            partial(record_call, pool),
        )
        for entry in todo:
            data = (DATA / "downloads" / entry["file"]).read_bytes()
            try:
                invoice, created = await process_upload(pool, llm, data, purpose="eval")
                if not created:  # saved by an earlier prompt version: extract again
                    async with pool.connection() as conn:
                        await conn.execute("DELETE FROM invoices WHERE id = %s", (invoice.id,))
                    invoice, _ = await process_upload(pool, llm, data, purpose="eval")
            except QuotaExhausted as error:
                print(error)
                return
            except LLMError:
                print(f"{entry['id']}: no answer, run again to retry")
                llm = LLMClient([model], llm.catalog, llm._api, partial(record_call, pool))
                await asyncio.sleep(PAUSE_SECONDS * 5)
                continue
            async with pool.connection() as conn:
                cursor = await conn.execute(
                    "SELECT sum(latency_ms), sum(input_tokens), sum(output_tokens), "
                    "sum(cost_usd), sum(list_price_usd) FROM llm_calls WHERE invoice_id = %s",
                    (invoice.id,),
                )
                latency, tokens_in, tokens_out, cost, list_price = await cursor.fetchone()
            path = _result_path(model, entry["id"])
            path.parent.mkdir(parents=True, exist_ok=True)
            result = {
                "invoice": invoice.model_dump(mode="json", include=set(InvoiceFields.model_fields)),
                "latency_ms": latency,
                "input_tokens": tokens_in,
                "output_tokens": tokens_out,
                "cost_usd": str(cost),
                "list_price_usd": str(list_price),
            }
            path.write_text(json.dumps(result, indent=2) + "\n")
            print(f"{entry['id']}: {latency} ms, {tokens_in} in, {tokens_out} out")
            await asyncio.sleep(PAUSE_SECONDS)


def report(entries: list[dict], model: str) -> None:
    per_field = dict.fromkeys(FIELDS, 0)
    by_type: dict[str, list[int]] = {}
    scored = 0
    for entry in entries:
        path = _result_path(model, entry["id"])
        if not path.exists():
            continue
        result = json.loads(path.read_text())
        correct = InvoiceFields.model_validate_json(
            (DATA / "labels" / f"{entry['id']}.json").read_text()
        )
        predicted = InvoiceFields.model_validate(result["invoice"])
        wrong = wrong_fields(predicted, correct)
        scored += 1
        for field in FIELDS:
            per_field[field] += field not in wrong
        counts = by_type.setdefault(entry["type"], [0, 0])
        counts[0] += not wrong
        counts[1] += 1
        for field in wrong:
            shown = predicted.model_dump(mode="json")[field]
            expected = correct.model_dump(mode="json")[field]
            print(
                f"  {entry['id']} {field}: got {shown}\n  {'':>{len(entry['id'])}} want {expected}"
            )
    if not scored:
        print("no results yet")
        return
    exact = sum(right for right, _ in by_type.values())
    print(f"\n{PROMPT_VERSION}, {model}: {exact}/{scored} invoices fully correct")
    print("by type:", ", ".join(f"{k} {r}/{n}" for k, (r, n) in by_type.items()))
    print("by field:", ", ".join(f"{k} {v}/{scored}" for k, v in per_field.items()))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("set", choices=["tune", "test"])
    parser.add_argument("--report", action="store_true", help="score saved results only")
    args = parser.parse_args()

    manifest = json.loads((DATA / "labels" / "manifest.json").read_text())
    entries = [e for e in manifest if e["set"] == args.set]
    model = get_settings().llm_default_model
    if not args.report:
        asyncio.run(extract_missing(entries, model))
    report(entries, model)


if __name__ == "__main__":
    main()
