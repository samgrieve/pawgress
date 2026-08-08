"""Server-sent events.

Lets the kitchen tablet redraw the moment a walk starts from an NFC tap at the
front door, without polling. Clients that lose the stream fall back to
re-fetching `/api/status`, so a dropped event is never load-bearing.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .. import events

router = APIRouter(prefix="/api/events", tags=["events"])

#: Keeps proxies from closing an idle connection.
HEARTBEAT_SECONDS = 20


@router.get("/stream")
async def stream(request: Request) -> StreamingResponse:
    queue = events.subscribe()

    async def generator() -> AsyncIterator[str]:
        try:
            yield 'data: {"event": "connected", "data": {}}\n\n'
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {payload}\n\n"
        finally:
            events.unsubscribe(queue)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
