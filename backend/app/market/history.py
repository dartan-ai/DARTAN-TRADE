"""Histórico largo para backtesting: descarga por páginas y guarda lo descargado."""

import bisect
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.clock import TF_SECONDS
from app.core.errors import MarketDataUnavailable
from app.db.models import Candle
from app.db.session import upsert_ignore
from app.market.service import MarketService
from app.market.validation import clean_candles
from app.providers.base import MarketDataProvider, ProviderError, Row

PAGE = 1000
Progress = Callable[[float], None]


@dataclass
class History:
    symbol: str
    timeframe: str
    provider: str
    market: str
    simulated: bool
    rows: list[Row]
    missing: int


def align(t: int, timeframe: str) -> int:
    """Primera apertura de vela en `t` o después. Las semanas de Binance empiezan en lunes."""
    tf = TF_SECONDS[timeframe]
    offset = 4 * 86400 if timeframe == "1w" else 0
    return -(-(t - offset) // tf) * tf + offset


def missing_spans(have: list[int], start: int, end: int, tf: int) -> list[tuple[int, int]]:
    """Tramos [desde, hasta) sin velas guardadas. Une los que caben en una misma página."""
    spans: list[tuple[int, int]] = []
    cursor = start
    for t in [*have, end]:
        if t - cursor >= tf:
            if spans and t - spans[-1][0] <= PAGE * tf:
                spans[-1] = (spans[-1][0], t)
            else:
                spans.append((cursor, t))
        cursor = max(cursor, t + tf)
    return spans


class HistoryService:
    def __init__(self, market: MarketService, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._market, self._sessions = market, sessions

    async def load(
        self, symbol: str, timeframe: str, start: int, end: int, progress: Progress = lambda _: None
    ) -> History:
        """Velas cerradas en [start, end). Toda la serie sale de un único proveedor."""
        errors = []
        for p in sorted(self._market.providers, key=lambda p: not p.long_history):
            try:
                market = (await p.symbols()).get(symbol)
                if market is None:
                    errors.append(f"{p.label} no ofrece {symbol}")
                    continue
                rows = await self._rows(p, symbol, market, timeframe, start, end, progress)
            except ProviderError as exc:
                self._market.mark_failed(p.name, str(exc))
                errors.append(str(exc))
                continue
            if rows:
                clean, quality = clean_candles(rows, timeframe, end)
                return History(symbol, timeframe, p.name, market, p.simulated, clean, quality.missing)
            errors.append(f"{p.label} no tiene velas de {symbol} en esas fechas")
        raise MarketDataUnavailable(
            f"No hay histórico de {symbol} en {timeframe}. " + ". ".join(errors), details=errors
        )

    async def _rows(
        self, p: MarketDataProvider, symbol: str, market: str, timeframe: str, start: int, end: int, progress: Progress
    ) -> list[Row]:
        tf = TF_SECONDS[timeframe]
        end = min(end, int(self._market._clock()) // tf * tf if timeframe != "1w" else end)
        first = align(start, timeframe)
        if not p.long_history:
            recent = await p.fetch_candles(symbol, timeframe, 720)
            return [r for r in recent if first <= r[0] and r[0] + tf <= end]
        stored = [] if p.simulated else await self._stored(p.name, market, timeframe, first, end)
        spans = missing_spans([int(r[0]) for r in stored], first, end, tf)
        total, done, fresh = sum(b - a for a, b in spans) or 1, 0, []
        for a, b in spans:
            cursor = a
            while cursor < b:
                page = [
                    r
                    for r in await p.fetch_history(symbol, timeframe, cursor, b)
                    if cursor <= r[0] and r[0] + tf <= end
                ]
                if not page:
                    break
                if not p.simulated:
                    page = clean_candles(page, timeframe, end)[0]
                    await self._store(p.name, market, timeframe, page)
                fresh += page
                cursor = int(page[-1][0]) + tf
                progress(min(1.0, (done + cursor - a) / total))
            done += b - a
        merged = {int(r[0]): r for r in [*fresh, *stored]}
        return [merged[t] for t in sorted(merged)]

    async def _stored(self, provider: str, market: str, timeframe: str, start: int, end: int) -> list[Row]:
        c = Candle
        q = (
            select(c.open_time, c.open, c.high, c.low, c.close, c.volume)
            .where(c.provider == provider, c.market == market, c.timeframe == timeframe)
            .where(c.open_time >= start, c.open_time + TF_SECONDS[timeframe] <= end)
            .order_by(c.open_time)
        )
        async with self._sessions() as db:
            return [list(r) for r in (await db.execute(q)).all()]

    async def _store(self, provider: str, market: str, timeframe: str, rows: list[Row]) -> None:
        keys = ("open_time", "open", "high", "low", "close", "volume")
        async with self._sessions() as db:
            for i in range(0, len(rows), 500):
                values = [
                    {"provider": provider, "market": market, "timeframe": timeframe, **dict(zip(keys, r, strict=True))}
                    for r in rows[i : i + 500]
                ]
                await db.execute(upsert_ignore(db, Candle, values))
            await db.commit()


def closed_before(times: list[int], tf: int, t: int) -> int:
    """Cuántas velas estaban ya cerradas en el instante `t`."""
    return bisect.bisect_right(times, t - tf)
