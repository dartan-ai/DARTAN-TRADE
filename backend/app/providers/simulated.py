"""Mercado sintético para desarrollo y pruebas sin red.

No representa ningún mercado real. Solo se activa con DARTAN_DATA_PROVIDERS=simulated, no
se puede combinar con proveedores reales y toda la interfaz lo muestra como SIMULADO.
"""

import asyncio
import math
import time
import zlib
from collections.abc import AsyncIterator

from app.core.clock import TF_SECONDS
from app.providers.base import MarketDataProvider, OrderBook, ProviderError, Quote, Row

_ASSETS = {"BTC": 1000.0, "ETH": 400.0, "SOL": 120.0, "XRP": 10.0, "BNB": 250.0, "ADA": 5.0, "DOGE": 2.0, "LINK": 60.0}


def _noise(seed: int, n: int) -> float:
    """Ruido determinista en [-1, 1] a partir de un entero."""
    x = (n * 374761393 + seed * 668265263) & 0xFFFFFFFF
    x = ((x ^ (x >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((x ^ (x >> 16)) & 0xFFFFFF) / 0x7FFFFF - 1


def _smooth(seed: int, t: float) -> float:
    i = math.floor(t)
    f = t - i
    f = f * f * (3 - 2 * f)
    return _noise(seed, i) * (1 - f) + _noise(seed, i + 1) * f


class SimulatedProvider(MarketDataProvider):
    name = "simulated"
    label = "Mercado simulado"
    simulated = True
    long_history = True

    def __init__(self, quote: str = "USD", clock=time.time) -> None:
        self._quote = quote
        self._clock = clock

    async def start(self) -> None: ...

    async def close(self) -> None: ...

    async def symbols(self) -> dict[str, str]:
        return {f"{a}/{self._quote}": f"SIM:{a}/{self._quote}" for a in _ASSETS}

    def _price(self, symbol: str, t: float) -> float:
        base = _ASSETS.get(symbol.split("/")[0])
        if base is None or not symbol.endswith(f"/{self._quote}"):
            raise ProviderError(f"El mercado simulado no ofrece {symbol}")
        seed = zlib.crc32(symbol.encode()) % 9973
        octaves = ((1_800_000, 0.18), (260_000, 0.06), (43_000, 0.022), (7_200, 0.009), (1_100, 0.0035), (90, 0.0008))
        # El primer componente es común: da a los activos una correlación parecida a la del mercado cripto.
        value = 0.08 * _smooth(1, t / 400_000)
        value += sum(a * _smooth(seed + k, t / p) for k, (p, a) in enumerate(octaves))
        return base * math.exp(value)

    def _candle(self, symbol: str, start: float, tf: int, end: float) -> Row:
        points = [self._price(symbol, start + (end - start) * i / 8) for i in range(9)]
        seed = zlib.crc32(symbol.encode()) % 9973
        move = abs(points[-1] / points[0] - 1)
        volume = tf / 60 * 1e5 / points[0] * (1 + 0.6 * _noise(seed + 77, int(start // tf)) + 25 * move)
        return [start, points[0], max(points), min(points), points[-1], volume * (end - start) / tf]

    async def fetch_candles(self, symbol: str, timeframe: str, limit: int) -> list[Row]:
        tf = TF_SECONDS[timeframe]
        now = self._clock()
        current = now // tf * tf
        starts = [current - tf * i for i in range(min(limit, 720) - 1, -1, -1)]
        return [self._candle(symbol, s, tf, min(s + tf, now)) for s in starts if s < now]

    async def fetch_history(self, symbol: str, timeframe: str, start: int, end: int) -> list[Row]:
        tf = TF_SECONDS[timeframe]
        first = -(-start // tf) * tf
        starts = range(first, min(end, first + 1000 * tf), tf)
        await asyncio.sleep(0)  # cede el turno entre páginas: el cálculo es local y no espera a la red
        return [self._candle(symbol, s, tf, s + tf) for s in starts if s + tf <= self._clock()]

    async def fetch_quotes(self, symbols: list[str] | None = None) -> dict[str, Quote]:
        now = self._clock()
        out = {}
        for s, market in (await self.symbols()).items():
            if symbols is not None and s not in symbols:
                continue
            last, prev = self._price(s, now), self._price(s, now - 86400)
            day = [self._price(s, now - 86400 * i / 96) for i in range(97)]
            vol = 1440 * 1e5 / last
            out[s] = Quote(
                symbol=s,
                provider=self.name,
                market=market,
                last=last,
                bid=last * 0.9999,
                ask=last * 1.0001,
                change_pct=(last / prev - 1) * 100,
                high=max(day),
                low=min(day),
                base_volume=vol,
                quote_volume=vol * last,
                simulated=True,
                received_at=now,
            )
        return out

    async def fetch_order_book(self, symbol: str, depth: int = 50) -> OrderBook:
        p = self._price(symbol, self._clock())
        size = 4000 / p
        return OrderBook(
            provider=self.name,
            market=f"SIM:{symbol}",
            simulated=True,
            received_at=self._clock(),
            bids=[(p * (1 - 0.0001 * (i + 1)), size * (1 + i * 0.3)) for i in range(depth)],
            asks=[(p * (1 + 0.0001 * (i + 1)), size * (1 + i * 0.3)) for i in range(depth)],
        )

    async def stream_quotes(self, symbols: list[str]) -> AsyncIterator[list[Quote]]:
        while True:
            yield list((await self.fetch_quotes(symbols)).values())
            await asyncio.sleep(1.5)
