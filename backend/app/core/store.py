"""Almacén efímero para límites de peticiones y caché: Redis si está configurado, memoria si no."""

import time
from typing import Protocol


class Store(Protocol):
    kind: str

    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, ttl: int) -> None: ...
    async def incr(self, key: str, ttl: int) -> int: ...
    async def delete(self, key: str) -> None: ...
    async def ping(self) -> bool: ...
    async def close(self) -> None: ...


class MemoryStore:
    kind = "memory"

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float]] = {}

    def _live(self, key: str) -> str | None:
        item = self._data.get(key)
        if item and item[1] > time.monotonic():
            return item[0]
        self._data.pop(key, None)
        return None

    async def get(self, key: str) -> str | None:
        return self._live(key)

    async def set(self, key: str, value: str, ttl: int) -> None:
        if len(self._data) > 5000:
            now = time.monotonic()
            self._data = {k: v for k, v in self._data.items() if v[1] > now}
        self._data[key] = (value, time.monotonic() + ttl)

    async def incr(self, key: str, ttl: int) -> int:
        current = self._live(key)
        if current is None:
            await self.set(key, "1", ttl)
            return 1
        value = int(current) + 1
        self._data[key] = (str(value), self._data[key][1])
        return value

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        self._data.clear()


class RedisStore:
    kind = "redis"

    def __init__(self, url: str) -> None:
        from redis.asyncio import Redis

        self._r = Redis.from_url(url, decode_responses=True, socket_timeout=3, socket_connect_timeout=3)

    async def get(self, key: str) -> str | None:
        return await self._r.get(f"dartan:{key}")

    async def set(self, key: str, value: str, ttl: int) -> None:
        await self._r.set(f"dartan:{key}", value, ex=ttl)

    async def incr(self, key: str, ttl: int) -> int:
        full = f"dartan:{key}"
        async with self._r.pipeline(transaction=True) as pipe:
            pipe.set(full, 0, ex=ttl, nx=True)
            pipe.incr(full)
            return int((await pipe.execute())[1])

    async def delete(self, key: str) -> None:
        await self._r.delete(f"dartan:{key}")

    async def ping(self) -> bool:
        return bool(await self._r.ping())

    async def close(self) -> None:
        await self._r.aclose()


def create_store(url: str) -> Store:
    return RedisStore(url) if url else MemoryStore()
