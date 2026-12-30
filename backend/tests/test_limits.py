"""The daily request guard and the body size limit."""

import asyncio
from functools import partial

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import CallRecord, create_pool, record_call
from app.limits import MAX_BODY_BYTES, check_daily_limit
from app.llm import ModelInfo, QuotaExhausted
from app.main import create_app
from tests.conftest import HEADERS
from tests.fakes import FakeAPI, client, reply


def call(purpose: str = "extract", status: str = "ok") -> CallRecord:
    return CallRecord(
        purpose=purpose, model="m:free", prompt_version="v", status=status, latency_ms=1
    )


def test_the_guard_stops_before_a_request_is_made(settings: Settings) -> None:
    async def scenario() -> tuple[int, str]:
        async with create_pool(settings.database_url) as pool:
            # Neither of these spent the app's share.
            await record_call(pool, call(status="http_429"))
            await record_call(pool, call(purpose="eval"))
            api = FakeAPI(reply("first"), reply("second"))
            llm = client(api, [], only=ModelInfo())
            llm._record = partial(record_call, pool)
            llm._before_attempt = partial(check_daily_limit, pool, 1)
            ask = partial(
                llm.complete,
                purpose="extract",
                prompt_version="v",
                messages=[{"role": "system", "content": "s"}],
                parse=lambda r: r.content,
            )
            await ask()
            try:
                await ask()
            except QuotaExhausted as error:
                return len(api.requests), str(error)
        return len(api.requests), ""

    requests, message = asyncio.run(scenario())

    assert requests == 1
    assert "05:30 IST" in message


def test_an_oversized_body_is_refused(settings: Settings) -> None:
    llm = client(FakeAPI(), [], only=ModelInfo())
    with TestClient(create_app(settings, llm)) as api:
        response = api.post(
            "/invoices",
            headers=HEADERS,
            files={"file": ("big.pdf", b"%PDF-" + bytes(MAX_BODY_BYTES))},
        )

    assert response.status_code == 413


def test_a_chunked_body_is_not_read_past_the_limit(settings: Settings) -> None:
    """It has no Content-Length to judge it by."""
    llm = client(FakeAPI(), [], only=ModelInfo())
    app = create_app(settings, llm)
    chunk = bytes(1_000_000)
    part = b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n'
    received, sent = [], []

    async def receive() -> dict:
        received.append(1)
        body = part if len(received) == 1 else chunk
        return {"type": "http.request", "body": body, "more_body": len(received) < 100}

    async def send(message: dict) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/invoices",
        "raw_path": b"/invoices",
        "query_string": b"",
        "root_path": "",
        "client": ("203.0.113.1", 1),
        "server": ("test", 80),
        "headers": [
            (b"content-type", b"multipart/form-data; boundary=x"),
            (b"transfer-encoding", b"chunked"),
            (b"x-visitor-id", HEADERS["X-Visitor-Id"].encode()),
        ],
    }
    asyncio.run(app(scope, receive, send))

    assert sent[0]["status"] == 413
    assert len(received) == 12  # the header, then just enough megabytes to pass the limit
