"""Applies the .sql files in backend/migrations that have not run yet.

Usage, from backend/: uv run python -m app.migrate
"""

from pathlib import Path

import psycopg

from app.config import get_settings

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def pending_migrations(applied: set[str], directory: Path = MIGRATIONS_DIR) -> list[Path]:
    return [path for path in sorted(directory.glob("*.sql")) if path.name not in applied]


def migrate(database_url: str) -> list[str]:
    ran = []
    # One transaction: if any file fails, none of this run is kept.
    with psycopg.connect(database_url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
        applied = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for path in pending_migrations(applied):
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            ran.append(path.name)
    return ran


if __name__ == "__main__":
    print("applied:", migrate(get_settings().database_url) or "nothing new")
