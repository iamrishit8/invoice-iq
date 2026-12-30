"""Records the answers to the suggested questions, over the demo invoices. This spends requests.

Usage, from backend/: uv run python -m evals.record_answers [most requests]

A question with one tool call costs 2 requests. Questions already saved are skipped. The default
model only, and the run stops at the first failed attempt or at the request cap (8). The answers
go to the frontend, which replays them without asking a model. Read each one before committing.
"""

import asyncio
import datetime as dt
import json
import sys
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from app.chat import PROMPT_VERSION, ToolFinished, ToolStarted, run_chat
from app.config import get_settings
from app.db import CallRecord, create_pool, record_call
from app.llm import LLMClient, LLMError, TextDelta, create_api, load_catalog
from app.main import TIMEZONE

SAVED = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "saved-answers.json"
QUESTIONS = [
    "How much did we spend in November 2026?",
    "Which vendors did we pay the most?",
    "Which invoices need review?",
    "How much have we spent with Demo Electricals?",
]


async def main(budget: int) -> None:
    settings = get_settings()
    model = settings.llm_default_model
    saved = json.loads(SAVED.read_text()) if SAVED.exists() else []
    attempts: list[CallRecord] = []

    async with (
        create_pool(settings.database_url) as pool,
        create_pool(settings.database_readonly_url) as readonly,
    ):

        async def record(call: CallRecord) -> int:
            attempts.append(call)
            # "eval" keeps these deliberate requests out of the app's daily share.
            return await record_call(pool, replace(call, purpose="eval"))

        async def stop_early() -> None:
            if len(attempts) >= budget:
                raise LLMError(f"the cap of {budget} requests is reached")
            if attempts and attempts[-1].status != "ok":
                raise LLMError(f"an attempt failed: {attempts[-1].status}")

        llm = LLMClient(
            [model],
            await load_catalog([model]),
            create_api(settings.openrouter_api_key.get_secret_value()),
            record,
            before_attempt=stop_early,
        )
        for question in QUESTIONS:
            if any(entry["question"] == question for entry in saved):
                print(f"{question} already saved")
                continue
            parts: list[dict] = []
            running: dict[str, ToolStarted] = {}
            try:
                async for event in run_chat(
                    llm,
                    readonly,
                    [{"role": "user", "content": question}],
                    dt.datetime.now(TIMEZONE).date(),
                    uuid4(),  # a new visitor sees the demo invoices and nothing else
                ):
                    if isinstance(event, ToolStarted):
                        running[event.call_id] = event
                    elif isinstance(event, ToolFinished):
                        tool = running[event.call_id]
                        parts.append(
                            {
                                "type": "tool",
                                "name": tool.name,
                                "input": tool.arguments,
                                "output": event.output,
                            }
                        )
                    elif isinstance(event, TextDelta):
                        if not parts or parts[-1]["type"] != "text":
                            parts.append({"type": "text", "text": ""})
                        parts[-1]["text"] += event.text
            except LLMError as error:
                print(f"{question} failed, {error}")
                break
            entry = {
                "question": question,
                "model": model,
                "promptVersion": PROMPT_VERSION,
                "recordedOn": dt.date.today().isoformat(),
                "parts": parts,
            }
            saved.append(entry)
            SAVED.write_text(json.dumps(saved, indent=2) + "\n")
            print(json.dumps(entry))
    print(f"attempts: {[call.status for call in attempts]}")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 8))
