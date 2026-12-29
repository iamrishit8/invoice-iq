"""The daily request guard and the body size limit."""

import asyncio
from functools import partial

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import CallRecord, create_pool, record_call
from app.limits import MAX_BODY_BYTES, check_daily_limit
from app.llm import ModelInfo, QuotaExhausted
from app.main import create_app
from tests.conftest import ACCESS_CODE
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
            headers={"X-Access-Code": ACCESS_CODE},
            files={"file": ("big.pdf", b"%PDF-" + bytes(MAX_BODY_BYTES))},
        )

    assert response.status_code == 413
