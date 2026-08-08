"""Outbound events for Home Assistant (and anything else that wants them).

Separate from notifications on purpose: notifications are for humans, these are
for automations. HA can fire "turn the porch light on when the dog goes out"
from a webhook trigger without the family also getting a push about it.

Pull-based integration lives at `GET /api/status`, which HA polls into REST
sensors; this module is the push half.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..db import get_settings, session_scope

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0


def emit(event: str, payload: dict[str, Any]) -> None:
    """POST an event to the configured webhook. Never raises."""
    with session_scope() as session:
        url = (get_settings(session).event_webhook_url or "").strip()
    if not url:
        return

    try:
        response = httpx.post(
            url,
            json={"event": event, **payload},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - an automation hook must not break logging
        logger.warning("event webhook %s failed: %s", event, exc)
