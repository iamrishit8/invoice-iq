import json

import psycopg
from fastapi.testclient import TestClient

from app.db import create_pool, record_call
from app.llm import LLMClient, ModelInfo
from app.main import create_app
from tests.conftest import ACCESS_CODE
from tests.fakes import FakeAPI, http_error, reply
from tests.helpers import pdf_bytes

LINES = ["TAX INVOICE  Acme Traders  Invoice A-1  Date 03/11/2026  Total 1180.00"] * 3


def answer(**changes) -> str:
    invoice = dict(
        vendor="Acme Traders",
        invoice_number="A-1",
        invoice_date="2026-11-03",
        currency="INR",
        subtotal=1000,
        tax=180,
        other_charges=None,
        total=1180,
        line_items=[{"description": "Paper", "quantity": 4, "unit_price": 250, "amount": 1000}],
    )
    return json.dumps(invoice | changes)


class App:
    """The real app and database, with a fake model."""

    def __init__(self, settings, *outcomes) -> None:
        self.api = FakeAPI(*outcomes)
        self.settings = settings

    def __enter__(self) -> TestClient:
        # The recorder needs a pool of its own: the app's pool opens during startup.
        async def record(call):
            async with create_pool(self.settings.database_url) as pool:
                return await record_call(pool, call)

        llm = LLMClient(["fake:free"], {"fake:free": ModelInfo()}, self.api, record)
        headers = {"X-Access-Code": ACCESS_CODE}
        self.client = TestClient(create_app(self.settings, llm), headers=headers)
        return self.client.__enter__()

    def __exit__(self, *error) -> None:
        self.client.__exit__(*error)


def upload(client: TestClient, data: bytes):
    return client.post("/invoices", files={"file": ("invoice.pdf", data, "application/pdf")})


def test_a_valid_extraction_is_saved_and_logged(settings) -> None:
    with App(settings, reply(answer())) as client:
        response = upload(client, pdf_bytes(LINES))
        invoice = client.get(f"/invoices/{response.json()['id']}").json()

    assert response.status_code == 201
    assert (invoice["status"], invoice["total"]) == ("ok", "1180.00")
    assert invoice["line_items"][0]["description"] == "Paper"
    with psycopg.connect(settings.database_url) as conn:
        row = conn.execute("SELECT status, input_tokens, invoice_id FROM llm_calls").fetchone()
    assert (row[0], row[1], str(row[2])) == ("ok", 100, invoice["id"])


def test_the_same_file_twice_makes_one_llm_call(settings) -> None:
    app = App(settings, reply(answer()))
    with app as client:
        data = pdf_bytes(LINES)
        first, second = upload(client, data), upload(client, data)

    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    assert len(app.api.requests) == 1


def test_invalid_model_output_saves_nothing(settings) -> None:
    with App(settings, reply("I cannot read this"), http_error(500)) as client:
        response = upload(client, pdf_bytes(LINES))
        saved = client.get("/invoices").json()

    assert response.status_code == 502
    assert saved == []


def test_a_wrong_total_is_flagged_and_can_be_corrected(settings) -> None:
    with App(settings, reply(answer(total=1500))) as client:
        invoice = upload(client, pdf_bytes(LINES)).json()
        flagged = client.get("/invoices", params={"status": "needs_review"}).json()
        fixed = client.patch(f"/invoices/{invoice['id']}", json={"total": 1180}).json()
        client.patch(f"/invoices/{invoice['id']}", json={"line_items": None}).raise_for_status()
        rejected = client.patch(f"/invoices/{invoice['id']}", json={"status": "ok"})

    assert invoice["review_reasons"] == ["total_mismatch"]
    assert [row["id"] for row in flagged] == [invoice["id"]]
    assert (fixed["status"], fixed["review_reasons"], fixed["total"]) == ("reviewed", [], "1180.00")
    assert len(fixed["line_items"]) == 1
    assert rejected.status_code == 422


def test_a_second_copy_of_an_invoice_is_flagged(settings) -> None:
    with App(settings, reply(answer()), reply(answer())) as client:
        upload(client, pdf_bytes(LINES))
        copy = upload(client, pdf_bytes([*LINES, "duplicate copy"])).json()

    assert copy["review_reasons"] == ["possible_duplicate"]


def test_a_file_that_is_not_an_invoice_type_is_refused(settings) -> None:
    app = App(settings)
    with app as client:
        response = upload(client, b"just text")

    assert response.status_code == 400
    assert app.api.requests == []
