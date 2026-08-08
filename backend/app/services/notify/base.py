"""Notification dispatch.

The family already receives Home Assistant Companion pushes and has no wish to
re-onboard onto something else, so the HA adapter is the default. Everything
goes through one small interface, though, so a household without HA can point
at ntfy, Pushover or a bare webhook instead.

Delivery is best-effort by design: failing to send "walk started" must never
fail the request that started the walk. Every attempt is written to
`notification_log` so a silent misconfiguration is visible rather than
mysterious.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.orm import Session

from ...db import get_settings, session_scope
from ...models import NotificationLog

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0


@dataclass
class Action:
    """A tappable button on the notification.

    Channels that cannot render buttons fall back to `Notification.url`, so an
    action is always also reachable as a link.
    """

    title: str
    url: str


@dataclass
class Notification:
    kind: str
    title: str
    body: str
    url: str | None = None
    actions: list[Action] = field(default_factory=list)


class Notifier(Protocol):
    name: str

    def send(self, notification: Notification) -> None:
        """Deliver, or raise to signal failure."""


def build_notifier(channel: str, config: dict[str, Any]) -> Notifier:
    from .channels import CHANNELS, NullNotifier

    factory = CHANNELS.get(channel)
    if factory is None:
        logger.warning("unknown notification channel %r; not sending", channel)
        return NullNotifier(config)
    return factory(config)


def dispatch(notification: Notification) -> bool:
    """Send through the configured channel and record the attempt."""
    with session_scope() as session:
        settings = get_settings(session)
        channel = settings.notify_channel or "null"
        config = dict(settings.notify_config or {})

    success = True
    error = ""
    if channel != "null":
        try:
            build_notifier(channel, config).send(notification)
        except Exception as exc:  # noqa: BLE001 - a bad channel must not break the app
            success = False
            error = f"{type(exc).__name__}: {exc}"
            logger.warning("notification %s failed: %s", notification.kind, error)

    with session_scope() as session:
        session.add(
            NotificationLog(
                kind=notification.kind,
                title=notification.title[:255],
                body=notification.body,
                channel=channel,
                success=success,
                error=error[:2000],
            )
        )
    return success


def recent_notifications(session: Session, limit: int = 50) -> list[NotificationLog]:
    from sqlalchemy import select

    return list(
        session.scalars(
            select(NotificationLog).order_by(NotificationLog.sent_at.desc()).limit(limit)
        )
    )
