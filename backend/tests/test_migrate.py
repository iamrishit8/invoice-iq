from pathlib import Path

import psycopg

from app.migrate import MIGRATIONS_DIR, migrate, pending_migrations
from tests.conftest import SERVER, TEST_READER


def test_pending_migrations_are_ordered_and_skip_applied(tmp_path: Path) -> None:
    for name in ("002_b.sql", "001_a.sql", "003_c.sql"):
        (tmp_path / name).touch()

    pending = pending_migrations({"001_a.sql"}, tmp_path)

    assert [path.name for path in pending] == ["002_b.sql", "003_c.sql"]


def test_the_visitor_migration_keeps_the_rows_a_live_database_holds(test_database: str) -> None:
    name = "invoiceiq_migration_test"
    database = f"{SERVER}/{name}"
    reader = TEST_READER.rsplit("/", 1)[0] + f"/{name}"
    with psycopg.connect(f"{SERVER}/invoiceiq", autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {name}")
    # As the live database is now: two migrations applied, and data in every table.
    with psycopg.connect(database) as conn:
        conn.execute("CREATE TABLE schema_migrations (name text PRIMARY KEY)")
        for path in sorted(MIGRATIONS_DIR.glob("00[12]_*.sql")):
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))
        for digit in "12":
            conn.execute(
                "INSERT INTO invoices (file_sha256, vendor, total, status, source_kind) "
                "VALUES (%s, 'Old', 10, 'ok', 'image')",
                (digit * 64,),
            )
        conn.execute("INSERT INTO line_items (invoice_id, position) SELECT id, 1 FROM invoices")
        conn.execute(
            "INSERT INTO llm_calls (purpose, model, prompt_version, latency_ms, status) "
            "VALUES ('extract', 'm:free', 'v', 1, 'ok')"
        )

    applied = migrate(database, reader)

    assert applied[0] == "003_visitors.sql"
    with psycopg.connect(database) as conn:
        old = conn.execute(
            "SELECT count(*), count(visitor_id) FROM invoices WHERE vendor = 'Old' AND NOT is_demo"
        ).fetchone()
        assert old == (2, 0)
        items = "SELECT count(*) FROM line_items JOIN invoices i ON i.id = invoice_id"
        assert conn.execute(f"{items} WHERE i.vendor = 'Old'").fetchone() == (2,)
        assert conn.execute("SELECT count(visitor_id), count(*) FROM llm_calls").fetchone() == (
            0,
            1,
        )
    assert migrate(database, reader) == []
