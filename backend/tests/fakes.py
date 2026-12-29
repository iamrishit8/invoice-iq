"""A stand-in for OpenRouter. Tests never make a real request."""

from types import SimpleNamespace

import httpx
from openai import APIStatusError

from app.db import CallRecord
from app.llm import LLMClient, ModelInfo


def reply(content: str = "", tool_calls: list | None = None, finish_reason: str = "stop"):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    usage = SimpleNamespace(
        prompt_tokens=100,
        completion_tokens=20,
        prompt_tokens_details=None,
        model_extra={"cost": 0},
    )
    choice = SimpleNamespace(message=message, finish_reason=finish_reason)
    return SimpleNamespace(choices=[choice], usage=usage)


def http_error(status: int, message: str = "Provider returned error") -> APIStatusError:
    request = httpx.Request("POST", "https://example.invalid")
    response = httpx.Response(status, request=request)
    return APIStatusError(message, response=response, body={"message": message})


class FakeAPI:
    """Hands out the queued outcomes in order and remembers each request."""

    def __init__(self, *outcomes) -> None:
        self.outcomes = list(outcomes)
        self.requests: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **request):
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def client(api: FakeAPI, records: list[CallRecord], **catalog: ModelInfo) -> LLMClient:
    async def record(call: CallRecord) -> int:
        records.append(call)
        return len(records)

    models = {f"{name}:free": info for name, info in catalog.items()}
    return LLMClient(list(models), models, api, record)
