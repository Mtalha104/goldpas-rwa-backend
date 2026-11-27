"""Server-Sent Events (SSE) broadcaster for live Maker-Checker & minting notifications."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Set

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse


class EventBus:
    """In-memory pub/sub bus for SSE subscribers."""

    def __init__(self) -> None:
        self._subscribers: Set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    async def publish(self, event_type: str, data: dict[str, Any]) -> None:
        payload = {
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        stale: list[asyncio.Queue[dict[str, Any]]] = []
        for q in list(self._subscribers):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                stale.append(q)
        for q in stale:
            self._subscribers.discard(q)


event_bus = EventBus()

router = APIRouter(prefix="/api/events", tags=["Realtime Events"])


@router.get("/stream")
async def stream_events(request: Request) -> StreamingResponse:
    """SSE endpoint streaming real-time vault, KYC, minting, and succession events."""

    async def event_generator() -> AsyncGenerator[str, None]:
        queue = event_bus.subscribe()
        try:
            yield f"event: connected\ndata: {json.dumps({'status': 'connected'})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: {msg['event']}\ndata: {json.dumps(msg)}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            event_bus.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
