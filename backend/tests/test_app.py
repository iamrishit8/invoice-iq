from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def test_health() -> None:
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_key_is_hidden_when_settings_are_printed() -> None:
    settings = Settings(_env_file=None, openrouter_api_key="not-a-real-key")

    assert "not-a-real-key" not in repr(settings)
