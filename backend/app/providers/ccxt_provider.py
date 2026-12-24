"""Adaptador común sobre CCXT, con las particularidades de cada exchange en `ExchangeSpec`."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable
from dataclasses import dataclass, field
from typing import TypeVar

import ccxt
import ccxt.pro as ccxtpro

from app.providers.base import MarketDataProvider, OrderBook, ProviderError, Quote, Row

T = TypeVar("T")


@dataclass(frozen=True)
class ExchangeSpec:
    id: str
    label: str
    quote_alias: dict[str, str] = field(default_factory=dict)  # divisa interna → divisa del exchange
    config: dict = field(default_factory=dict)
    public_url: str | None = None
    stream_url: str | None = None
    rest_change_basis: str = "24h"
    stream_params: dict = field(default_factory=dict)
    max_candles: int = 720
    depth: int = 50
    long_history: bool = False


SPECS = {
    # Kraken solo publica las últimas 720 velas de cada temporalidad.
    # El ticker REST de Kraken da la apertura del día UTC, no la de hace 24 horas.
    # Su WebSocket v2 sí publica la variación de 24 horas.
    # Por defecto el WebSocket solo avisa al cruzarse una operación; "bbo" avisa con cada cambio de compra o venta.
    "kraken": ExchangeSpec(
        id="kraken", label="Kraken", rest_change_basis="utc_day", stream_params={"event_trigger": "bbo"}
    ),
    # Dominios de Binance dedicados a datos públicos: no requieren cuenta ni clave.
    "binance": ExchangeSpec(
        id="binance",
        label="Binance (datos públicos)",
        quote_alias={"USD": "USDT"},
        config={"options": {"defaultType": "spot", "fetchMarkets": {"types": ["spot"]}, "fetchMargins": False}},
        public_url="https://data-api.binance.vision/api/v3",
        stream_url="wss://data-stream.binance.vision/ws",
        max_candles=1000,
        long_history=True,
    ),
}


class CcxtProvider(MarketDataProvider):
    def __init__(self, spec: ExchangeSpec, client=None) -> None:
        self.spec = spec
        self.name = spec.id
        self.label = spec.label
        self.long_history = spec.long_history
        if client is None:
            client = getattr(ccxtpro, spec.id)(
                {"enableRateLimit": True, "timeout": 15_000, "aiohttp_trust_env": True, **spec.config}
            )
            if spec.public_url:
                client.urls["api"]["public"] = spec.public_url
            if spec.stream_url:
                client.urls["api"]["ws"]["spot"] = spec.stream_url
        self._client = client
        self._map: dict[str, str] = {}
        self._reverse: dict[str, str] = {}
        self._loaded_at = 0.0
        self._lock = asyncio.Lock()

    async def _call(self, aw: Awaitable[T]) -> T:
        try:
            return await aw
        except ccxt.BaseError as exc:
            raise ProviderError(f"{self.label}: {type(exc).__name__}: {str(exc)[:200]}") from exc
        except (TimeoutError, OSError) as exc:
            raise ProviderError(f"{self.label}: {type(exc).__name__}") from exc

    async def start(self) -> None:
        await self.symbols()

    async def close(self) -> None:
        await self._client.close()

    async def symbols(self) -> dict[str, str]:
        async with self._lock:
            if self._map and time.time() - self._loaded_at < 6 * 3600:
                return self._map
            markets = await self._call(self._client.load_markets(bool(self._map)))
            alias = {v: k for k, v in self.spec.quote_alias.items()}
            mapping: dict[str, str] = {}
            for m in markets.values():
                if not m.get("spot") or m.get("active") is False or ":" in m["symbol"]:
                    continue
                quote = alias.get(m["quote"], m["quote"])
                if quote in self.spec.quote_alias and m["quote"] not in alias:
                    continue  # evita que dos mercados compitan por el mismo símbolo interno
                mapping[f"{m['base']}/{quote}"] = m["symbol"]
            if not mapping:
                raise ProviderError(f"{self.label}: no devolvió ningún mercado")
            self._map = mapping
            self._reverse = {v: k for k, v in mapping.items()}
            self._loaded_at = time.time()
            return self._map

    def market_name(self, symbol: str) -> str:
        base, quote = symbol.split("/")
        return f"{base}/{self.spec.quote_alias.get(quote, quote)}"

    async def _market(self, symbol: str) -> str:
        market = (await self.symbols()).get(symbol)
        if market is None:
            raise ProviderError(f"{self.label} no ofrece {symbol}")
        return market

    async def fetch_candles(self, symbol: str, timeframe: str, limit: int) -> list[Row]:
        market = await self._market(symbol)
        limit = min(limit, self.spec.max_candles)
        raw = await self._call(self._client.fetch_ohlcv(market, timeframe, limit=limit))
        return [[r[0] / 1000, *r[1:6]] for r in raw]

    async def fetch_history(self, symbol: str, timeframe: str, start: int, end: int) -> list[Row]:
        if not self.long_history:
            return await super().fetch_history(symbol, timeframe, start, end)
        market = await self._market(symbol)
        raw = await self._call(
            self._client.fetch_ohlcv(market, timeframe, since=start * 1000, limit=self.spec.max_candles)
        )
        return [[r[0] / 1000, *r[1:6]] for r in raw if r[0] < end * 1000]

    def _quote(self, t: dict, basis: str) -> Quote | None:
        symbol = self._reverse.get(t.get("symbol") or "")
        last = t.get("last")
        if symbol is None or not last or last <= 0:
            return None
        return Quote(
            symbol=symbol,
            provider=self.name,
            market=t["symbol"],
            last=last,
            bid=t.get("bid") or None,
            ask=t.get("ask") or None,
            change_pct=t.get("percentage"),
            change_basis=basis,
            high=t.get("high"),
            low=t.get("low"),
            base_volume=t.get("baseVolume"),
            quote_volume=t.get("quoteVolume"),
        )

    async def fetch_quotes(self, symbols: list[str] | None = None) -> dict[str, Quote]:
        available = await self.symbols()
        markets = None
        if symbols is not None:
            markets = [available[s] for s in symbols if s in available]
            if not markets:
                return {}
        raw = await self._call(self._client.fetch_tickers(markets))
        quotes = (self._quote(t, self.spec.rest_change_basis) for t in raw.values())
        return {q.symbol: q for q in quotes if q}

    async def fetch_order_book(self, symbol: str, depth: int = 50) -> OrderBook:
        market = await self._market(symbol)
        raw = await self._call(self._client.fetch_order_book(market, depth))
        return OrderBook(
            provider=self.name,
            market=market,
            bids=[(b[0], b[1]) for b in raw["bids"]],
            asks=[(a[0], a[1]) for a in raw["asks"]],
        )

    async def stream_quotes(self, symbols: list[str]) -> AsyncIterator[list[Quote]]:
        available = await self.symbols()
        markets = [available[s] for s in symbols if s in available]
        if not markets:
            raise ProviderError(f"{self.label}: ningún símbolo disponible para el flujo en tiempo real")
        seen = {m: self._client.tickers.get(m) for m in markets}
        while True:
            # Un minuto sin un solo precio en toda la lista significa conexión muerta.
            raw = await self._call(asyncio.wait_for(self._client.watch_tickers(markets, self.spec.stream_params), timeout=60))
            # Solo se avisa del primer mercado que cambia: los demás que hayan llegado a la vez se recogen aquí.
            latest = {**raw, **{m: t for m in markets if (t := self._client.tickers.get(m))}}
            changed = {m: t for m, t in latest.items() if t is not seen.get(m)}
            seen |= changed
            quotes = [q for t in changed.values() if (q := self._quote(t, "24h"))]
            if quotes:
                yield quotes
