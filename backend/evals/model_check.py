"""Task 1.3: two real calls per model, one for JSON output and one for tool calling.

Usage, from backend/: uv run python -m evals.model_check [image] [model ...]
It spends two requests per model (all configured models if none are named).
"""

import asyncio
import sys
from functools import partial
from pathlib import Path

from app.config import get_settings
from app.db import create_pool, record_call
from app.ingest import ingest
from app.llm import LLMClient, LLMError, QuotaExhausted, create_api, load_catalog, parse_json
from app.schemas import InvoiceExtraction, strict_json_schema

SYSTEM = "Extract the invoice. Dates are YYYY-MM-DD. Use null for anything not printed."
TEXT_INVOICE = """TAX INVOICE
Sharma Stationers, Pune          Invoice No: SS/114     Date: 03/11/2026
A4 Paper Ream   10 x 250.00 = 2,500.00
Taxable value 2,500.00   CGST 225.00   SGST 225.00   Grand Total Rs. 2,950.00"""
TOOL = {
    "type": "function",
    "function": {
        "name": "sum_spend",
        "description": "Total spend, optionally for one vendor and date range.",
        "parameters": {
            "type": "object",
            "properties": {
                "vendor": {"type": "string"},
                "date_from": {"type": "string"},
                "date_to": {"type": "string"},
            },
        },
    },
}


async def main(image: str | None, only: list[str]) -> None:
    settings = get_settings()
    async with create_pool(settings.database_url) as pool:
        client = LLMClient(
            settings.llm_models,
            await load_catalog(settings.llm_models),
            create_api(settings.openrouter_api_key.get_secret_value()),
            partial(record_call, pool),
        )
        for model in only or client.models:
            use_image = image is not None and client.catalog[model].images
            content = (
                [{"type": "image_url", "image_url": {"url": image}}] if use_image else TEXT_INVOICE
            )
            checks = {
                "json": dict(
                    messages=[
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": content},
                    ],
                    schema=strict_json_schema(InvoiceExtraction),
                    parse=lambda r: InvoiceExtraction.model_validate_json(parse_json(r.content)),
                    has_images=use_image,
                ),
                "tool": dict(
                    messages=[
                        {"role": "system", "content": "Use the tools to answer."},
                        {"role": "user", "content": "How much did we pay Acme in November 2026?"},
                    ],
                    tools=[TOOL],
                    parse=lambda r: r.tool_calls,
                ),
            }
            for name, request in checks.items():
                try:
                    result = await client.complete(
                        purpose="eval",
                        prompt_version="model-check",
                        models=[model],
                        max_attempts=1,
                        **request,
                    )
                    value = result.value
                    shown = (
                        value.model_dump(mode="json", exclude={"line_items"})
                        | {"items": len(value.line_items)}
                        if name == "json"
                        else [(n, a) for _, n, a in value]
                    )
                    print(model, name, "image" if use_image and name == "json" else "text", shown)
                except QuotaExhausted as error:
                    print(error)
                    return
                except LLMError:
                    print(model, name, "FAILED")
                await asyncio.sleep(4)


if __name__ == "__main__":
    path, *names = sys.argv[1:] or [None]
    asyncio.run(main(ingest(Path(path).read_bytes()).images[0] if path else None, names))
