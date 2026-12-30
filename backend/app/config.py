from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Settings from environment variables, with backend/.env as the local fallback."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str = "postgresql://invoiceiq:invoiceiq@localhost:5432/invoiceiq"
    # The same database, as the read-only user that the chat tools connect with.
    database_readonly_url: str = (
        "postgresql://invoiceiq_reader:invoiceiq_reader@localhost:5432/invoiceiq"
    )
    # SecretStr shows as ******** if the settings object is ever printed or logged.
    openrouter_api_key: SecretStr = SecretStr("")
    llm_default_model: str = ""
    llm_backup_models: str = ""  # comma separated, tried in order
    # Optional owner mode: a request with this code has no personal limits and sees every call
    # in the log. Left empty, there is no owner mode and everyone is a visitor.
    access_code: SecretStr = SecretStr("")
    # The one address whose pages may call the API from a browser.
    frontend_origin: str = "http://localhost:3000"

    # How many of the day's requests uploads and chat may use.
    daily_request_limit: int = 40
    # Visitors stop when the whole account has this many requests left, wherever they went.
    quota_reserve: int = 10

    # What one browser, and one network address, may use in a day. Only actions that will call
    # a model count, so the samples and repeat uploads are free.
    visitor_daily_uploads: int = 3
    visitor_daily_questions: int = 5
    ip_daily_uploads: int = 10
    ip_daily_questions: int = 20
    # The header in which the host's proxy states the caller's address. Render's Cloudflare edge
    # sets this one and refuses a request that arrives with its own. Never X-Forwarded-For,
    # whose first entry is whatever the caller sent.
    client_ip_header: str = "CF-Connecting-IP"
    # The key for hashing addresses. Left empty, it is derived from the database URL, which holds
    # a password and is set wherever the app runs.
    ip_hash_secret: SecretStr = SecretStr("")

    @property
    def llm_models(self) -> list[str]:
        names = [self.llm_default_model, *self.llm_backup_models.split(",")]
        return list(dict.fromkeys(name.strip() for name in names if name.strip()))

    @model_validator(mode="after")
    def only_free_models(self) -> "Settings":
        paid = [name for name in self.llm_models if not name.endswith(":free")]
        if paid:
            raise ValueError(f"only ':free' models are allowed, got: {', '.join(paid)}")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
