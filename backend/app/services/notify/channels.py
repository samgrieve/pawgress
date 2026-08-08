"""Notification channel adapters.

Each adapter takes the household's `notify_config` dict and knows how to turn a
`Notification` into one HTTP request. Adding a channel means adding a class and
one entry in `CHANNELS`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from .base import TIMEOUT_SECONDS, Notification


class NullNotifier:
    """Swallows everything. The default until a channel is configured."""

    name = "null"

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def send(self, notification: Notification) -> None:
        return None


class HomeAssistantNotifier:
    """Delivers via Home Assistant, keeping the family's existing pushes.

    Two modes:

    * ``webhook`` — POST a JSON body at an HA webhook trigger. Nothing secret
      leaves the app and HA decides who to notify, which suits a household that
      already has a working notify group.
    * ``rest`` — call the ``notify`` service directly with a long-lived token.
      Fewer moving parts in HA, at the cost of storing a token here.
    """

    name = "homeassistant"

    def __init__(self, config: dict[str, Any]) -> None:
        self.mode = (config.get("mode") or "webhook").lower()
        self.webhook_url = (config.get("webhook_url") or "").strip()
        self.base_url = (config.get("base_url") or "").rstrip("/")
        self.token = (config.get("token") or "").strip()
        self.service = (config.get("service") or "notify/notify").strip("/")

    def send(self, notification: Notification) -> None:
        if self.mode == "webhook":
            if not self.webhook_url:
                raise ValueError("Home Assistant webhook URL is not configured")
            payload = {
                "kind": notification.kind,
                "title": notification.title,
                "message": notification.body,
                "url": notification.url,
                "actions": [
                    {"title": action.title, "url": action.url} for action in notification.actions
                ],
            }
            response = httpx.post(self.webhook_url, json=payload, timeout=TIMEOUT_SECONDS)
            response.raise_for_status()
            return

        if not self.base_url or not self.token:
            raise ValueError("Home Assistant base URL and token are required in rest mode")

        # The Companion app renders `actions` as buttons; `URI` actions open a
        # link, which is how the walk check-in confirm works without the app
        # needing to be reachable by HA itself.
        data: dict[str, Any] = {}
        if notification.url:
            data["url"] = notification.url
            data["clickAction"] = notification.url
        if notification.actions:
            data["actions"] = [
                {"action": "URI", "title": action.title, "uri": action.url}
                for action in notification.actions
            ]

        body: dict[str, Any] = {"title": notification.title, "message": notification.body}
        if data:
            body["data"] = data

        response = httpx.post(
            f"{self.base_url}/api/services/{self.service}",
            json=body,
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()


class NtfyNotifier:
    name = "ntfy"

    def __init__(self, config: dict[str, Any]) -> None:
        self.server = (config.get("server") or "https://ntfy.sh").rstrip("/")
        self.topic = (config.get("topic") or "").strip("/")
        self.token = (config.get("token") or "").strip()
        self.priority = str(config.get("priority") or "default")

    def send(self, notification: Notification) -> None:
        if not self.topic:
            raise ValueError("ntfy topic is not configured")

        headers = {"Title": notification.title, "Priority": self.priority}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if notification.url:
            headers["Click"] = notification.url
        if notification.actions:
            headers["Actions"] = ", ".join(
                f"view, {action.title}, {action.url}" for action in notification.actions
            )

        response = httpx.post(
            f"{self.server}/{self.topic}",
            content=notification.body.encode("utf-8"),
            headers=headers,
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()


class PushoverNotifier:
    name = "pushover"

    def __init__(self, config: dict[str, Any]) -> None:
        self.token = (config.get("token") or "").strip()
        self.user_key = (config.get("user_key") or "").strip()

    def send(self, notification: Notification) -> None:
        if not self.token or not self.user_key:
            raise ValueError("Pushover application token and user key are required")

        payload = {
            "token": self.token,
            "user": self.user_key,
            "title": notification.title,
            "message": notification.body,
        }
        target = notification.url or (notification.actions[0].url if notification.actions else None)
        if target:
            payload["url"] = target
            payload["url_title"] = (
                notification.actions[0].title if notification.actions else "Open Pawgress"
            )

        response = httpx.post(
            "https://api.pushover.net/1/messages.json", data=payload, timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()


class WebhookNotifier:
    """Generic JSON POST, for anything not covered above."""

    name = "webhook"

    def __init__(self, config: dict[str, Any]) -> None:
        self.url = (config.get("url") or "").strip()
        self.headers = config.get("headers") or {}

    def send(self, notification: Notification) -> None:
        if not self.url:
            raise ValueError("Webhook URL is not configured")
        response = httpx.post(
            self.url,
            json={
                "kind": notification.kind,
                "title": notification.title,
                "message": notification.body,
                "url": notification.url,
                "actions": [
                    {"title": action.title, "url": action.url} for action in notification.actions
                ],
            },
            headers=self.headers,
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()


CHANNELS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "null": NullNotifier,
    "homeassistant": HomeAssistantNotifier,
    "ntfy": NtfyNotifier,
    "pushover": PushoverNotifier,
    "webhook": WebhookNotifier,
}
