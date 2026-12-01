"""Unit tests for the Azure alert function."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import Mock

import azure.functions as func
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "azure" / "function_app"))
import function_app
from function_app import format_message, validate_payload


def test_validate_payload():
    payload = {
        "alert_id": 1,
        "type": "QUAKE",
        "severity": "CRITICAL",
        "title": "Test",
        "message": "Message",
    }
    assert validate_payload(payload) == payload


def test_validate_payload_rejects_missing_field():
    with pytest.raises(ValueError):
        validate_payload({"alert_id": 1})


def test_validate_payload_rejects_invalid_fields():
    with pytest.raises(ValueError, match="severity"):
        validate_payload(
            {
                "alert_id": 1,
                "type": "QUAKE",
                "severity": "",
                "title": "Title",
                "message": "Message",
            }
        )


def test_format_message():
    message = format_message(
        {
            "alert_id": 1,
            "severity": "CRITICAL",
            "title": "Earthquake",
            "message": "Magnitude 7.2",
            "type": "QUAKE",
        }
    )
    assert "🚨" in message


def test_alert_sends_telegram_message(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    post = Mock()
    post.return_value.raise_for_status.return_value = None
    post.return_value.json.return_value = {"ok": True}
    monkeypatch.setattr(function_app.requests, "post", post)
    body = {
        "alert_id": 4,
        "type": "QUAKE",
        "severity": "HIGH",
        "title": "Test quake",
        "message": "Magnitude 6.1",
    }
    request = func.HttpRequest(
        method="POST",
        url="https://example.test/api/alert",
        headers={"content-type": "application/json"},
        params={},
        route_params={},
        body=json.dumps(body).encode(),
    )

    response = function_app.alert(request)

    assert response.status_code == 200
    post.assert_called_once()
    assert post.call_args.kwargs["json"]["chat_id"] == "test-chat"


def test_alert_returns_502_when_telegram_fails(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    post = Mock()
    post.return_value.raise_for_status.side_effect = function_app.requests.Timeout()
    monkeypatch.setattr(function_app.requests, "post", post)
    request = func.HttpRequest(
        method="POST",
        url="https://example.test/api/alert",
        headers={"content-type": "application/json"},
        params={},
        route_params={},
        body=json.dumps(
            {
                "alert_id": 4,
                "type": "QUAKE",
                "severity": "HIGH",
                "title": "Test quake",
                "message": "Magnitude 6.1",
            }
        ).encode(),
    )

    response = function_app.alert(request)

    assert response.status_code == 502
