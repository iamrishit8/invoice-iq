from collections.abc import Iterator

import psycopg
import pytest

from app.config import Settings
from app.migrate import migrate

# A separate database on the local Postgres (docker compose up -d db).
SERVER = "postgresql://invoiceiq:invoiceiq@localhost:5432"
TEST_DATABASE = f"{SERVER}/invoiceiq_test"
TEST_READER = "postgresql://invoiceiq_reader:invoiceiq_reader@localhost:5432/invoiceiq_test"
ACCESS_CODE = "test-code"


@pytest.fixture(scope="session")
def test_database() -> str:
    with psycopg.connect(f"{SERVER}/invoiceiq", autocommit=True) as conn:
        conn.execute("DROP DATABASE IF EXISTS invoiceiq_test WITH (FORCE)")
        conn.execute("CREATE DATABASE invoiceiq_test")
    migrate(TEST_DATABASE, TEST_READER)
    return TEST_DATABASE


@pytest.fixture
def settings(test_database: str) -> Iterator[Settings]:
    with psycopg.connect(test_database) as conn:
        conn.execute("TRUNCATE invoices, line_items, llm_calls CASCADE")
    yield Settings(
        _env_file=None,
        database_url=test_database,
        database_readonly_url=TEST_READER,
        access_code=ACCESS_CODE,
    )
