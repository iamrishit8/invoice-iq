"""The demo invoices: loaded without a model, seen by everyone, changed by nobody."""

import hashlib
import json
from pathlib import Path

import psycopg
import pytest

from app.seed import DEMO_DIR, seed_demo
from evals.make_samples import SAMPLES
from tests.conftest import OTHER_VISITOR, VISITOR
from tests.test_invoices import App, upload
from tests.test_tools import call

PUBLIC = Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples"
SAVED_ANSWERS = PUBLIC.parents[1] / "src" / "lib" / "saved-answers.json"
THEIRS = {"X-Visitor-Id": str(OTHER_VISITOR)}


def seed(database_url: str) -> None:
    with psycopg.connect(database_url) as conn:
        seed_demo(conn)


def test_every_sample_has_a_saved_result_for_its_exact_file() -> None:
    saved = [json.loads(path.read_text()) for path in sorted(DEMO_DIR.glob("*.json"))]

    assert [entry["file"] for entry in saved] == [p.name for p in sorted(SAMPLES.glob("*.pdf"))]
    for entry in saved:
        data = (SAMPLES / entry["file"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        # The copy the browser offers must be the same file, or uploading it would cost a call.
        assert (PUBLIC / entry["file"]).read_bytes() == data


def test_seeding_twice_adds_nothing_and_everyone_sees_the_samples(settings) -> None:
    seed(settings.database_url)
    seed(settings.database_url)

    with App(settings) as client:
        mine = client.get("/invoices").json()
        theirs = client.get("/invoices", headers=THEIRS).json()
        flagged = client.get("/invoices", params={"status": "needs_review"}).json()

    assert len(mine) == 5 and mine == theirs
    assert all(row["is_demo"] for row in mine)
    assert [row["invoice_number"] for row in flagged] == ["DE-2410"]
    with psycopg.connect(settings.database_url) as conn:
        assert conn.execute("SELECT count(*) FROM line_items").fetchone() == (9,)


def test_uploading_a_sample_uses_the_saved_result(settings) -> None:
    seed(settings.database_url)
    app = App(settings)
    with app as client:
        response = upload(client, (SAMPLES / "sample-01.pdf").read_bytes())

    assert response.status_code == 200
    assert (response.json()["is_demo"], response.json()["invoice_number"]) == (True, "SPM-101")
    assert app.api.requests == []


def test_a_sample_cannot_be_changed(settings) -> None:
    seed(settings.database_url)
    with App(settings) as client:
        invoice = client.get("/invoices").json()[0]
        url = f"/invoices/{invoice['id']}"
        refused = client.patch(url, json={"total": 1})
        after = client.get(url).json()

    assert refused.status_code == 403
    assert (after["total"], after["status"]) == (invoice["total"], invoice["status"])


@pytest.mark.parametrize("visitor", [VISITOR, OTHER_VISITOR])
def test_the_chat_tools_count_the_samples_for_everyone(settings, visitor) -> None:
    seed(settings.database_url)

    assert call(settings, "list_invoices", {}, visitor)["total_matching"] == 5


def test_a_hidden_row_holding_a_sample_does_not_block_or_become_the_sample(settings) -> None:
    """Somebody uploaded a sample before visitors existed."""
    entry = json.loads((DEMO_DIR / "sample-01.json").read_text())
    with psycopg.connect(settings.database_url) as conn:
        conn.execute(
            "INSERT INTO invoices (file_sha256, vendor, status, source_kind) "
            "VALUES (%s, 'Old upload', 'reviewed', 'pdf_text')",
            (entry["sha256"],),
        )

    seed(settings.database_url)

    with psycopg.connect(settings.database_url) as conn:
        rows = conn.execute(
            "SELECT vendor, is_demo FROM invoices WHERE file_sha256 = %s ORDER BY is_demo",
            (entry["sha256"],),
        ).fetchall()
    assert rows == [("Old upload", False), ("Sample Paper Mart", True)]


def test_the_saved_answers_still_match_what_the_tools_return(settings) -> None:
    """They are replayed as recorded, so they must not drift from the demo invoices."""
    seed(settings.database_url)
    answers = json.loads(SAVED_ANSWERS.read_text())
    ran = [part for answer in answers for part in answer["parts"] if part["type"] == "tool"]

    assert ran
    for part in ran:
        output = call(settings, part["name"], part["input"], VISITOR)
        assert without_ids(output) == without_ids(part["output"])


def without_ids(value):
    """Ids and save times differ from one database to the next."""
    if isinstance(value, dict):
        return {k: without_ids(v) for k, v in value.items() if k not in ("id", "created_at")}
    if isinstance(value, list):
        return [without_ids(item) for item in value]
    return value
