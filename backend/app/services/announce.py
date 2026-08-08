"""Fan a completed action out to humans and to automations.

Called from a background task so the kiosk gets its response immediately —
nobody should watch a spinner because an HA instance is slow to answer.
"""

from __future__ import annotations

from typing import Any

from .ha_bridge import emit
from .notify.base import Notification, dispatch


def announce(
    notifications: list[Notification],
    event: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    for notification in notifications:
        dispatch(notification)
    if event:
        emit(event, payload or {})
