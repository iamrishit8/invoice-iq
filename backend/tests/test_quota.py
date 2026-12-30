"""The reserve of the account's shared quota, as OpenRouter reports it."""

import psycopg
import pytest

from app.seed import seed_demo
from evals.make_samples import SAMPLES
from tests.conftest import OWNER
from tests.fakes import Stream, reply
from tests.test_invoices import App, answer, upload
from tests.test_usage import QUESTION, file, uses


def remaining(app: App, count: int) -> None:
    quota = {"used": 50 - count, "limit": 50, "remaining": count}
    app.api.key_reply = {"data": {"free_model_daily_requests": quota}}


def test_a_visitor_is_refused_at_the_reserve_without_being_charged(settings) -> None:
    app = App(settings)
    remaining(app, 10)
    with app as client:
        uploaded = upload(client, file(0))
        asked = client.post("/chat", json=QUESTION)

    assert uploaded.status_code == asked.status_code == 429
    assert "05:30 IST" in uploaded.json()["detail"]
    assert app.api.requests == [] and uses(settings.database_url) == 0


def test_the_samples_still_work_with_nothing_left(settings) -> None:
    with psycopg.connect(settings.database_url) as conn:
        seed_demo(conn)
    app = App(settings)
    remaining(app, 0)
    with app as client:
        response = upload(client, (SAMPLES / "sample-01.pdf").read_bytes())

    assert response.status_code == 200
    assert app.api.requests == []


def test_above_the_reserve_a_visitor_is_served(settings) -> None:
    app = App(settings, reply(answer()), Stream("ok"))
    remaining(app, 11)
    with app as client:
        assert upload(client, file(0)).status_code == 201
        assert client.post("/chat", json=QUESTION).status_code == 200


def test_the_owner_may_use_the_reserve(settings) -> None:
    app = App(settings, reply(answer()))
    remaining(app, 1)
    with app as client:
        client.headers.update(OWNER)
        assert upload(client, file(0)).status_code == 201


@pytest.mark.parametrize("key_reply", [{"data": {}}, ValueError("unreadable")])
def test_if_the_quota_cannot_be_read_the_local_limit_decides(settings, key_reply) -> None:
    app = App(settings, reply(answer()))
    app.api.key_reply = key_reply
    with app as client:
        assert upload(client, file(0)).status_code == 201
