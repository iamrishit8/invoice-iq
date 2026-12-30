import asyncio

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import CallRecord, create_pool, record_call
from app.llm import ModelInfo
from app.main import create_app
from tests.conftest import HEADERS, VISITOR
from tests.fakes import FakeAPI, client, http_error

QUOTA = {"used": 8, "limit": 50, "remaining": 42}


def get_calls(settings: Settings, api: FakeAPI, query: str = "") -> dict:
    app = create_app(settings, client(api, [], fake=ModelInfo()))
    with TestClient(app, headers=HEADERS) as http:
        return http.get(f"/calls{query}").json()


async def log_attempts(settings: Settings, *statuses: str) -> None:
    async with create_pool(settings.database_url) as pool:
        for status in statuses:
            call = CallRecord(
                "extract", "fake:free", "extract-2", status, latency_ms=1200, visitor_id=VISITOR
            )
            await record_call(pool, call)


def test_calls_are_listed_newest_first_with_the_quota(settings: Settings) -> None:
    asyncio.run(log_attempts(settings, "http_503", "ok"))
    api = FakeAPI()
    api.key_reply = {"data": {"free_model_daily_requests": QUOTA}}

    body = get_calls(settings, api)

    assert [call["status"] for call in body["calls"]] == ["ok", "http_503"]
    assert body["quota"] == QUOTA
    assert api.requests == []  # no model request was spent


def test_the_log_still_shows_when_openrouter_cannot_be_asked(settings: Settings) -> None:
    api = FakeAPI()
    api.key_reply = http_error(500)

    assert get_calls(settings, api) == {"calls": [], "quota": None}
