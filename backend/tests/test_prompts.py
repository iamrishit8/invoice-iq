"""A changed prompt must get a new version: results and logged calls are recorded against it."""

import hashlib
import json

from app import chat, extract
from app.schemas import InvoiceExtraction, strict_json_schema

# One line per version, never edited. After a change, raise PROMPT_VERSION and add a line.
RECORDED = {
    "extract-2": "7abcd511f9cc501342158ee78788ceb7028190f1ff2c2261a9ea810602e92bc7",
    "chat-1": "c71f4a66b0e328c195d151611a5b2466417e9d0e4ef763a7c478781d4c45354d",
}


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_extraction_prompt_matches_its_version() -> None:
    # The schema is sent with the prompt, so it is part of it.
    schema = json.dumps(strict_json_schema(InvoiceExtraction), sort_keys=True)

    assert RECORDED.get(extract.PROMPT_VERSION) == fingerprint(extract.PROMPT + schema)


def test_the_chat_prompt_matches_its_version() -> None:
    assert RECORDED.get(chat.PROMPT_VERSION) == fingerprint(chat.PROMPT)
