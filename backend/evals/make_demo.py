"""Extracts the committed samples once, for the demo invoices. This spends requests.

Usage, from backend/: uv run python -m evals.make_demo

One request per sample that has no saved result, on the default model only, never retried. The
results go to app/demo/, and the migrate step loads them from there without calling a model.
"""

import asyncio
import json
from functools import partial

from app.config import get_settings
from app.db import create_pool, record_call
from app.extract import PROMPT_VERSION, extract
from app.ingest import ingest
from app.llm import LLMClient, LLMError, create_api, load_catalog
from app.schemas import InvoiceFields
from app.seed import DEMO_DIR
from evals.fetch_data import to_label
from evals.make_samples import INVOICES, SAMPLES
from evals.score import wrong_fields


async def main() -> None:
    settings = get_settings()
    model = settings.llm_default_model
    DEMO_DIR.mkdir(exist_ok=True)
    async with create_pool(settings.database_url) as pool:
        llm = LLMClient(
            [model],
            await load_catalog([model]),
            create_api(settings.openrouter_api_key.get_secret_value()),
            partial(record_call, pool),
        )
        for number, truth in enumerate(INVOICES, start=1):
            name = f"sample-{number:02}"
            saved = DEMO_DIR / f"{name}.json"
            if saved.exists():
                print(f"{name}: already saved")
                continue
            document = ingest((SAMPLES / f"{name}.pdf").read_bytes())
            try:
                # "eval" keeps these deliberate requests out of the app's daily share.
                result = await extract(
                    llm, document, purpose="eval", models=[model], retry_when_busy=False
                )
            except LLMError as error:
                print(f"{name}: failed, {error}")
                break  # never spend more on a model that is not answering
            entry = {
                "file": f"{name}.pdf",
                "sha256": document.sha256,
                "model": result.model,
                "prompt_version": PROMPT_VERSION,
                "invoice": result.value.model_dump(mode="json"),
            }
            saved.write_text(json.dumps(entry, indent=2) + "\n")
            wrong = wrong_fields(result.value, InvoiceFields.model_validate(to_label(truth)))
            print(f"{name}: saved, wrong fields {wrong or 'none'}")


if __name__ == "__main__":
    asyncio.run(main())
