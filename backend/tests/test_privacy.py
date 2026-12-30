"""One visitor must not see, change or reach another's invoices, by any route."""

import json

import psycopg
import pytest

from tests.conftest import OTHER_VISITOR, VISITOR
from tests.fakes import Stream, reply
from tests.helpers import pdf_bytes
from tests.test_invoices import LINES, App, answer, upload
from tests.test_tools import call

THEIRS = {"X-Visitor-Id": str(OTHER_VISITOR)}


def legacy_row(database_url: str) -> str:
    """A row saved before visitors existed."""
    with psycopg.connect(database_url) as conn:
        row = conn.execute(
            "INSERT INTO invoices (file_sha256, vendor, invoice_date, currency, total, status, "
            "source_kind) VALUES (%s, 'Legacy Traders', '2026-11-01', 'INR', 55, 'ok', 'image') "
            "RETURNING id",
            ("9" * 64,),
        ).fetchone()
        conn.execute(
            "INSERT INTO line_items (invoice_id, position, amount) VALUES (%s, 1, 55)", (row[0],)
        )
    return str(row[0])


def test_another_visitor_cannot_list_read_or_change_an_upload(settings) -> None:
    with App(settings, reply(answer())) as client:
        invoice = upload(client, pdf_bytes(LINES)).json()
        url = f"/invoices/{invoice['id']}"

        assert client.get("/invoices", headers=THEIRS).json() == []
        assert client.get("/invoices?status=ok", headers=THEIRS).json() == []
        assert client.get(url, headers=THEIRS).status_code == 404
        assert client.patch(url, headers=THEIRS, json={"total": 1}).status_code == 404
        assert client.patch(url, headers=THEIRS, json={"line_items": []}).status_code == 404
        unchanged = client.get(url).json()

    assert (unchanged["total"], len(unchanged["line_items"])) == ("1180.00", 1)


def test_the_same_file_from_two_visitors_is_two_separate_invoices(settings) -> None:
    app = App(settings, reply(answer()), reply(answer()))
    with app as client:
        data = pdf_bytes(LINES)
        mine = upload(client, data)
        theirs = client.post(
            "/invoices", headers=THEIRS, files={"file": ("x.pdf", data, "application/pdf")}
        )

    assert (mine.status_code, theirs.status_code) == (201, 201)
    assert mine.json()["id"] != theirs.json()["id"]
    # A duplicate flag would tell them that somebody else has this invoice.
    assert theirs.json()["review_reasons"] == []
    assert len(app.api.requests) == 2


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("sum_spend", {}),
        ("sum_spend", {"vendor": "Acme", "group_by": "vendor", "date_from": "2000-01-01"}),
        ("list_invoices", {}),
        ("list_invoices", {"status": "ok", "vendor": "Acme"}),
    ],
)
def test_no_chat_tool_reaches_another_visitor(settings, name, arguments) -> None:
    with App(settings, reply(answer())) as client:
        upload(client, pdf_bytes(LINES))
    legacy_row(settings.database_url)

    result = call(settings, name, arguments, OTHER_VISITOR)

    assert "Acme" not in json.dumps(result)
    assert "Legacy" not in json.dumps(result)
    assert not result.get("totals") and not result.get("invoices") and not result.get("groups")
    assert result.get("undated_invoices_not_counted", 0) == 0


def test_get_invoice_refuses_another_visitors_id(settings) -> None:
    with App(settings, reply(answer())) as client:
        invoice_id = upload(client, pdf_bytes(LINES)).json()["id"]
    arguments = {"invoice_id": invoice_id}

    assert "error" in call(settings, "get_invoice", arguments, OTHER_VISITOR)
    assert call(settings, "get_invoice", arguments, VISITOR)["vendor"] == "Acme Traders"


def test_chat_over_http_answers_from_the_callers_rows_only(settings) -> None:
    outcomes = (reply(answer()), Stream(calls=[("list_invoices", "{}")]), Stream("None."))
    app = App(settings, *outcomes)
    with app as client:
        upload(client, pdf_bytes(LINES))
        question = {"role": "user", "parts": [{"type": "text", "text": "List everything"}]}
        client.post("/chat", headers=THEIRS, json={"messages": [question]}).raise_for_status()

    assert "Acme" not in json.dumps(app.api.requests[-1]["messages"])


def test_rows_from_before_visitors_are_hidden_from_everyone_and_kept(settings) -> None:
    invoice_id = legacy_row(settings.database_url)
    with App(settings) as client:
        assert client.get("/invoices").json() == []
        assert client.get(f"/invoices/{invoice_id}").status_code == 404
        assert client.patch(f"/invoices/{invoice_id}", json={"total": 1}).status_code == 404

    assert "error" in call(settings, "get_invoice", {"invoice_id": invoice_id}, VISITOR)
    with psycopg.connect(settings.database_url) as conn:
        assert conn.execute("SELECT total FROM invoices").fetchall() == [(55,)]


@pytest.mark.parametrize("setting", [None, "", str(OTHER_VISITOR)])
def test_row_level_security_hides_rows_even_without_a_filter(settings, setting) -> None:
    with App(settings, reply(answer())) as client:
        upload(client, pdf_bytes(LINES))
    legacy_row(settings.database_url)

    with psycopg.connect(settings.database_readonly_url) as conn:
        if setting is not None:
            conn.execute("SELECT set_config('app.visitor_id', %s, true)", (setting,))
        assert conn.execute("SELECT * FROM invoices").fetchall() == []
        assert conn.execute("SELECT * FROM line_items").fetchall() == []


def test_row_level_security_shows_a_visitor_their_own_rows(settings) -> None:
    with App(settings, reply(answer())) as client:
        upload(client, pdf_bytes(LINES))
    legacy_row(settings.database_url)

    with psycopg.connect(settings.database_readonly_url) as conn:
        conn.execute("SELECT set_config('app.visitor_id', %s, true)", (str(VISITOR),))
        assert conn.execute("SELECT vendor FROM invoices").fetchall() == [("Acme Traders",)]
        assert len(conn.execute("SELECT * FROM line_items").fetchall()) == 1


def test_a_visitor_sees_only_their_own_calls(settings) -> None:
    with App(settings, reply(answer())) as client:
        upload(client, pdf_bytes(LINES))
        mine = client.get("/calls").json()["calls"]
        theirs = client.get("/calls", headers=THEIRS).json()["calls"]

    assert (len(mine), theirs) == (1, [])
