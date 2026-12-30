import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm import ModelInfo
from app.main import create_app
from tests.conftest import ACCESS_CODE, HEADERS
from tests.fakes import FakeAPI, client

ORIGIN = "http://localhost:3000"


def app_client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings, client(FakeAPI(), [], fake=ModelInfo())))


@pytest.mark.parametrize("headers", [{}, {"X-Access-Code": "wrong"}])
def test_requests_without_the_access_code_are_refused(settings: Settings, headers: dict) -> None:
    with app_client(settings) as api:
        assert api.get("/invoices", headers=headers).status_code == 401
        assert api.post("/chat", headers=headers, json={}).status_code == 401
        assert api.get("/health").status_code == 200


def test_the_access_code_lets_a_request_through(settings: Settings) -> None:
    with app_client(settings) as api:
        response = api.get("/invoices", headers=HEADERS)

    assert response.status_code == 200


@pytest.mark.parametrize("visitor", [None, "", "not-a-uuid", "0" * 32])
def test_a_request_needs_a_usable_visitor_id(settings: Settings, visitor: str | None) -> None:
    headers = {"X-Access-Code": ACCESS_CODE}
    if visitor is not None:
        headers["X-Visitor-Id"] = visitor
    with app_client(settings) as api:
        assert api.get("/invoices", headers=headers).status_code == 400


def test_only_the_frontend_may_call_from_a_browser(settings: Settings) -> None:
    preflight = {"Access-Control-Request-Method": "GET"}
    with app_client(settings) as api:
        allowed = api.options("/invoices", headers=preflight | {"Origin": ORIGIN})
        refused = api.options("/invoices", headers=preflight | {"Origin": "https://evil.example"})
        # The page has to be able to read the 401 to say the code is wrong.
        unauthorised = api.get("/invoices", headers={"Origin": ORIGIN})

    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in refused.headers
    assert unauthorised.headers["access-control-allow-origin"] == ORIGIN


def test_the_server_does_not_start_without_an_access_code(settings: Settings) -> None:
    unprotected = settings.model_copy(update={"access_code": Settings(_env_file=None).access_code})

    with pytest.raises(RuntimeError, match="ACCESS_CODE"), app_client(unprotected):
        pass
