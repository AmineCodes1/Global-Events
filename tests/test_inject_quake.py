"""Unit test for the demo earthquake injector."""

from __future__ import annotations

import argparse
from unittest.mock import Mock

from scripts.inject_quake import build_payload, send_quake


def test_build_payload_defaults():
    args = argparse.Namespace(
        mag=7.2, lat=36.0, lon=-5.6, place="Strait of Gibraltar (DEMO)"
    )
    payload = build_payload(args)
    assert payload["mag"] == 7.2
    assert payload["latitude"] == 36.0
    assert payload["longitude"] == -5.6
    assert payload["source"] == "demo"


def test_send_quake_posts_payload(monkeypatch):
    post = Mock()
    post.return_value.raise_for_status.return_value = None
    monkeypatch.setattr("scripts.inject_quake.requests.post", post)

    send_quake("http://localhost:8081/demo", {"id": "demo-1"})

    post.assert_called_once_with(
        "http://localhost:8081/demo",
        json={"id": "demo-1"},
        timeout=10,
    )
