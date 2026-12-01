"""Azure Functions HTTP entry point that forwards validated alerts to Telegram."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import azure.functions as func
import requests

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

SEVERITY_EMOJI = {
    "CRITICAL": "🚨",
    "HIGH": "⚠️",
    "MEDIUM": "ℹ️",
}


def validate_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    required = ("alert_id", "type", "severity", "title", "message")
    missing = [field for field in required if field not in payload]
    if missing:
        raise ValueError(f"Missing fields: {', '.join(missing)}")
    if type(payload["alert_id"]) is not int or payload["alert_id"] <= 0:
        raise ValueError("alert_id must be a positive integer")
    for field in ("type", "severity", "title", "message"):
        if not isinstance(payload[field], str) or not payload[field].strip():
            raise ValueError(f"{field} must be a non-empty string")
    return payload


def format_message(payload: dict[str, Any]) -> str:
    emoji = SEVERITY_EMOJI.get(str(payload["severity"]).upper(), "ℹ️")
    return f"{emoji} {payload['severity']} - {payload['title']}\n{payload['message']}"


@app.route(route="alert", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def alert(req: func.HttpRequest) -> func.HttpResponse:
    try:
        payload = validate_payload(req.get_json())
    except (ValueError, json.JSONDecodeError) as exc:
        return func.HttpResponse(str(exc), status_code=400)

    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        logging.error("Telegram app settings are missing")
        return func.HttpResponse("Telegram configuration missing", status_code=500)

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": format_message(payload)},
            timeout=10,
        )
        response.raise_for_status()
        telegram_response = response.json()
        if (
            not isinstance(telegram_response, dict)
            or telegram_response.get("ok") is not True
        ):
            raise requests.RequestException("Telegram rejected the message")
    except requests.RequestException:
        logging.error(
            json.dumps(
                {
                    "event": "telegram_alert_failed",
                    "alert_id": payload["alert_id"],
                }
            )
        )
        return func.HttpResponse("Telegram delivery failed", status_code=502)
    logging.info(
        json.dumps(
            {
                "event": "telegram_alert_sent",
                "alert_id": payload["alert_id"],
                "severity": payload["severity"],
            }
        )
    )
    return func.HttpResponse(
        json.dumps({"ok": True}),
        status_code=200,
        mimetype="application/json",
    )
