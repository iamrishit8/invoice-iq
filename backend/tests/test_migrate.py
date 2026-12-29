from pathlib import Path

from app.migrate import pending_migrations


def test_pending_migrations_are_ordered_and_skip_applied(tmp_path: Path) -> None:
    for name in ("002_b.sql", "001_a.sql", "003_c.sql"):
        (tmp_path / name).touch()

    pending = pending_migrations({"001_a.sql"}, tmp_path)

    assert [path.name for path in pending] == ["002_b.sql", "003_c.sql"]
