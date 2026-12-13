"""A tiny publish/subscribe hub for the live stream (Server-Sent Events). Safe to publish from any thread."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator


class Bus:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.subs: set[asyncio.Queue] = set()

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self.subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.subs.discard(q)

    def publish(self, event: str, data: Any) -> None:
        loop = self.loop
        if loop is None or loop.is_closed() or not self.subs:
            return
        try:
            loop.call_soon_threadsafe(self._deliver, (event, data))
        except RuntimeError:
            pass

    def _deliver(self, msg: tuple[str, Any] | None) -> None:
        for q in list(self.subs):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(msg)

    def close(self) -> None:
        """Ends every open stream (called when the app shuts down)."""
        self._deliver(None)


def sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"


async def stream(bus: Bus, ping_every: float = 20.0) -> AsyncIterator[str]:
    q = bus.subscribe()
    try:
        yield ": connected\n\n"
        while True:
            try:
                msg = await asyncio.wait_for(q.get(), ping_every)
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue
            if msg is None:
                return
            yield sse(*msg)
    finally:
        bus.unsubscribe(q)
