"""Replay server for public API responses."""

from __future__ import annotations

import csv
import io
import json
import math
import os
import random
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

app = FastAPI()
SAMPLES = Path("/samples")
RADIUS_EARTH_M = 6_371_000.0
REPLAY_START = time.time()


def advance_position(
    latitude: float,
    longitude: float,
    velocity_ms: float,
    heading_deg: float,
    elapsed_seconds: float,
) -> tuple[float, float]:
    if velocity_ms <= 0:
        return latitude, longitude
    angular_distance = (velocity_ms * elapsed_seconds) / RADIUS_EARTH_M
    bearing = math.radians(heading_deg)
    lat1 = math.radians(latitude)
    lon1 = math.radians(longitude)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular_distance)
        + math.cos(lat1) * math.sin(angular_distance) * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(angular_distance) * math.cos(lat1),
        math.cos(angular_distance) - math.sin(lat1) * math.sin(lat2),
    )
    longitude_result = (math.degrees(lon2) + 540) % 360 - 180
    return math.degrees(lat2), longitude_result


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/opensky/states/all")
def opensky() -> dict[str, Any]:
    path = SAMPLES / "opensky_states.json"
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail="OpenSky sample missing; run scripts/record_samples.py first.",
        )

    payload = json.loads(path.read_text(encoding="utf-8"))
    now = int(time.time())
    elapsed = max(0, now - int(REPLAY_START))
    moved = []
    for state in payload.get("states", []):
        row = list(state)
        while len(row) < 17:
            row.append(None)
        latitude = row[6]
        longitude = row[5]
        velocity = row[9]
        heading = row[10]
        if latitude is not None and longitude is not None and velocity is not None:
            heading = heading or 0.0
            row[6], row[5] = advance_position(
                float(latitude),
                float(longitude),
                float(velocity),
                float(heading),
                float(elapsed),
            )
        row[3] = now
        row[4] = now
        moved.append(row)
    return {"time": now, "states": moved}


@app.get("/usgs/all_hour.geojson")
def usgs() -> dict[str, Any]:
    path = SAMPLES / "usgs_all_hour.geojson"
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail="USGS sample missing; run scripts/record_samples.py first.",
        )

    payload = json.loads(path.read_text(encoding="utf-8"))
    now_ms = int(time.time() * 1000)
    original = max(
        (
            feature["properties"].get("time", now_ms)
            for feature in payload.get("features", [])
        ),
        default=now_ms,
    )
    shift = now_ms - original
    for feature in payload.get("features", []):
        feature["properties"]["time"] = (
            feature["properties"].get("time", now_ms) + shift
        )
        feature["properties"]["updated"] = (
            feature["properties"].get("updated", now_ms) + shift
        )
    return payload


def replay_firms_csv() -> PlainTextResponse:
    path = SAMPLES / "firms_world.csv"
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail="FIRMS sample missing; run scripts/record_samples.py first.",
        )
    text = path.read_text(encoding="utf-8")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    now_time = datetime.now(UTC).strftime("%H%M")
    for row in rows:
        row["acq_date"] = today
        row["acq_time"] = now_time
    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return PlainTextResponse(output.getvalue(), media_type="text/csv")


@app.get("/firms/{map_key}/{source}/{area}/1")
def firms(map_key: str, source: str, area: str) -> PlainTextResponse:
    return replay_firms_csv()


@app.get("/firms/{source}/{area}/{day_range}")
def firms_replay(source: str, area: str, day_range: int) -> PlainTextResponse:
    if day_range != 1:
        raise HTTPException(status_code=400, detail="Replay supports one day only.")
    return replay_firms_csv()


@app.get("/firms-live/{source}/{area}/{day_range}")
def firms_live(source: str, area: str, day_range: int) -> PlainTextResponse:
    map_key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not map_key:
        raise HTTPException(status_code=503, detail="FIRMS proxy is not configured.")
    if not re.fullmatch(r"[A-Za-z0-9_]+", source):
        raise HTTPException(status_code=400, detail="Invalid FIRMS source.")
    area_pattern = r"-?\d+(?:\.\d+)?(?:,-?\d+(?:\.\d+)?){3}"
    if area != "world" and not re.fullmatch(area_pattern, area):
        raise HTTPException(status_code=400, detail="Invalid FIRMS area.")
    if not 1 <= day_range <= 10:
        raise HTTPException(status_code=400, detail="Invalid FIRMS day range.")

    url = (
        "https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
        f"{quote(map_key, safe='')}/{quote(source, safe='')}/"
        f"{quote(area, safe=',')}/{day_range}"
    )
    request = Request(url, headers={"User-Agent": "global-events-lakehouse/1.0"})
    try:
        with urlopen(request, timeout=30) as response:
            body = response.read()
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise HTTPException(
            status_code=502,
            detail="FIRMS upstream request failed.",
        ) from exc
    header = body.splitlines()[0].decode("utf-8-sig", errors="replace") if body else ""
    columns = {column.strip().lower() for column in header.split(",")}
    if not {"latitude", "longitude"}.issubset(columns):
        raise HTTPException(
            status_code=502,
            detail="FIRMS upstream returned an invalid response.",
        )
    return PlainTextResponse(body, media_type="text/csv")


@app.get("/openmeteo/forecast")
def open_meteo(latitude: float, longitude: float) -> dict[str, Any]:
    path = SAMPLES / "openmeteo_casablanca.json"
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail="Open-Meteo sample missing; run scripts/record_samples.py first.",
        )

    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["latitude"] = latitude
    payload["longitude"] = longitude
    current = payload.setdefault("current", {})
    current["temperature_2m"] = round(
        float(current.get("temperature_2m", 20.0)) + random.uniform(-0.5, 0.5),
        1,
    )
    current["time"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")
    return payload
