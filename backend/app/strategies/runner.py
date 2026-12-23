"""Ejecuta en Paper Trading las estrategias activadas. Toda compra pasa por el motor de riesgo."""

import asyncio
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.indicators import frame
from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import DartanError, RiskRejected
from app.core.logging import get_logger
from app.db.models import PaperAccount, PaperPosition, StrategyConfig
from app.market.service import MarketService
from app.paper.service import OrderRequest, PaperService
from app.services.analysis import AnalysisService
from app.strategies.base import Table
from app.strategies.library import STRATEGIES

log = get_logger("strategies")


class StrategyRunner:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        market: MarketService,
        analysis: AnalysisService,
        paper: PaperService,
    ) -> None:
        self._sessions, self._market, self._analysis, self._paper = sessions, market, analysis, paper

    async def step(self) -> None:
        """Una vuelta: cada estrategia mira la última vela cerrada de sus activos, una sola vez."""
        async with self._sessions() as db:
            configs = list((await db.scalars(select(StrategyConfig))).all())
            held = {
                (p.user_id, p.strategy, p.symbol): p.id
                for p in (
                    await db.scalars(
                        select(PaperPosition)
                        .join(
                            PaperAccount,
                            (PaperAccount.user_id == PaperPosition.user_id)
                            & (PaperAccount.generation == PaperPosition.generation),
                        )
                        .where(PaperPosition.status == "open", PaperPosition.strategy.is_not(None))
                    )
                ).all()
            }
        for c in configs:
            mine = {s: pid for (user, key, s), pid in held.items() if user == c.user_id and key == c.strategy}
            # Una estrategia desactivada no abre nada, pero sigue atendiendo la salida de lo que ya abrió.
            for symbol in sorted({*(c.symbols if c.enabled else []), *mine}):
                try:
                    await self._check(c, symbol, mine.get(symbol))
                except DartanError as exc:
                    log.warning("strategy_failed", strategy=c.strategy, symbol=symbol, error=exc.message)

    async def _check(self, c: StrategyConfig, symbol: str, position_id: int | None) -> None:
        cs = await self._market.candles(symbol, c.timeframe, closed_only=True)
        now, tf = self._market._clock(), TF_SECONDS[c.timeframe]
        rows = cs.closed(now)
        if not cs.quality.usable or not rows:
            return
        candle, seen = int(rows[-1][0]), c.state.get(symbol)
        if seen and candle <= seen["candle"]:
            return
        if seen is None and position_id is None:
            # Recién activada: la vela ya cerrada pudo dar su señal hace rato. Se espera a la siguiente.
            await self._remember(c, symbol, candle, "Vigilando desde esta vela")
            return
        entry, leave, atr = await self._signal(c, symbol, rows)
        text = "Sin señal"
        if position_id is not None:
            text = "Posición abierta"
            if leave:
                await self._paper.close(c.user_id, position_id, "strategy")
                text = "Venta por regla de salida"
        elif entry and not leave and c.enabled and atr > 0:
            if now - (candle + tf) > max(120, tf * 0.1):
                text = "Señal descartada: llegó tarde"
            else:
                text = await self._buy(c, symbol, candle, float(rows[-1][4]), atr)
        await self._remember(c, symbol, candle, text)

    async def _signal(self, c: StrategyConfig, symbol: str, rows: list) -> tuple[bool, bool, float]:
        table = Table(frame(rows))
        atr = float(table.atr().iloc[-1])
        strategy = STRATEGIES[c.strategy]
        if strategy.rules is None:
            _, _, ev = await self._analysis.full(symbol, c.timeframe)
            return bool(ev and ev.direction == "long"), False, atr
        entries, exits = await asyncio.to_thread(strategy.signals, table, strategy.validate(c.params))
        return bool(entries[-1]), bool(exits[-1]), atr

    async def _buy(self, c: StrategyConfig, symbol: str, candle: int, close: float, atr: float) -> str:
        q = self._market.cached_quote(symbol)
        price = (q.ask or q.last) if q and self._market.fresh(q) else close
        p = STRATEGIES[c.strategy].validate(c.params)
        stop = price - p["stop_atr"] * atr
        if stop <= 0:
            return "Señal descartada: el stop no es válido"
        exact = lambda x: Decimal(str(round(x, 10)))  # noqa: E731
        order = OrderRequest(
            client_order_id=f"{c.strategy}-{c.timeframe}-{symbol.replace('/', '-')}-{candle}",
            symbol=symbol,
            stop_loss=exact(stop),
            take_profit=exact(price + p["target_atr"] * atr) if p["target_atr"] else None,
            trailing_pct=min(95.0, p["trail_atr"] * atr / price * 100) if p["trail_atr"] else None,
            strategy=c.strategy,
        )
        try:
            await self._paper.place(c.user_id, order)
        except RiskRejected as exc:
            return f"Compra bloqueada por riesgo. {exc.message}"[:300]
        return "Compra simulada"

    async def _remember(self, c: StrategyConfig, symbol: str, candle: int, text: str) -> None:
        async with self._sessions() as db:
            row = await db.get(StrategyConfig, c.id, with_for_update=True)
            if row is None or row.updated_at != c.updated_at:
                return  # se cambió la configuración entretanto: manda la nueva
            row.state = {**row.state, symbol: {"candle": candle, "text": text, "at": utcnow().isoformat()}}
            c.state = row.state
            await db.commit()
