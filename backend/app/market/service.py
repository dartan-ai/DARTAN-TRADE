"""Punto único de acceso a datos de mercado: prioridad, conmutación, caché y almacenamiento."""

import asyncio
import time
from collections import defaultdict
from contextvars import ContextVar
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import TF_SECONDS
from app.core.errors import Conflict, DartanError, MarketDataUnavailable, NotFound
from app.core.logging import get_logger
from app.db.models import Candle
from app.db.session import upsert_ignore
from app.market.validation import Quality, clean_candles
from app.providers.base import MarketDataProvider, OrderBook, ProviderError, Quote, Row

log = get_logger("market")

# Kraken admite alrededor de una petición pública por segundo. Las tareas marcadas como de fondo
# piden velas de una en una, así que nunca hay más de una por delante de lo que espera el usuario.
ALL_QUOTES_SECONDS = 5  # una sola petición trae todos los mercados
CLOSED = "La bolsa de {} está cerrada ahora. Podrás comprar y vender cuando abra; los fines de semana y los festivos no abre."
BACKGROUND: ContextVar[bool] = ContextVar("background", default=False)


@dataclass
class ProviderHealth:
    ok: bool | None = None  # None: todavía sin intentar
    error: str | None = None
    failures: int = 0
    retry_at: float = 0.0
    last_success: float | None = None


@dataclass
class CandleSet:
    symbol: str
    timeframe: str
    provider: str
    market: str
    simulated: bool
    rows: list[Row]
    quality: Quality
    fetched_at: float = field(default_factory=time.time)
    from_storage: bool = False

    def closed(self, now: float) -> list[Row]:
        tf = TF_SECONDS[self.timeframe]
        return [r for r in self.rows if r[0] + tf <= now]


class MarketService:
    def __init__(
        self,
        providers: list[MarketDataProvider],
        sessions: async_sessionmaker[AsyncSession] | None = None,
        quote_max_age: float = 30.0,
        clock=time.time,
    ) -> None:
        self.providers = providers
        self.health = {p.name: ProviderHealth() for p in providers}
        self.quotes: dict[tuple[str, str], Quote] = {}  # (proveedor, símbolo)
        self._sessions = sessions
        self._quote_max_age = quote_max_age
        self._clock = clock
        self._candles: dict[tuple[str, str, int], CandleSet] = {}
        self._locks: dict[tuple, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._background = asyncio.Semaphore(1)
        self._all: dict[bool, tuple[float, dict[str, Quote]]] = {}

    # ---- salud -------------------------------------------------------------
    def provider(self, name: str) -> MarketDataProvider:
        for p in self.providers:
            if p.name == name:
                return p
        raise NotFound(f"El proveedor {name} no está activo")

    @property
    def simulated(self) -> bool:
        return any(p.simulated for p in self.providers)

    def mark_ok(self, name: str) -> None:
        h = self.health[name]
        h.ok, h.error, h.failures, h.retry_at, h.last_success = True, None, 0, 0.0, self._clock()

    def mark_failed(self, name: str, error: str) -> None:
        h = self.health[name]
        h.failures += 1
        h.ok, h.error = False, error
        h.retry_at = self._clock() + min(60, 2**h.failures)
        log.warning("provider_failed", provider=name, error=error, failures=h.failures)

    def _candidates(self) -> list[MarketDataProvider]:
        """Los proveedores en espera tras un fallo pasan al final, pero nunca se descartan del todo."""
        now = self._clock()
        return sorted(self.providers, key=lambda p: self.health[p.name].retry_at > now)

    async def _symbols_of(self, p: MarketDataProvider) -> dict[str, str] | None:
        try:
            symbols = await p.symbols()
            if self.health[p.name].ok is None:
                self.mark_ok(p.name)
            return symbols
        except ProviderError as exc:
            self.mark_failed(p.name, str(exc))
            return None

    # ---- símbolos ------------------------------------------------------------
    async def symbols(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = defaultdict(list)
        results = await asyncio.gather(*(self._symbols_of(p) for p in self.providers))
        for p, symbols in zip(self.providers, results, strict=True):
            for s in symbols or {}:
                out[s].append(p.name)
        if not out:
            raise MarketDataUnavailable("Ningún proveedor de datos responde")
        return dict(out)

    async def require_symbol(self, symbol: str) -> None:
        if symbol not in await self.symbols():
            raise NotFound(f"Ningún proveedor activo ofrece {symbol}")

    async def is_open(self, symbol: str, provider: str | None = None) -> bool:
        """Si se puede comprar y vender ahora. Las criptomonedas, siempre; las acciones, según Kraken."""
        for p in [self.provider(provider)] if provider else self.providers:
            if symbol in (await self._symbols_of(p) or {}):
                return symbol not in p.closed
        return True

    async def require_open(self, symbol: str, provider: str | None = None) -> None:
        if not await self.is_open(symbol, provider):
            raise Conflict(CLOSED.format(symbol.split("/")[0].removesuffix("x")))

    # ---- velas -----------------------------------------------------------------
    def _reusable(self, cs: CandleSet | None, closed_only: bool) -> bool:
        if cs is None:
            return False
        tf, now = TF_SECONDS[cs.timeframe], self._clock()
        if closed_only and cs.quality.usable and now < cs.quality.last_closed + 2 * tf:
            return True  # todavía no ha cerrado otra vela: pedirlas de nuevo daría lo mismo
        return now - cs.fetched_at < min(20, tf / 6) and now // tf == cs.fetched_at // tf

    async def candles(self, symbol: str, timeframe: str, limit: int = 720, closed_only: bool = False) -> CandleSet:
        """Con `closed_only`, quien llama solo usará velas cerradas y la caché dura hasta el siguiente cierre."""
        if timeframe not in TF_SECONDS:
            raise DartanError(f"Temporalidad no admitida: {timeframe}")
        key = (symbol, timeframe, limit)
        if self._reusable(self._candles.get(key), closed_only):
            return self._candles[key]
        async with self._locks[key]:
            if self._reusable(self._candles.get(key), closed_only):
                return self._candles[key]
            if BACKGROUND.get():
                async with self._background:
                    result = await self._fetch_candles(symbol, timeframe, limit)
            else:
                result = await self._fetch_candles(symbol, timeframe, limit)
            if len(self._candles) > 400:
                self._candles.clear()
            self._candles[key] = result
            return result

    def cached_candles(self, symbol: str, timeframe: str, limit: int = 720) -> CandleSet | None:
        """Lo que haya en memoria, sin red. None si falta o si ya ha cerrado otra vela."""
        cs = self._candles.get((symbol, timeframe, limit))
        return cs if self._reusable(cs, closed_only=True) else None

    async def _fetch_candles(self, symbol: str, timeframe: str, limit: int) -> CandleSet:
        errors, fallback = [], None
        for p in self._candidates():
            symbols = await self._symbols_of(p)
            if symbols is None:
                errors.append(self.health[p.name].error)
                continue
            if symbol not in symbols:
                errors.append(f"{p.label} no ofrece {symbol}")
                continue
            try:
                raw = await p.fetch_candles(symbol, timeframe, limit)
            except ProviderError as exc:
                self.mark_failed(p.name, str(exc))
                errors.append(str(exc))
                continue
            now = self._clock()
            rows, quality = clean_candles(raw, timeframe, now)
            self.mark_ok(p.name)
            if not rows:
                errors.append(f"{p.label} no devolvió velas válidas de {symbol}")
                continue
            result = CandleSet(symbol, timeframe, p.name, symbols[symbol], p.simulated, rows, quality, now)
            if quality.usable:
                await self._save(result)
                return result
            log.warning("candles_low_quality", symbol=symbol, timeframe=timeframe, provider=p.name, **quality.as_dict())
            fallback = fallback or result
        if fallback:
            return fallback  # se entrega marcado como no utilizable: se ve en el gráfico, no genera señales
        stored = await self._load(symbol, timeframe, limit)
        if stored:
            return stored
        raise MarketDataUnavailable(f"No hay velas de {symbol} en {timeframe}", details=errors)

    async def _save(self, cs: CandleSet) -> None:
        if self._sessions is None or cs.simulated:
            return
        closed = cs.closed(self._clock())
        rows = [
            dict(
                provider=cs.provider,
                market=cs.market,
                timeframe=cs.timeframe,
                open_time=int(r[0]),
                open=r[1],
                high=r[2],
                low=r[3],
                close=r[4],
                volume=r[5],
            )
            for r in closed
        ]
        async with self._sessions() as db:
            last = await db.scalar(
                select(Candle.open_time)
                .where(Candle.provider == cs.provider, Candle.market == cs.market, Candle.timeframe == cs.timeframe)
                .order_by(Candle.open_time.desc())
                .limit(1)
            )
            if rows and last == rows[-1]["open_time"]:
                return  # la caché ya se guardó en esta misma vela
            for i in range(0, len(rows), 200):
                await db.execute(upsert_ignore(db, Candle, rows[i : i + 200]))
            await db.commit()

    async def _load(self, symbol: str, timeframe: str, limit: int) -> CandleSet | None:
        """Último recurso con todos los proveedores caídos: velas guardadas, marcadas como tales."""
        if self._sessions is None:
            return None
        async with self._sessions() as db:
            for p in self.providers:
                if p.simulated:
                    continue
                market = p.market_name(symbol)
                found = (
                    await db.scalars(
                        select(Candle)
                        .where(Candle.provider == p.name, Candle.market == market, Candle.timeframe == timeframe)
                        .order_by(Candle.open_time.desc())
                        .limit(limit)
                    )
                ).all()
                if found:
                    rows = [[c.open_time, c.open, c.high, c.low, c.close, c.volume] for c in reversed(found)]
                    clean, quality = clean_candles(rows, timeframe, self._clock())
                    quality.stale = True
                    return CandleSet(
                        symbol, timeframe, p.name, market, False, clean, quality, self._clock(), from_storage=True
                    )
        return None

    # ---- precios ------------------------------------------------------------------
    def put_quotes(self, quotes: list[Quote]) -> None:
        for q in quotes:
            key = (q.provider, q.symbol)
            if q.change_basis != "24h":
                self._rebase_change(q, self.quotes.get(key))
            self.quotes[key] = q

    def _rebase_change(self, q: Quote, prev: Quote | None) -> None:
        """Expresa en 24 h una variación diaria: con el último dato del flujo o con las velas de 15 minutos."""
        if prev and prev.change_basis == "24h" and prev.change_pct is not None and q.received_at - prev.change_at < 600:
            reference = prev.last / (1 + prev.change_pct / 100)
            q.change_pct, q.change_basis, q.change_at = (q.last / reference - 1) * 100, "24h", prev.change_at
            return
        cs = self._candles.get((q.symbol, "15m", 720))
        if cs is None or cs.provider != q.provider or not cs.quality.usable:
            return
        # Cierre de la vela que terminó hace 24 h, con un cuarto de hora de tolerancia.
        target = q.received_at - 86400
        past = [r for r in cs.rows if target - 1800 < r[0] + 900 <= target]
        if past:
            q.change_pct, q.change_basis = (q.last / past[-1][4] - 1) * 100, "24h"

    def fresh(self, q: Quote | None) -> bool:
        return q is not None and self._clock() - q.received_at <= self._quote_max_age

    def cached_quote(self, symbol: str, provider: str | None = None) -> Quote | None:
        """Mejor precio en memoria: el del proveedor pedido o el del primero que lo tenga reciente."""
        names = [provider] if provider else [p.name for p in self.providers]
        found = [q for n in names if (q := self.quotes.get((n, symbol)))]
        return next((q for q in found if self.fresh(q)), found[0] if found else None)

    async def refresh_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        """Consulta REST de los símbolos indicados, completando con el siguiente proveedor lo que falte."""
        pending, out = list(symbols), {}
        for p in self._candidates():
            if not pending:
                break
            available = await self._symbols_of(p)
            wanted = [s for s in pending if s in (available or {})]
            if not wanted:
                continue
            try:
                got = await p.fetch_quotes(wanted)
            except ProviderError as exc:
                self.mark_failed(p.name, str(exc))
                continue
            self.mark_ok(p.name)
            self.put_quotes(list(got.values()))
            out |= got
            pending = [s for s in pending if s not in got]
        return out

    async def all_quotes(self, crypto: bool = True) -> dict[str, Quote]:
        """Todos los mercados del primer proveedor disponible de ese tipo, con unos segundos de caché."""
        at, data = self._all.get(crypto, (0.0, {}))
        if data and self._clock() - at < ALL_QUOTES_SECONDS:
            return data
        async with self._locks[("all", crypto)]:
            at, data = self._all.get(crypto, (0.0, {}))
            if data and self._clock() - at < ALL_QUOTES_SECONDS:
                return data
            for p in self._candidates():
                if p.crypto != crypto:
                    continue
                try:
                    data = await p.fetch_quotes(None)
                except ProviderError as exc:
                    self.mark_failed(p.name, str(exc))
                    continue
                self.mark_ok(p.name)
                self._all[crypto] = (self._clock(), data)
                return data
        raise MarketDataUnavailable("Ningún proveedor de precios responde")

    async def order_book(self, symbol: str, provider: str | None = None) -> OrderBook:
        errors = []
        for p in [self.provider(provider)] if provider else self._candidates():
            symbols = await self._symbols_of(p)
            if symbols is None or symbol not in symbols:
                errors.append(self.health[p.name].error or f"{p.label} no ofrece {symbol}")
                continue
            try:
                book = await p.fetch_order_book(symbol)
            except ProviderError as exc:
                self.mark_failed(p.name, str(exc))
                errors.append(str(exc))
                continue
            self.mark_ok(p.name)
            if book.bids and book.asks and book.bids[0][0] < book.asks[0][0]:
                return book
            errors.append(f"{p.label} devolvió un libro de órdenes vacío o cruzado")
        raise MarketDataUnavailable(f"Sin libro de órdenes de {symbol}", details=errors)
