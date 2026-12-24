"""Acciones, fondos y metales tokenizados de Kraken (xStocks), con su API pública. CCXT todavía no los admite."""

import asyncio
import time
from collections.abc import AsyncIterator

import aiohttp

from app.core.clock import TF_SECONDS
from app.providers.base import MarketDataProvider, OrderBook, ProviderError, Quote, Row

URL = "https://api.kraken.com/0/public"
ASSET = {"asset_class": "tokenized_asset", "assetVersion": "1"}
POLL_SECONDS = 4.0
REFRESH = 300.0  # cada cuánto se mira qué mercados están abiertos
MAX_SPREAD = 0.05  # sin compraventas hoy, el precio es el punto medio si la oferta y la demanda están así de cerca
GAP = 0.5  # segundos entre peticiones: el límite público de Kraken se comparte con las criptomonedas


class KrakenTokens(MarketDataProvider):
    name = "kraken_tokens"
    label = "Kraken (acciones tokenizadas)"
    crypto = False

    def __init__(self, url: str = URL) -> None:
        self._url = url
        self._http: aiohttp.ClientSession | None = None
        self._map: dict[str, str] = {}
        self._loaded_at = 0.0
        self._loading, self._turn = asyncio.Lock(), asyncio.Lock()

    async def _get(self, path: str, **params: str) -> dict:
        if self._http is None:
            self._http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15), trust_env=True)
        async with self._turn:
            await asyncio.sleep(GAP)
        try:
            async with self._http.get(f"{self._url}/{path}", params=params) as r:
                if r.status != 200:
                    raise ProviderError(f"{self.label}: respuesta {r.status}")
                data = await r.json()
        except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as exc:
            raise ProviderError(f"{self.label}: {type(exc).__name__}") from exc
        if data.get("error"):
            raise ProviderError(f"{self.label}: {', '.join(map(str, data['error']))[:200]}")
        return data.get("result") or {}

    async def start(self) -> None:
        await self.symbols()

    async def close(self) -> None:
        if self._http:
            await self._http.close()

    async def symbols(self) -> dict[str, str]:
        async with self._loading:
            if self._map and time.time() - self._loaded_at < REFRESH:
                return self._map
            try:
                pairs = await self._get("AssetPairs", aclass_base="tokenized_asset", assetVersion="1")
            except ProviderError:
                if not self._map:
                    raise
                self._loaded_at = time.time() - REFRESH + 30  # se sigue con lo último sabido y se reintenta pronto
                return self._map
            # El mismo activo aparece también con el sufijo SPV, que es otra forma de expresar su precio.
            # Con la bolsa cerrada, Kraken deja el mercado en «post_only»: hay precio, pero no se puede comprar al momento.
            state = {n: p.get("status") for n, p in pairs.items() if n.split("/")[0].endswith("x")}
            found = {n: n for n, status in state.items() if status in ("online", "post_only", "limit_only")}
            if not found:
                raise ProviderError(f"{self.label}: no devolvió ningún mercado")
            self._map, self._loaded_at = found, time.time()
            self.closed = frozenset(n for n in found if state[n] != "online")
            return found

    async def _require(self, symbol: str) -> str:
        if symbol not in await self.symbols():
            raise ProviderError(f"{self.label} no ofrece {symbol}")
        return symbol

    async def fetch_candles(self, symbol: str, timeframe: str, limit: int) -> list[Row]:
        market = await self._require(symbol)
        data = await self._get("OHLC", pair=market, interval=str(TF_SECONDS[timeframe] // 60), **ASSET)
        rows = next((v for k, v in data.items() if k != "last"), [])
        return [[int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[6])] for r in rows][-limit:]

    async def fetch_quotes(self, symbols: list[str] | None = None) -> dict[str, Quote]:
        offered = await self.symbols()
        wanted = list(offered) if symbols is None else [s for s in symbols if s in offered]
        if not wanted:
            return {}
        data = await self._get("Ticker", pair=",".join(wanted), **ASSET)
        # Kraken responde con o sin barra según la versión.
        known = {s.replace("/", ""): s for s in wanted}
        out = {}
        for key, t in data.items():
            symbol = known.get(key.replace("/", ""))
            last, opened, volume = float(t["c"][0]), float(t["o"]), float(t["v"][1])
            bid, ask = float(t["b"][0]), float(t["a"][0])
            if last <= 0 < bid <= ask <= bid * (1 + MAX_SPREAD):
                last = (bid + ask) / 2  # hoy nadie ha comprado ni vendido
            if symbol is None or last <= 0:
                continue
            out[symbol] = Quote(
                symbol=symbol, provider=self.name, market=symbol, last=last,
                bid=bid or None, ask=ask or None,
                change_pct=(last / opened - 1) * 100 if opened > 0 else None, change_basis="utc_day",
                high=float(t["h"][1]) or None, low=float(t["l"][1]) or None,
                base_volume=volume, quote_volume=volume * float(t["p"][1]),
            )  # fmt: skip
        return out

    async def fetch_order_book(self, symbol: str, depth: int = 50) -> OrderBook:
        market = await self._require(symbol)
        data = await self._get("Depth", pair=market, count=str(depth), **ASSET)
        book = next(iter(data.values()), {"bids": [], "asks": []})
        side = {k: [(float(x[0]), float(x[1])) for x in book[k]] for k in ("bids", "asks")}
        return OrderBook(provider=self.name, market=market, bids=side["bids"], asks=side["asks"])

    async def stream_quotes(self, symbols: list[str]) -> AsyncIterator[list[Quote]]:
        """Una consulta para todos cada pocos segundos: basta para unas decenas de acciones."""
        while True:
            quotes = list((await self.fetch_quotes(symbols)).values())
            if not quotes:
                raise ProviderError(f"{self.label}: ningún símbolo disponible")
            yield quotes
            await asyncio.sleep(POLL_SECONDS)
