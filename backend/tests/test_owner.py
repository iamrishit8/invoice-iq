"""Owner mode: no personal limits and the whole call log, but no one else's invoices."""

from tests.conftest import OTHER_VISITOR, OWNER
from tests.fakes import Stream, reply
from tests.test_invoices import App, answer, upload
from tests.test_usage import QUESTION, file, uses

THEIRS = {"X-Visitor-Id": str(OTHER_VISITOR)}


def test_the_owner_has_no_personal_limits(settings) -> None:
    outcomes = [reply(answer(invoice_number=f"A-{n}")) for n in range(4)]
    app = App(settings, *outcomes, *(Stream("ok") for _ in range(6)))
    with app as client:
        client.headers.update(OWNER)
        uploads = [upload(client, file(n)).status_code for n in range(4)]
        questions = [client.post("/chat", json=QUESTION).status_code for _ in range(6)]

    assert uploads == [201] * 4 and questions == [200] * 6
    assert uses(settings.database_url) == 0


def test_the_apps_daily_limit_still_applies_to_the_owner(settings) -> None:
    spent = settings.model_copy(update={"daily_request_limit": 0})
    app = App(spent)
    with app as client:
        response = client.post("/invoices", headers=OWNER, files={"file": ("x.pdf", file(0))})

    assert response.status_code == 429
    assert app.api.requests == []


def test_the_owner_sees_every_call_but_not_other_peoples_invoices(settings) -> None:
    with App(settings, reply(answer())) as client:
        invoice = client.post(
            "/invoices", headers=THEIRS, files={"file": ("x.pdf", file(0))}
        ).json()
        log = client.get("/calls", headers=OWNER).json()["calls"]
        listed = client.get("/invoices", headers=OWNER).json()
        read = client.get(f"/invoices/{invoice['id']}", headers=OWNER)

    assert len(log) == 1
    assert (listed, read.status_code) == ([], 404)
