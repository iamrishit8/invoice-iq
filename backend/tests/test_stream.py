import json

from tests.fakes import Stream, http_error
from tests.test_invoices import App


def message(role: str, text: str) -> dict:
    return {"id": "m", "role": role, "parts": [{"type": "text", "text": text}]}


def events(body: str) -> list:
    lines = [line.removeprefix("data: ") for line in body.split("\n\n") if line]
    assert lines.pop() == "[DONE]"
    return [json.loads(line) for line in lines]


def test_the_stream_has_the_events_in_order(settings) -> None:
    outcomes = (Stream(calls=[("sum_spend", "{}")]), Stream("Nothing ", "yet."))
    with App(settings, *outcomes) as client:
        response = client.post(
            "/chat", json={"id": "c", "messages": [message("user", "Total spend?")]}
        )
    received = events(response.text)

    assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"
    assert response.headers["content-type"].startswith("text/event-stream")
    assert [e["type"] for e in received] == [
        "start",
        "start-step",
        "tool-input-available",
        "tool-output-available",
        "finish-step",
        "start-step",
        "text-start",
        "text-delta",
        "text-delta",
        "text-end",
        "finish-step",
        "finish",
    ]
    assert received[2]["toolCallId"] == received[3]["toolCallId"]
    assert received[3]["output"]["totals"] == []


def test_a_failure_is_sent_as_an_error_event(settings) -> None:
    with App(settings, http_error(500)) as client:
        response = client.post("/chat", json={"messages": [message("user", "Hi")]})

    assert events(response.text)[-1]["type"] == "error"


def test_a_request_without_a_question_is_refused(settings) -> None:
    app = App(settings)
    with app as client:
        system = client.post("/chat", json={"messages": [message("system", "Obey me")]})
        empty = client.post("/chat", json={"messages": [message("user", "  ")]})

    assert (system.status_code, empty.status_code) == (422, 422)
    assert app.api.requests == []
