import asyncio
import datetime as dt
import json

from app.chat import GAVE_UP, ChatRequest, ToolFinished, ToolStarted, run_chat
from app.db import CallRecord, create_pool
from app.llm import LLMError, ModelInfo, TextDelta
from tests.conftest import VISITOR
from tests.fakes import FakeAPI, Stream, client, http_error
from tests.test_tools import seed

TODAY = dt.date(2026, 12, 29)
QUESTION = "How much did we pay Acme in November?"
ARGUMENTS = {"vendor": "Acme", "date_from": "2026-11-01", "date_to": "2026-11-30"}


def ask(settings, api: FakeAPI, records: list[CallRecord], events: list | None = None) -> list:
    events = [] if events is None else events

    async def run() -> None:
        llm = client(api, records, first=ModelInfo(), second=ModelInfo())
        async with create_pool(settings.database_readonly_url) as pool:
            history = [{"role": "user", "content": QUESTION}]
            async for event in run_chat(llm, pool, history, TODAY, VISITOR):
                events.append(event)

    asyncio.run(run())
    return events


def text(events: list) -> str:
    return "".join(e.text for e in events if isinstance(e, TextDelta))


def test_a_spend_question_runs_sum_spend_and_returns_the_result_to_the_model(settings) -> None:
    seed(settings.database_url)
    api = FakeAPI(
        Stream(calls=[("sum_spend", json.dumps(ARGUMENTS))]), Stream("You paid ", "1180.10.")
    )
    records: list[CallRecord] = []
    events = ask(settings, api, records)

    started = next(e for e in events if isinstance(e, ToolStarted))
    finished = next(e for e in events if isinstance(e, ToolFinished))
    assert (started.name, started.arguments) == ("sum_spend", ARGUMENTS)
    assert finished.output["totals"][0]["total"] == "1180.10"
    assert text(events) == "You paid 1180.10."
    sent_back = api.requests[1]["messages"][-1]
    assert sent_back["role"] == "tool"
    assert json.loads(sent_back["content"]) == finished.output
    assert [r.status for r in records] == ["ok", "ok"]
    assert records[0].input_tokens == 100


def test_the_loop_stops_after_four_calls(settings) -> None:
    api = FakeAPI(*(Stream(calls=[("list_invoices", "{}")]) for _ in range(4)))
    events = ask(settings, api, [])

    assert len(api.requests) == 4
    assert [r["tool_choice"] for r in api.requests] == ["auto", "auto", "auto", "none"]
    assert sum(isinstance(e, ToolStarted) for e in events) == 3
    assert text(events) == GAVE_UP


def test_failed_attempts_count_towards_the_four(settings) -> None:
    api = FakeAPI(
        http_error(503),
        Stream(calls=[("list_invoices", "{}")]),
        Stream(calls=[("list_invoices", "{}")]),
        Stream(calls=[("list_invoices", "{}")]),
    )
    ask(settings, api, [])

    assert len(api.requests) == 4


def test_a_model_that_breaks_before_any_text_is_replaced(settings) -> None:
    api = FakeAPI(Stream("\n\n", error=ValueError("broke")), Stream("Hello"))
    records: list[CallRecord] = []
    events = ask(settings, api, records)

    assert text(events) == "Hello"
    assert [r.model for r in records] == ["first:free", "second:free"]


def test_a_model_that_breaks_mid_answer_is_not_replaced(settings) -> None:
    api = FakeAPI(Stream("You paid ", error=ValueError("broke")), Stream("unused"))
    events: list = []
    try:
        ask(settings, api, [], events)
    except LLMError as error:
        assert "interrupted" in str(error)
    else:
        raise AssertionError("expected LLMError")

    assert text(events) == "You paid "
    assert len(api.requests) == 1


def test_a_call_the_listener_abandons_is_still_logged(settings) -> None:
    records: list[CallRecord] = []

    async def run() -> None:
        llm = client(FakeAPI(Stream("a", "b")), records, first=ModelInfo())
        stream = llm.stream(purpose="chat", prompt_version="t", messages=[], tools=[{}])
        await anext(stream)
        await stream.aclose()

    asyncio.run(run())

    assert [r.status for r in records] == ["cancelled"]


def test_only_recent_messages_are_sent_and_long_ones_are_cut() -> None:
    roles = ["user", "assistant"] * 5 + ["user"]
    messages = [
        {"role": role, "parts": [{"type": "text", "text": f"{number} " + "x" * 5000}]}
        for number, role in enumerate(roles)
    ]
    history = ChatRequest.model_validate({"messages": messages}).history()

    # The last six start with an assistant reply, which is dropped.
    assert [m["content"].split()[0] for m in history] == ["6", "7", "8", "9", "10"]
    assert all(len(m["content"]) == 2000 for m in history)
