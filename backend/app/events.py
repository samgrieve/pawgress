"""In-process pub/sub backing the SSE stream.

The kitchen tablet must reflect a walk started by an NFC tap at the front door
without anyone touching it, so every mutation publishes an event and connected
clients redraw. Single process, so a set of asyncio queues is all this needs —
no broker, no polling loop.

`publish` is safe to call from the scheduler's worker threads as well as from
request handlers.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

_subscribers: set[asyncio.Queue[str]] = set()
_loop: asyncio.AbstractEventLoop | None = None
_MAX_QUEUE = 32


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Record the serving loop so background threads can publish into it."""
    global _loop
    _loop = loop


def subscribe() -> asyncio.Queue[str]:
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=_MAX_QUEUE)
    _subscribers.add(queue)
    return queue


def unsubscribe(queue: asyncio.Queue[str]) -> None:
    _subscribers.discard(queue)


def subscriber_count() -> int:
    return len(_subscribers)


def publish(event: str, data: dict[str, Any] | None = None) -> None:
    """Fan an event out to every connected client.

    Never raises: a broken SSE client must not fail the request that triggered
    the event.
    """
    payload = json.dumps({"event": event, "data": data or {}})
    if _loop is None or not _subscribers:
        return
    try:
        if _loop.is_closed():
            return
        _loop.call_soon_threadsafe(_dispatch, payload)
    except RuntimeError:  # loop shutting down
        logger.debug("event %s dropped; loop unavailable", event)


def _dispatch(payload: str) -> None:
    for queue in list(_subscribers):
        try:
            queue.put_nowait(payload)
        except asyncio.QueueFull:
            # A client that far behind will resync from /api/status on its
            # next reconnect; dropping is better than blocking the loop.
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(payload)
