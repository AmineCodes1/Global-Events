"""Print a small DuckDB report over ADLS Parquet files."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

import duckdb
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

QUERIES = [
    (
        "Flights per continent",
        """
        SELECT continent, count(*) AS records
        FROM read_parquet('az://{account}.blob.core.windows.net/silver/opensky/dt=*/hour=*/*.parquet')
        GROUP BY 1 ORDER BY 2 DESC
    """,
    ),
    (
        "Largest earthquakes",
        """
        SELECT id, mag, place, to_timestamp(event_time_epoch_ms / 1000) AS event_time
        FROM read_parquet('az://{account}.blob.core.windows.net/silver/usgs/dt=*/hour=*/*.parquet')
        ORDER BY mag DESC LIMIT 10
    """,
    ),
    (
        "Fire hotspots",
        """
        SELECT round(latitude) AS lat, round(longitude) AS lon,
               count(*) AS detections, round(sum(frp)) AS total_frp
        FROM read_parquet('az://{account}.blob.core.windows.net/silver/firms/dt=*/hour=*/*.parquet')
        GROUP BY 1, 2 ORDER BY detections DESC LIMIT 15
    """,
    ),
]

ROOT = Path(__file__).resolve().parents[1]


def print_table(
    console: Console,
    title: str,
    rows: list[tuple[object, ...]],
    columns: list[str],
) -> None:
    table = Table(title=title)
    for column in columns:
        table.add_column(column)
    for row in rows:
        table.add_row(*(str(value) if value is not None else "" for value in row))
    console.print(table)


def run_queries(
    connection: duckdb.DuckDBPyConnection,
    console: Console,
    queries: list[tuple[str, str]],
) -> bool:
    had_error = False
    for title, query in queries:
        try:
            result = connection.execute(query)
            rows = result.fetchall()
            description = result.description or []
            print_table(console, title, rows, [column[0] for column in description])
        except duckdb.Error as exc:
            had_error = True
            console.print(f"[yellow]{title}: unavailable ({exc})[/yellow]")
    return had_error


def local_queries(root: Path) -> list[tuple[str, str]]:
    root_path = root.as_posix().replace("'", "''")
    local_patterns = [
        ("Flights per continent", "silver/opensky"),
        ("Largest earthquakes", "silver/usgs"),
        ("Fire hotspots", "silver/firms"),
    ]
    sql_by_title = [query for _, query in QUERIES]
    return [
        (
            title,
            query.replace(
                f"az://{{account}}.blob.core.windows.net/{relative_path}/dt=*/hour=*/*.parquet",
                f"{root_path}/{relative_path}/dt=*/hour=*/*.parquet",
            ),
        )
        for (title, relative_path), query in zip(
            local_patterns, sql_by_title, strict=True
        )
    ]


def download_silver(account: str, destination: Path) -> None:
    for filesystem in ("silver",):
        target = destination / filesystem
        target.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "az",
                "storage",
                "fs",
                "file",
                "download-batch",
                "--account-name",
                account,
                "--source",
                filesystem,
                "--destination",
                str(target),
                "--auth-mode",
                "login",
            ],
            check=True,
        )


def configure_azure_secret(
    connection: duckdb.DuckDBPyConnection,
    account: str,
    tenant_id: str,
    client_id: str,
    client_secret: str,
) -> None:
    connection.execute(
        "CREATE SECRET lake (TYPE AZURE, PROVIDER SERVICE_PRINCIPAL, "
        "TENANT_ID ?, CLIENT_ID ?, CLIENT_SECRET ?, ACCOUNT_NAME ?)",
        [tenant_id, client_id, client_secret, account],
    )


def main() -> int:
    load_dotenv(ROOT / "docker" / ".env")
    account = os.environ.get("AZURE_STORAGE_ACCOUNT")
    tenant_id = os.environ.get("AZURE_TENANT_ID")
    client_id = os.environ.get("AZURE_CLIENT_ID")
    client_secret = os.environ.get("AZURE_CLIENT_SECRET")
    if not all((account, tenant_id, client_id, client_secret)):
        print(
            "Set AZURE_STORAGE_ACCOUNT, AZURE_TENANT_ID, AZURE_CLIENT_ID, "
            "and AZURE_CLIENT_SECRET."
        )
        return 1
    if not re.fullmatch(r"[a-z0-9]{3,24}", account):
        print("AZURE_STORAGE_ACCOUNT is not a valid Azure storage account name.")
        return 1

    connection = duckdb.connect()
    console = Console()
    try:
        try:
            connection.execute("INSTALL azure")
            connection.execute("LOAD azure")
            configure_azure_secret(
                connection, account, tenant_id, client_id, client_secret
            )
            direct_queries = [
                (title, query.format(account=account)) for title, query in QUERIES
            ]
            if run_queries(connection, console, direct_queries):
                raise RuntimeError("One or more direct Azure reads failed.")
        except Exception:
            console.print(
                "[yellow]Direct Azure read unavailable; "
                "trying Azure CLI download fallback.[/yellow]"
            )
            try:
                with tempfile.TemporaryDirectory(prefix="lake-report-") as temp_dir:
                    local_root = Path(temp_dir)
                    download_silver(account, local_root)
                    run_queries(connection, console, local_queries(local_root))
            except (OSError, subprocess.CalledProcessError) as fallback_error:
                console.print(f"[red]Azure CLI fallback failed: {fallback_error}[/red]")
                return 1
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
