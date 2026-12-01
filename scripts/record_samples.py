"""Record small sample responses from the configured public APIs."""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"


def opensky_states() -> dict[str, Any]:
    token_url = os.environ.get(
        "OPENSKY_TOKEN_URL",
        "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token",
    )
    client_id = os.environ["OPENSKY_CLIENT_ID"]
    client_secret = os.environ["OPENSKY_CLIENT_SECRET"]
    token_response = requests.post(
        token_url,
        data={"grant_type": "client_credentials"},
        auth=(client_id, client_secret),
        timeout=30,
    )
    token_response.raise_for_status()
    token = token_response.json()["access_token"]

    base_url = os.environ.get("OPENSKY_BASE_URL", "https://opensky-network.org/api")
    response = requests.get(
        f"{base_url}/states/all",
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("states"):
        payload["states"] = payload["states"][:3000]
    return payload


def usgs_feed() -> dict[str, Any]:
    base_url = os.environ.get(
        "USGS_BASE_URL",
        "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary",
    )
    response = requests.get(f"{base_url}/all_hour.geojson", timeout=30)
    response.raise_for_status()
    return response.json()


def firms_world(max_rows: int = 2000) -> str:
    base_url = os.environ.get(
        "FIRMS_BASE_URL",
        "https://firms.modaps.eosdis.nasa.gov/api/area/csv",
    )
    map_key = os.environ["FIRMS_MAP_KEY"]
    try:
        response = requests.get(
            f"{base_url}/{map_key}/VIIRS_SNPP_NRT/world/1",
            timeout=60,
        )
        response.raise_for_status()
    except requests.RequestException:
        raise RuntimeError(
            "FIRMS sample request failed; check MAP_KEY and endpoint."
        ) from None
    reader = csv.DictReader(io.StringIO(response.text))
    rows = list(reader)
    if not reader.fieldnames or not {"latitude", "longitude"}.issubset(
        reader.fieldnames
    ):
        raise RuntimeError(
            "FIRMS response was not a detection CSV; check the MAP_KEY and endpoint."
        )
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
    writer.writeheader()
    writer.writerows(rows[:max_rows])
    return output.getvalue()


def open_meteo() -> dict[str, Any]:
    base_url = os.environ.get(
        "OPEN_METEO_BASE_URL",
        "https://api.open-meteo.com/v1/forecast",
    )
    response = requests.get(
        base_url,
        params={
            "latitude": 33.5731,
            "longitude": -7.5898,
            "current": "temperature_2m,wind_speed_10m,precipitation,weather_code",
            "wind_speed_unit": "ms",
            "timezone": "UTC",
        },
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def write_json(name: str, payload: Any) -> None:
    (SAMPLES / name).write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def main() -> None:
    load_dotenv(ROOT / "docker" / ".env")
    SAMPLES.mkdir(parents=True, exist_ok=True)
    write_json("opensky_states.json", opensky_states())
    write_json("usgs_all_hour.geojson", usgs_feed())
    (SAMPLES / "firms_world.csv").write_text(firms_world(), encoding="utf-8")
    write_json("openmeteo_casablanca.json", open_meteo())
    print("Recorded four API samples into samples/")


if __name__ == "__main__":
    main()
