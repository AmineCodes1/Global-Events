"""Post a demo earthquake to NiFi ListenHTTP."""

from __future__ import annotations

import argparse
import time
from uuid import uuid4

import requests


def build_payload(args: argparse.Namespace) -> dict[str, object]:
    now_ms = int(time.time() * 1000)
    return {
        "id": f"demo-{uuid4()}",
        "mag": args.mag,
        "mag_type": "mww",
        "place": args.place,
        "event_time_epoch_ms": now_ms,
        "updated_epoch_ms": now_ms,
        "tsunami": 1,
        "significance": 1500,
        "url": "https://example.org/demo",
        "longitude": args.lon,
        "latitude": args.lat,
        "depth_km": 10.0,
        "source": "demo",
    }


def send_quake(url: str, payload: dict[str, object]) -> None:
    response = requests.post(url, json=payload, timeout=10)
    response.raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mag", type=float, default=7.2)
    parser.add_argument("--lat", type=float, default=36.0)
    parser.add_argument("--lon", type=float, default=-5.6)
    parser.add_argument("--place", default="Strait of Gibraltar (DEMO)")
    parser.add_argument("--url", default="http://localhost:8081/demo")
    args = parser.parse_args()
    send_quake(args.url, build_payload(args))
    print(f"Injected M{args.mag} earthquake via {args.url}")


if __name__ == "__main__":
    main()
