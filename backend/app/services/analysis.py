"""Une datos de mercado, clasificación de tendencia y señales."""

import asyncio

from app.analysis.trend import HIGHER, MIN_CANDLES, MarketState, analyze
from app.core.errors import DartanError
from app.market.service import BACKGROUND, CandleSet, MarketService
from app.signals.engine import Evaluation, evaluate


class AnalysisService:
    def __init__(self, market: MarketService) -> None:
        self.market = market
        self._cache: dict[tuple, MarketState | None] = {}
        self.errors: dict[tuple[str, str], str] = {}
        self._warming: dict[str, asyncio.Task] = {}

    async def state(self, symbol: str, timeframe: str) -> tuple[CandleSet, MarketState | None]:
        cs = await self.market.candles(symbol, timeframe, closed_only=True)
        rows = cs.closed(self.market._clock())
        key = (cs.provider, symbol, timeframe, rows[-1][0] if rows else 0, len(rows))
        if key not in self._cache:
            if len(self._cache) > 500:
                self._cache.clear()
            self._cache[key] = await asyncio.to_thread(analyze, rows, timeframe)
        return cs, self._cache[key]

    async def _higher(self, symbol: str, tf: str) -> MarketState | None:
        try:
            cs, state = await self.state(symbol, tf)
        except DartanError:
            return None
        return state if cs.quality.usable else None

    async def full(
        self, symbol: str, timeframe: str, fee_pct: float = 0.8
    ) -> tuple[CandleSet, MarketState | None, Evaluation | None]:
        higher_tfs = HIGHER[timeframe]
        (cs, state), *higher = await asyncio.gather(
            self.state(symbol, timeframe), *(self._higher(symbol, tf) for tf in higher_tfs)
        )
        if state is None:
            return cs, None, None
        ev = evaluate(state, dict(zip(higher_tfs, higher, strict=True)), fee_pct)
        if not cs.quality.usable:
            ev.direction, ev.plan, ev.risks = None, None, []
            ev.blockers.insert(0, "Las velas recibidas están incompletas o atrasadas.")
            ev.summary = "Sin señal. " + ev.blockers[0]
        return cs, state, ev

    def ready(self, symbol: str, timeframe: str) -> bool:
        """True si el análisis completo se puede dar sin esperar a la red."""
        return all(self.market.cached_candles(symbol, tf) for tf in (timeframe, *HIGHER[timeframe]))

    def warm(self, symbols: list[str], timeframe: str) -> None:
        """Prepara en segundo plano el análisis de una lista. Una sola tarea por temporalidad."""
        task = self._warming.get(timeframe)
        if task is None or task.done():
            self._warming[timeframe] = asyncio.create_task(self._warm(symbols, timeframe))

    async def _warm(self, symbols: list[str], timeframe: str) -> None:
        BACKGROUND.set(True)
        for s in symbols:
            try:
                await self.full(s, timeframe)
            except DartanError as exc:
                self.errors[(s, timeframe)] = exc.message
            else:
                self.errors.pop((s, timeframe), None)

    async def close(self) -> None:
        for t in self._warming.values():
            t.cancel()
        await asyncio.gather(*self._warming.values(), return_exceptions=True)

    async def correlation(self, a: str, b: str) -> float | None:
        """Correlación de rendimientos de 1 h en los últimos 7 días aproximadamente."""
        try:
            x, y = await asyncio.gather(self.market.candles(a, "1h", closed_only=True), self.market.candles(b, "1h", closed_only=True))
        except DartanError:
            return None
        if not (x.quality.usable and y.quality.usable):
            return None
        import numpy as np

        now = self.market._clock()
        cx, cy = ({r[0]: r[4] for r in cs.closed(now)[-169:]} for cs in (x, y))
        common = sorted(cx.keys() & cy.keys())
        if len(common) < MIN_CANDLES:
            return None
        rx, ry = (np.diff(np.log([c[t] for t in common])) for c in (cx, cy))
        if rx.std() == 0 or ry.std() == 0:
            return None
        return float(np.corrcoef(rx, ry)[0, 1])
