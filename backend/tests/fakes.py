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


def _chunk(content=None, tool_calls=None, finish_reason=None):
    delta = SimpleNamespace(content=content, tool_calls=tool_calls)
    choice = SimpleNamespace(delta=delta, finish_reason=finish_reason)
    return SimpleNamespace(choices=[choice], usage=None)


class Stream:
    """A streamed reply: text in pieces, or tool calls, optionally breaking off with an error."""

    def __init__(self, *pieces: str, calls=(), error: Exception | None = None) -> None:
        self.chunks = [_chunk(content=piece) for piece in pieces]
        for index, (name, arguments) in enumerate(calls):
            # Real providers send the arguments in fragments.
            for call_id, call_name, text in (
                (f"call_{name}_{index}", name, arguments[:5]),
                (None, None, arguments[5:]),
            ):
                function = SimpleNamespace(name=call_name, arguments=text)
                part = SimpleNamespace(index=index, id=call_id, function=function)
                self.chunks.append(_chunk(tool_calls=[part]))
        self.error = error
        if error is None:
            self.chunks.append(_chunk(finish_reason="tool_calls" if calls else "stop"))
            self.chunks.append(SimpleNamespace(choices=[], usage=reply("x").usage))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *error) -> None:
        pass

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk
        if self.error:
            raise self.error


def http_error(status: int, message: str = "Provider returned error") -> APIStatusError:
    request = httpx.Request("POST", "https://example.invalid")
    response = httpx.Response(status, request=request)
    return APIStatusError(message, response=response, body={"message": message})


class FakeAPI:
    """Hands out the queued outcomes in order and remembers each request."""

    def __init__(self, *outcomes) -> None:
        self.outcomes = list(outcomes)
        self.requests: list[dict] = []
        self.key_reply: dict | Exception = {"data": {}}
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def get(self, path: str, **_):
        if isinstance(self.key_reply, Exception):
            raise self.key_reply
        return httpx.Response(200, json=self.key_reply)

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

    async def no_wait(seconds: float) -> None:
        pass

    return LLMClient(list(models), models, api, record, sleep=no_wait)
