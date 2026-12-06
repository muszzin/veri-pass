"""Adafruit IO cloud telemetry integration for verification logs & counts."""

from __future__ import annotations

import json
import threading
from typing import Any

from Adafruit_IO import Client, Feed, RequestError

from backend.database import count_students, get_settings, update_scan_log_adafruit


def _safe_feed_key(prefix: str, suffix: str) -> str:
    clean_prefix = "".join(c if c.isalnum() or c == "-" else "-" for c in prefix.lower()).strip("-")
    if not clean_prefix:
        clean_prefix = "id-detector"
    return f"{clean_prefix}-{suffix}"


def _send_to_feed(client: Client, feed_key: str, value: Any) -> None:
    try:
        client.send_data(feed_key, value)
    except RequestError:
        client.create_feed(Feed(name=feed_key))
        client.send_data(feed_key, value)


def test_adafruit_connection(username: str, key: str, prefix: str = "id-detector") -> dict[str, Any]:
    if not username.strip() or not key.strip():
        return {"ok": False, "message": "Adafruit IO username and active key are required."}
    try:
        client = Client(username.strip(), key.strip())
        feeds = client.feeds()
        enrolled = count_students()
        _send_to_feed(client, _safe_feed_key(prefix, "enrolled"), enrolled)
        _send_to_feed(client, _safe_feed_key(prefix, "status"), "CONNECTED")
        return {
            "ok": True,
            "message": f"Connected to Adafruit IO as '{username}'. Existing feeds: {len(feeds)}.",
            "feeds_count": len(feeds),
        }
    except Exception as exc:
        return {"ok": False, "message": f"Adafruit IO connection failed: {exc}"}


def push_scan_event(log_id: int, payload: dict[str, Any], enrolled_count: int) -> None:
    settings = get_settings()
    if settings.get("aio_enabled", "false").lower() != "true":
        update_scan_log_adafruit(log_id, "disabled")
        return

    username = settings.get("aio_username", "").strip()
    key = settings.get("aio_key", "").strip()
    prefix = settings.get("aio_feed_prefix", "id-detector").strip() or "id-detector"

    if not username or not key:
        update_scan_log_adafruit(log_id, "missing_credentials")
        return

    try:
        client = Client(username, key)
        status_str = payload.get("status", "UNKNOWN")
        student_str = (
            f"{payload.get('student_id', '')} | {payload.get('name', '')}".strip(" |")
            or "UNKNOWN"
        )
        confidence = round(float(payload.get("overall_confidence", 0.0)), 1)
        summary = json.dumps(
            {
                "status": status_str,
                "student_id": payload.get("student_id", ""),
                "name": payload.get("name", ""),
                "confidence": confidence,
                "operator": payload.get("operator_username", ""),
                "reason": payload.get("reason", "")[:120],
            }
        )

        _send_to_feed(client, _safe_feed_key(prefix, "status"), status_str)
        _send_to_feed(client, _safe_feed_key(prefix, "student"), student_str)
        _send_to_feed(client, _safe_feed_key(prefix, "confidence"), confidence)
        _send_to_feed(client, _safe_feed_key(prefix, "enrolled"), enrolled_count)
        _send_to_feed(client, _safe_feed_key(prefix, "log"), summary)

        update_scan_log_adafruit(log_id, "synced")
    except Exception as exc:
        update_scan_log_adafruit(log_id, f"error: {str(exc)[:80]}")


def push_scan_event_async(log_id: int, payload: dict[str, Any], enrolled_count: int) -> None:
    thread = threading.Thread(
        target=push_scan_event,
        args=(log_id, payload, enrolled_count),
        daemon=True,
    )
    thread.start()


def sync_enrolled_count_async(enrolled_count: int) -> None:
    settings = get_settings()
    if settings.get("aio_enabled", "false").lower() != "true":
        return
    username = settings.get("aio_username", "").strip()
    key = settings.get("aio_key", "").strip()
    prefix = settings.get("aio_feed_prefix", "id-detector").strip() or "id-detector"
    if not username or not key:
        return

    def _run() -> None:
        try:
            client = Client(username, key)
            _send_to_feed(client, _safe_feed_key(prefix, "enrolled"), enrolled_count)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()
