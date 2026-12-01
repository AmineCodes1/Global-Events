"""Initialize the integration-test database from the production SQL scripts."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
INIT_SQL = ROOT / "docker" / "postgres" / "init"


def main() -> None:
    load_dotenv(ROOT / "docker" / ".env")
    password = os.environ["PG_ADMIN_PASSWORD"]
    with psycopg.connect(
        host=os.environ.get("PG_TEST_HOST", "localhost"),
        port=int(os.environ.get("PG_TEST_PORT", "5432")),
        dbname=os.environ.get("PG_ADMIN_DB", "events"),
        user=os.environ.get("PG_ADMIN_USER", "postgres"),
        password=password,
        connect_timeout=10,
        autocommit=True,
    ) as connection:
        with connection.cursor() as cursor:
            for name in ("01_schema.sql", "02_functions.sql"):
                cursor.execute((INIT_SQL / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
