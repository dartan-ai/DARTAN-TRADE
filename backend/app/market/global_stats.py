"""Capitalización total y dominancia. Los exchanges no publican estos datos; los da CoinGecko."""

import asyncio
import time

import httpx

from app.core.logging import get_logger

log = get_logger("global")


class GlobalStats:
    def __init__(self, enabled: bool, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._enabled, self._transport = enabled, transport
        self._data: dict | None = None
        self._next = 0.0
        self._failures = 0
        self._lock = asyncio.Lock()

    async def get(self) -> dict:
        if not self._enabled:
            return {"available": False, "reason": "No disponible en modo simulado o desactivado en la configuración"}
        async with self._lock:
            if time.time() >= self._next:
                await self._fetch()
        if self._data is None or time.time() - self._data["fetched_at"] > 3600:
            return {"available": False, "reason": "CoinGecko no responde ahora mismo"}
        return self._data

    async def _fetch(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=8, transport=self._transport, trust_env=True) as c:
                r = await c.get("https://api.coingecko.com/api/v3/global")
                r.raise_for_status()
                d = r.json()["data"]
            self._data = {
                "available": True,
                "source": "CoinGecko",
                "market_cap_usd": float(d["total_market_cap"]["usd"]),
                "volume_usd": float(d["total_volume"]["usd"]),
                "btc_dominance": float(d["market_cap_percentage"]["btc"]),
                "market_cap_change_24h": d.get("market_cap_change_percentage_24h_usd"),
                "updated_at": d.get("updated_at"),
                "fetched_at": time.time(),
            }
            self._failures, self._next = 0, time.time() + 300
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            self._failures += 1
            self._next = time.time() + min(900, 30 * 2**self._failures)
            log.warning("coingecko_failed", error=type(exc).__name__)
