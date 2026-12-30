import asyncio

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.llm import LLMError, ModelInfo, QuotaExhausted
from tests.fakes import FakeAPI, client, http_error, reply

MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]


def ask(llm, **kwargs):
    return asyncio.run(
        llm.complete(
            purpose="extract",
            prompt_version="test",
            messages=MESSAGES,
            parse=lambda r: r.content,
            **kwargs,
        )
    )


def test_a_failing_model_hands_over_to_the_next_backup() -> None:
    api = FakeAPI(http_error(429), reply("hello"))
    records = []

    result = ask(client(api, records, first=ModelInfo(), second=ModelInfo()))

    assert (result.value, result.model) == ("hello", "second:free")
    assert [(r.model, r.status) for r in records] == [
        ("first:free", "http_429"),
        ("second:free", "ok"),
    ]


def test_images_skip_text_only_models() -> None:
    api = FakeAPI(reply("seen"))

    result = ask(client(api, [], text=ModelInfo(images=False), vision=ModelInfo()), has_images=True)

    assert result.model == "vision:free"
    assert len(api.requests) == 1


def test_a_paid_model_is_refused() -> None:
    with pytest.raises(ValidationError, match="only ':free' models"):
        Settings(_env_file=None, llm_default_model="vendor/model")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_default_model="a:free", llm_backup_models="b:free,c")


def test_attempts_are_capped_and_a_cut_off_reply_is_not_used() -> None:
    api = FakeAPI(reply("half", finish_reason="length"), reply(""), http_error(503), reply("late"))
    records = []
    llm = client(api, records, a=ModelInfo(), b=ModelInfo(), c=ModelInfo(), d=ModelInfo())

    with pytest.raises(LLMError):
        ask(llm)

    assert [r.status for r in records] == ["invalid_reply", "invalid_reply", "http_503"]


def test_the_daily_limit_stops_at_once() -> None:
    api = FakeAPI(http_error(429, "Rate limit exceeded: free-models-per-day"), reply("no"))

    with pytest.raises(QuotaExhausted):
        ask(client(api, [], a=ModelInfo(), b=ModelInfo()))

    assert len(api.requests) == 1


def test_schema_goes_into_the_prompt_when_the_model_cannot_enforce_it() -> None:
    api = FakeAPI(reply("x"), reply("y"))
    schema = {"type": "object"}

    ask(client(api, [], strict=ModelInfo(strict_schema=True)), schema=schema)
    ask(client(api, [], loose=ModelInfo()), schema=schema)

    strict, loose = api.requests
    assert strict["response_format"]["type"] == "json_schema"
    assert loose["response_format"] == {"type": "json_object"}
    assert '{"type":"object"}' in loose["messages"][0]["content"]
    assert MESSAGES[0]["content"] == "s"  # the caller's list is not changed


def test_when_every_host_is_busy_it_waits_and_asks_the_first_model_once_more() -> None:
    api = FakeAPI(http_error(503), reply("hello"))
    records, waits = [], []
    llm = client(api, records, only=ModelInfo())

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    llm._sleep = sleep

    assert ask(llm).value == "hello"
    assert len(waits) == 1
    assert [r.status for r in records] == ["http_503", "ok"]


def test_the_retry_takes_the_last_attempt_and_never_adds_one() -> None:
    api = FakeAPI(*(http_error(429) for _ in range(4)))
    records = []

    with pytest.raises(LLMError, match="busy"):
        ask(client(api, records, a=ModelInfo(), b=ModelInfo(), c=ModelInfo()))

    assert [r.model for r in records] == ["a:free", "b:free", "a:free"]


def test_a_failure_that_is_not_busyness_is_not_retried() -> None:
    api = FakeAPI(http_error(500), reply("no"))

    with pytest.raises(LLMError, match="No model could answer"):
        ask(client(api, [], only=ModelInfo()))

    assert len(api.requests) == 1
