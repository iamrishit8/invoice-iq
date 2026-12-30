"""Extracts one set of invoices and reports how many are right.

Usage, from backend/:
  uv run python -m evals.run tune             # extract what has no saved result, then report
  uv run python -m evals.run tune --report    # report from saved results only, no LLM calls
  uv run python -m evals.run tune --details   # also list every wrong value

Only the default model is used. One result is saved per invoice and prompt version, so an
interrupted run continues where it stopped.
"""

import argparse
import asyncio
import json
from collections.abc import Awaitable, Callable
from decimal import Decimal
from pathlib import Path

from app.config import get_settings
from app.db import CallRecord, create_pool, record_call
from app.extract import PROMPT_VERSION, extract
from app.ingest import ingest
from app.llm import LLMClient, LLMError, QuotaExhausted, create_api, load_catalog
from evals.report import build_report, wrong_values

DATA = Path(__file__).resolve().parents[2] / "data"
RESULTS = Path(__file__).resolve().parent / "results"
PAUSE_SECONDS = 4  # stays under 20 requests a minute


def results_folder(model: str) -> Path:
    return RESULTS / PROMPT_VERSION / model.split("/")[-1].removesuffix(":free")


def _result(invoice: dict | None, calls: list[CallRecord]) -> dict:
    """What is saved for one invoice. `invoice` is None when the model's reply was unusable."""

    def money(values: list[Decimal | None]) -> str | None:
        return None if None in values else str(sum(values))

    return {
        "invoice": invoice,
        "failure": None if invoice else calls[-1].status,
        "latency_ms": sum(c.latency_ms for c in calls),
        "input_tokens": sum(c.input_tokens or 0 for c in calls),
        "output_tokens": sum(c.output_tokens or 0 for c in calls),
        "cost_usd": money([c.cost_usd for c in calls]),
        "list_price_usd": money([c.list_price_usd for c in calls]),
    }


def _save(path: Path, result: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n")


async def extract_missing(
    entries: list[dict],
    llm: LLMClient,
    calls: list[CallRecord],
    folder: Path,
    downloads: Path,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """`calls` is the list that `llm` appends every attempt to."""
    todo = [e for e in entries if not (folder / f"{e['id']}.json").exists()]
    if not todo:
        return
    print(f"extracting {len(todo)} invoices with {llm.models[0]}: {len(todo)} requests")
    for entry in todo:
        document = ingest((downloads / entry["file"]).read_bytes())
        calls.clear()
        try:
            reply = await extract(llm, document, purpose="eval", retry_when_busy=False)
            invoice = reply.value.model_dump(mode="json")
        except QuotaExhausted as error:
            print(error)
            return
        except LLMError as error:
            # An unusable reply is the model's answer, and asking again until one works would
            # flatter it. A busy or unreachable host never answered, so that one can be retried.
            if not calls or calls[-1].status != "invalid_reply":
                print(f"{entry['id']}: no answer ({error}) Run again to retry.")
                await sleep(PAUSE_SECONDS * 5)
                continue
            invoice = None
        result = _result(invoice, calls)
        _save(folder / f"{entry['id']}.json", result)
        print(
            f"{entry['id']}: {result['failure'] or 'saved'}, {result['latency_ms']} ms, "
            f"{result['input_tokens']} in, {result['output_tokens']} out"
        )
        await sleep(PAUSE_SECONDS)


async def run(entries: list[dict], model: str) -> None:
    settings = get_settings()
    calls: list[CallRecord] = []
    async with create_pool(settings.database_url) as pool:

        async def record(call: CallRecord) -> int:
            calls.append(call)
            return await record_call(pool, call)

        llm = LLMClient(
            [model],  # no backups: a mixed run would describe no single model
            await load_catalog([model]),
            create_api(settings.openrouter_api_key.get_secret_value()),
            record,
        )
        await extract_missing(entries, llm, calls, results_folder(model), DATA / "downloads")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("set", choices=["tune", "test"])
    parser.add_argument("--report", action="store_true", help="use saved results only")
    parser.add_argument("--details", action="store_true", help="list every wrong value")
    args = parser.parse_args()

    manifest = json.loads((DATA / "labels" / "manifest.json").read_text())
    entries = [e for e in manifest if e["set"] == args.set]
    model = get_settings().llm_default_model
    if not args.report:
        asyncio.run(run(entries, model))
    folder, labels = results_folder(model), DATA / "labels"
    print(f"\n{build_report(entries, folder, labels, PROMPT_VERSION, model)}")
    if args.details:
        print(f"\n{wrong_values(entries, folder, labels)}")


if __name__ == "__main__":
    main()
