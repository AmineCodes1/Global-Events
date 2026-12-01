"""Tests for replay-server movement."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from time import time as current_time
from urllib.error import URLError

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docker" / "mock-api"))
import app as replay_app
from app import advance_position


def test_position_advances_north():
    lat, lon = advance_position(36.0, -5.6, 100.0, 0.0, 10.0)
    assert lat > 36.0
    assert math.isclose(lon, -5.6, abs_tol=0.001)


def test_replay_rewrites_aircraft_position_and_contact_time(tmp_path, monkeypatch):
    sample = {
        "time": 1,
        "states": [
            [
                "abc123",
                "TEST",
                "Test",
                1,
                1,
                -5.6,
                36.0,
                1000.0,
                False,
                100.0,
                0.0,
                0.0,
                None,
                1000.0,
                "1000",
                False,
                0,
            ]
        ],
    }
    (tmp_path / "opensky_states.json").write_text(json.dumps(sample))
    monkeypatch.setattr(replay_app, "SAMPLES", tmp_path)
    monkeypatch.setattr(replay_app, "REPLAY_START", current_time() - 60)

    result = replay_app.opensky()

    assert result["states"][0][6] > 36.0
    assert result["states"][0][4] == result["time"]


def test_checked_in_samples_support_credential_free_replay(monkeypatch):
    samples = Path(__file__).resolve().parents[1] / "samples"
    monkeypatch.setattr(replay_app, "SAMPLES", samples)

    flights = replay_app.opensky()
    fires = replay_app.firms_replay("VIIRS_SNPP_NRT", "world", 1)
    weather = replay_app.open_meteo(33.57, -7.59)

    assert len(flights["states"]) == 3
    assert len(fires.body.decode().splitlines()) == 4
    assert weather["current"]["wind_speed_10m"] == 4.3


def test_firms_live_proxy_requires_environment_key(monkeypatch):
    monkeypatch.delenv("FIRMS_MAP_KEY", raising=False)

    with pytest.raises(HTTPException) as error:
        replay_app.firms_live("VIIRS_SNPP_NRT", "world", 1)

    assert error.value.status_code == 503
    assert "key" not in error.value.detail.lower()


def test_firms_live_proxy_does_not_expose_upstream_url(monkeypatch):
    test_key = "unit-test-map-key"
    requested_urls = []
    monkeypatch.setenv("FIRMS_MAP_KEY", test_key)

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return b"latitude,longitude\n1,2\n"

    def fake_urlopen(request, timeout):
        assert timeout == 30
        requested_urls.append(request.full_url)
        return FakeResponse()

    monkeypatch.setattr(replay_app, "urlopen", fake_urlopen)
    response = replay_app.firms_live("VIIRS_SNPP_NRT", "world", 1)

    assert test_key in requested_urls[0]
    assert response.body == b"latitude,longitude\n1,2\n"
    assert test_key.encode() not in response.body


def test_firms_live_proxy_sanitizes_upstream_errors(monkeypatch):
    test_key = "unit-test-map-key"
    monkeypatch.setenv("FIRMS_MAP_KEY", test_key)

    def failed_urlopen(_request, timeout):
        raise URLError(f"connection failed for {test_key}")

    monkeypatch.setattr(replay_app, "urlopen", failed_urlopen)
    with pytest.raises(HTTPException) as error:
        replay_app.firms_live("VIIRS_SNPP_NRT", "world", 1)

    assert error.value.status_code == 502
    assert test_key not in error.value.detail


def test_firms_live_proxy_rejects_non_csv_upstream_body(monkeypatch):
    test_key = "unit-test-map-key"
    monkeypatch.setenv("FIRMS_MAP_KEY", test_key)

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return f"Invalid MAP_KEY: {test_key}".encode()

    monkeypatch.setattr(replay_app, "urlopen", lambda *_args, **_kwargs: FakeResponse())
    with pytest.raises(HTTPException) as error:
        replay_app.firms_live("VIIRS_SNPP_NRT", "world", 1)

    assert error.value.status_code == 502
    assert test_key not in error.value.detail
