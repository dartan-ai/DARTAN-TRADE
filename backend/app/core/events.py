"""Bus de eventos en proceso: lleva precios, señales y alertas a los clientes WebSocket."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class EventBus:
    def __init__(self) -> None:
        self._queues: set[asyncio.Queue] = set()

    def publish(self, topic: str, data: object) -> None:
        for q in self._queues:
            if q.full():  # un cliente lento pierde los mensajes más antiguos, no bloquea al resto
                q.get_nowait()
            q.put_nowait({"topic": topic, "data": data})

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue]:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._queues.add(q)
        try:
            yield q
        finally:
            self._queues.discard(q)
