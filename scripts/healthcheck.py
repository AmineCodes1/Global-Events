"""Check local platform endpoints and database connectivity."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def check(name: str, callback: Callable[[], str], *, optional: bool = False) -> bool:
    try:
        result = callback()
        if result.startswith("skipped") and optional:
            print(f"[SKIP] {name}: {result}")
            return True
        print(f"[OK] {name}: {result}")
        return True
    except Exception as exc:
        print(f"[FAIL] {name}: {exc}")
        return False


def nifi() -> str:
    response = requests.get(
        "https://localhost:8443/nifi",
        verify=False,
        timeout=10,
    )
    response.raise_for_status()
    return "reachable"


def grafana() -> str:
    response = requests.get("http://localhost:3000/api/health", timeout=10)
    response.raise_for_status()
    return response.json().get("database", "reachable")


def postgres() -> str:
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("psycopg is required") from exc
    password = os.environ.get("PG_ADMIN_PASSWORD", "")
    with psycopg.connect(
        host="localhost",
        port=5432,
        dbname="events",
        user=os.environ.get("PG_ADMIN_USER", "postgres"),
        password=password,
        connect_timeout=5,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM information_schema.tables")
            count = cursor.fetchone()[0]
    return f"{count} tables"


def adls() -> str:
    account = os.environ.get("AZURE_STORAGE_ACCOUNT")
    if not account:
        return "skipped (AZURE_STORAGE_ACCOUNT not set)"
    import subprocess

    subprocess.run(
        [
            "az",
            "storage",
            "fs",
            "list",
            "--account-name",
            account,
            "--auth-mode",
            "login",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return "containers reachable"


def function_app() -> str:
    url = os.environ.get("ALERT_FUNCTION_URL")
    key = os.environ.get("ALERT_FUNCTION_KEY")
    if not url:
        return "skipped (ALERT_FUNCTION_URL not set)"
    headers = {"x-functions-key": key} if key else {}
    response = requests.get(url, headers=headers, timeout=10)
    if response.status_code in {401, 403, 404, 405}:
        return "reachable (POST endpoint; check the Function key if unauthorized)"
    response.raise_for_status()
    return f"reachable (HTTP {response.status_code})"


def main() -> int:
    load_dotenv(ROOT / "docker" / ".env")
    checks = [
        check("NiFi", nifi),
        check("Postgres", postgres),
        check("Grafana", grafana),
        check("ADLS", adls, optional=True),
        check("Azure Function", function_app, optional=True),
    ]
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
