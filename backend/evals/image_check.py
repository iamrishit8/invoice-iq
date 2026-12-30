"""Which models can read a picture of an invoice? One request per model, never retried.

Usage, from backend/: uv run python -m evals.image_check model [model ...]

A sample is turned into an image and sent through the real extraction prompt. The reply is
compared with the values the sample was drawn from.
"""

import asyncio
import io
import sys
from functools import partial

import pypdfium2 as pdfium

from app.config import get_settings
from app.db import create_pool, record_call
from app.extract import extract
from app.ingest import Document, ingest
from app.llm import LLMClient, LLMError, QuotaExhausted, create_api, load_catalog
from app.schemas import InvoiceFields
from evals.fetch_data import to_label
from evals.make_samples import INVOICES, SAMPLES
from evals.score import wrong_fields


def sample_as_image() -> Document:
    pdf = pdfium.PdfDocument((SAMPLES / "sample-01.pdf").read_bytes())
    buffer = io.BytesIO()
    pdf[0].render(scale=2).to_pil().save(buffer, format="PNG")
    pdf.close()
    return ingest(buffer.getvalue())


async def main(models: list[str]) -> None:
    settings = get_settings()
    paid = [name for name in models if not name.endswith(":free")]
    if not models or paid:
        sys.exit("Name the models to check. Every name must end in ':free'.")
    document = sample_as_image()
    truth = InvoiceFields.model_validate(to_label(INVOICES[0]))
    async with create_pool(settings.database_url) as pool:
        llm = LLMClient(
            models,
            await load_catalog(models),
            create_api(settings.openrouter_api_key.get_secret_value()),
            partial(record_call, pool),
        )
        for model in models:
            try:
                result = await extract(
                    llm, document, purpose="eval", models=[model], max_attempts=1
                )
                wrong = wrong_fields(result.value, truth)
                print(f"{model}: read the image, wrong fields {wrong or 'none'}")
            except QuotaExhausted as error:
                print(error)
                return
            except LLMError:
                async with pool.connection() as conn:
                    cursor = await conn.execute(
                        "SELECT status, error FROM llm_calls ORDER BY id DESC LIMIT 1"
                    )
                    status, error = await cursor.fetchone()
                print(f"{model}: failed, {status} {error or ''}")
            await asyncio.sleep(4)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
