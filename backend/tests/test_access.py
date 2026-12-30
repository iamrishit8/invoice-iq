import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import ModelInfo
from app.main import create_app
from tests.conftest import ACCESS_CODE, HEADERS, OWNER
from tests.fakes import FakeAPI, client

ORIGIN = "http://localhost:3000"


def app_client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings, client(FakeAPI(), [], fake=ModelInfo())))


def test_a_visitor_needs_no_access_code(settings: Settings) -> None:
    with app_client(settings) as api:
        assert api.get("/invoices", headers=HEADERS).status_code == 200
        # An empty code is the same as none.
        assert api.get("/invoices", headers=HEADERS | {"X-Access-Code": ""}).status_code == 200


def test_a_wrong_code_is_refused_rather_than_ignored(settings: Settings) -> None:
    wrong = HEADERS | {"X-Access-Code": "wrong"}
    with app_client(settings) as api:
        assert api.get("/invoices", headers=wrong).status_code == 401
        assert api.post("/chat", headers=wrong, json={}).status_code == 401
        assert api.get("/health").status_code == 200


@pytest.mark.parametrize("visitor", [None, "", "not-a-uuid", "0" * 32])
def test_a_request_needs_a_usable_visitor_id(settings: Settings, visitor: str | None) -> None:
    headers = {} if visitor is None else {"X-Visitor-Id": visitor}
    with app_client(settings) as api:
        assert api.get("/invoices", headers=headers).status_code == 400
        assert api.post("/chat", headers=headers, json={}).status_code == 400


def test_the_owner_may_read_without_a_visitor_id_but_not_upload(settings: Settings) -> None:
    code = {"X-Access-Code": ACCESS_CODE}
    with app_client(settings) as api:
        assert api.get("/invoices", headers=code).status_code == 200
        file = {"file": ("x.pdf", b"%PDF-", "application/pdf")}
        assert api.post("/invoices", headers=code, files=file).status_code == 400


def test_only_the_frontend_may_call_from_a_browser(settings: Settings) -> None:
    preflight = {"Access-Control-Request-Method": "GET"}
    with app_client(settings) as api:
        allowed = api.options("/invoices", headers=preflight | {"Origin": ORIGIN})
        refused = api.options("/invoices", headers=preflight | {"Origin": "https://evil.example"})
        # The page has to be able to read the 401 to say the code is wrong.
        unauthorised = api.get("/invoices", headers={"Origin": ORIGIN, "X-Access-Code": "no"})

    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in refused.headers
    assert unauthorised.headers["access-control-allow-origin"] == ORIGIN


def test_without_a_code_set_there_is_no_owner_mode(settings: Settings) -> None:
    open_to_all = settings.model_copy(update={"access_code": Settings(_env_file=None).access_code})

    with app_client(open_to_all) as api:
        assert api.get("/invoices", headers=HEADERS).status_code == 200
        assert api.get("/invoices", headers=OWNER).status_code == 401
