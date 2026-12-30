"""Daily limits per visitor and per address, deleting, and the 24-hour clean-up."""

import asyncio
from uuid import uuid4

import psycopg
import pytest

from app.db import create_pool
from app.llm import QuotaExhausted
from app.seed import seed_demo
from app.usage import hash_ip, take
from evals.make_samples import SAMPLES
from tests.conftest import OTHER_VISITOR, VISITOR
from tests.fakes import Stream, reply
from tests.helpers import pdf_bytes
from tests.test_invoices import LINES, App, answer, upload

THEIRS = {"X-Visitor-Id": str(OTHER_VISITOR)}
QUESTION = {"messages": [{"role": "user", "parts": [{"type": "text", "text": "Total?"}]}]}


def file(number: int) -> bytes:
    return pdf_bytes([*LINES, f"copy {number}"])


def uses(database_url: str) -> int:
    with psycopg.connect(database_url) as conn:
        return conn.execute("SELECT count(*) FROM usage_events").fetchone()[0]


def test_a_visitor_gets_three_uploads_and_deleting_does_not_reset_it(settings) -> None:
    with psycopg.connect(settings.database_url) as conn:
        seed_demo(conn)
    app = App(settings, *(reply(answer(invoice_number=f"A-{n}")) for n in range(3)))
    with app as client:
        first = [upload(client, file(n)) for n in range(3)]
        for response in first:
            assert client.delete(f"/invoices/{response.json()['id']}").status_code == 204
        refused = upload(client, file(3))
        sample = upload(client, (SAMPLES / "sample-01.pdf").read_bytes())

    assert [r.status_code for r in first] == [201, 201, 201]
    assert refused.status_code == 429 and "3 uploads" in refused.json()["detail"]
    assert sample.status_code == 200
    assert len(app.api.requests) == 3


def test_only_actions_that_call_a_model_are_counted(settings) -> None:
    app = App(settings, reply(answer()))
    with app as client:
        upload(client, b"not an invoice")
        data = file(0)
        upload(client, data)
        upload(client, data)  # seen before
        client.get("/invoices")

    assert uses(settings.database_url) == 1


def test_a_visitor_gets_five_questions(settings) -> None:
    app = App(settings, *(Stream("Nothing.") for _ in range(5)))
    with app as client:
        answers = [client.post("/chat", json=QUESTION).status_code for _ in range(6)]

    assert answers == [200] * 5 + [429]
    assert len(app.api.requests) == 5


def test_a_new_visitor_id_does_not_get_round_the_address_limit(settings) -> None:
    limited = settings.model_copy(update={"ip_daily_questions": 2})
    app = App(limited, Stream("a"), Stream("b"), Stream("c"))

    def ask(client, address: str, forwarded: str = "") -> int:
        headers = {"X-Visitor-Id": str(uuid4()), "CF-Connecting-IP": address}
        headers["X-Forwarded-For"] = forwarded
        return client.post("/chat", headers=headers, json=QUESTION).status_code

    with app as client:
        answers = [
            ask(client, "203.0.113.7"),
            ask(client, "203.0.113.7", forwarded="198.51.100.1"),
            # What the caller writes in X-Forwarded-For changes nothing.
            ask(client, "203.0.113.7", forwarded="198.51.100.2"),
            ask(client, "203.0.113.8"),
        ]

    assert answers == [200, 200, 429, 200]


def test_addresses_are_stored_only_as_hashes(settings) -> None:
    with App(settings, Stream("a")) as client:
        client.post("/chat", headers={"CF-Connecting-IP": "203.0.113.7"}, json=QUESTION)

    with psycopg.connect(settings.database_url) as conn:
        stored = conn.execute("SELECT ip_hash FROM usage_events").fetchone()[0]
    assert len(stored) == 64 and "203.0.113.7" not in stored
    assert hash_ip("203.0.113.7", "a") != hash_ip("203.0.113.7", "b")
    assert hash_ip("2001:db8:1:2::1", "a") == hash_ip("2001:db8:1:2:ffff::9", "a")


def test_requests_arriving_together_cannot_pass_the_limit(settings) -> None:
    async def run() -> list:
        async with create_pool(settings.database_url) as pool:
            attempts = (
                take(pool, "upload", VISITOR, "hash", visitor_limit=3, ip_limit=10)
                for _ in range(12)
            )
            return await asyncio.gather(*attempts, return_exceptions=True)

    results = asyncio.run(run())

    assert sum(result is None for result in results) == 3
    assert sum(isinstance(result, QuotaExhausted) for result in results) == 9
    assert uses(settings.database_url) == 3


def test_nothing_is_counted_when_the_whole_app_is_out(settings) -> None:
    spent = settings.model_copy(update={"daily_request_limit": 0})
    with App(spent) as client:
        assert client.post("/chat", json=QUESTION).status_code == 429
        assert upload(client, file(0)).status_code == 429

    assert uses(settings.database_url) == 0


def test_only_the_uploader_can_delete(settings) -> None:
    with psycopg.connect(settings.database_url) as conn:
        seed_demo(conn)
    with App(settings, reply(answer())) as client:
        mine = upload(client, file(0)).json()["id"]
        sample = next(row for row in client.get("/invoices").json() if row["is_demo"])["id"]

        assert client.delete(f"/invoices/{mine}", headers=THEIRS).status_code == 404
        assert client.delete(f"/invoices/{sample}").status_code == 403
        assert client.get(f"/invoices/{mine}").status_code == 200
        assert client.delete(f"/invoices/{mine}").status_code == 204
        assert client.get(f"/invoices/{mine}").status_code == 404
        assert client.delete(f"/invoices/{mine}").status_code == 404

    with psycopg.connect(settings.database_url) as conn:
        # The call stays in the log without its invoice.
        assert conn.execute("SELECT invoice_id FROM llm_calls").fetchall() == [(None,)]


def test_the_browser_may_send_a_delete(settings) -> None:
    preflight = {"Origin": "http://localhost:3000", "Access-Control-Request-Method": "DELETE"}
    with App(settings) as client:
        response = client.options("/invoices/x", headers=preflight)

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("age", "kept"),
    [("23 hours", {"mine", "demo", "legacy"}), ("25 hours", {"demo", "legacy"})],
)
def test_uploads_are_deleted_after_a_day_when_the_app_starts(settings, age, kept) -> None:
    rows = [("mine", VISITOR, False), ("demo", OTHER_VISITOR, True), ("legacy", None, False)]
    with psycopg.connect(settings.database_url) as conn:
        for number, (vendor, visitor, demo) in enumerate(rows):
            conn.execute(
                "INSERT INTO invoices (file_sha256, vendor, status, source_kind, visitor_id, "
                "is_demo, created_at) VALUES (%s, %s, 'ok', 'image', %s, %s, "
                "now() - %s::interval)",
                (str(number) * 64, vendor, visitor, demo, age),
            )

    with App(settings):
        pass

    with psycopg.connect(settings.database_url) as conn:
        assert {row[0] for row in conn.execute("SELECT vendor FROM invoices")} == kept
