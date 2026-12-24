"""Tareas en segundo plano: precios en tiempo real, vigilancia de posiciones y escaneo de velas."""

import asyncio
import time

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts.service import AlertService
from app.bot.eye import Eye
from app.bot.fast import FastService
from app.bot.forecast import ForecastService
from app.bot.goal import GoalService
from app.bot.leverage import LeverageService, PlainService
from app.bot.practice import PracticeService
from app.core.clock import TF_SECONDS
from app.core.config import Settings
from app.core.errors import DartanError
from app.core.events import EventBus
from app.core.logging import get_logger
from app.db.models import AlertRule, Signal, WatchlistItem
from app.db.session import upsert_ignore
from app.market.service import BACKGROUND, MarketService
from app.moves.service import MoveService
from app.paper.service import PaperService
from app.providers.base import MarketDataProvider, ProviderError, Quote
from app.services.analysis import AnalysisService
from app.strategies.runner import StrategyRunner

log = get_logger("live")

STUCK = 900  # segundos: una vuelta que tarda más se corta y se vuelve a empezar
VIEW_SECONDS = 90  # el gráfico abierto pide sus velas cada 20 s: al cerrarlo, su precio deja de seguirse


class LiveService:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        market: MarketService,
        analysis: AnalysisService,
        paper: PaperService,
        alerts: AlertService,
        bus: EventBus,
        settings: Settings,
        strategies: StrategyRunner,
        bot: PlainService,
        leverage: LeverageService,
        practice: PracticeService,
        goal: GoalService,
        fast: FastService,
        eye: Eye,
        moves: MoveService,
        forecast: ForecastService,
    ) -> None:
        self._sessions, self._market, self._analysis = sessions, market, analysis
        self._paper, self._alerts, self._bus, self._settings = paper, alerts, bus, settings
        self._strategies, self._bot, self._leverage, self._eye, self._moves = strategies, bot, leverage, eye, moves
        self._forecast = forecast
        self._bots = (bot, leverage, practice, goal, fast)
        self._tasks: list[asyncio.Task] = []
        self._streams: dict[str, tuple[frozenset[str], asyncio.Task]] = {}
        self.streaming: dict[str, bool] = {}
        self._pending: dict[str, Quote] = {}
        self._viewed: dict[str, float] = {}
        self._scanned: dict[tuple[str, str], float] = {}
        self._retry: dict[tuple[str, str], float] = {}
        self.connected: bool | None = None
        self._down_since: float | None = None
        self.last_scan: float | None = None

    def start(self) -> None:
        loops = (
            (self._stream_loop, 2.0),
            (self._poll_loop, self._settings.ticker_poll_seconds),
            (self._flush_loop, 1.0),
            (self._paper_loop, 1.0),
            (self._scan_loop, 10.0),
            (self._strategy_loop, 10.0),
            (self._look_loop, 1.0),
            *((self._deciding(bot), 1.0) for bot in self._bots),
            (self._prepare_loop, 5.0),
            (self._moves_loop, 10.0),
        )
        self._tasks = [asyncio.create_task(self._forever(fn, every), name=fn.__name__) for fn, every in loops]

    async def stop(self) -> None:
        tasks = [*self._tasks, *(t for _, t in self._streams.values())]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _forever(self, fn, every: float) -> None:
        """Un fallo en una vuelta se registra y no detiene el servicio."""
        while True:
            try:
                async with asyncio.timeout(STUCK):
                    await fn()
            except (DartanError, ProviderError, SQLAlchemyError, OSError) as exc:
                log.warning("loop_error", loop=fn.__name__, error=str(exc)[:300])
            except Exception:
                log.exception("loop_crash", loop=fn.__name__)
            await asyncio.sleep(every)

    async def watched(self) -> list[str]:
        async with self._sessions() as db:
            listed = (await db.scalars(select(WatchlistItem.symbol).distinct())).all()
            alerts = (
                await db.scalars(
                    select(AlertRule.symbol).where(AlertRule.enabled, AlertRule.symbol.is_not(None)).distinct()
                )
            ).all()
        return sorted({*listed, *alerts})

    # ---- precios --------------------------------------------------------------
    def view(self, symbol: str) -> None:
        """Lo que hay en pantalla (el gráfico o el bot) recibe precios en vivo aunque no esté en la lista de seguimiento."""
        self._viewed[symbol] = time.time()

    async def _followed(self) -> list[str]:
        now = time.time()
        self._viewed = {s: at for s, at in self._viewed.items() if now - at < VIEW_SECONDS}
        bots = [s for bot in self._bots for s in await bot.symbols()]
        return sorted({*await self.watched(), *self._viewed, *bots})

    def _is_old(self, q: Quote | None) -> bool:
        """Con el flujo caído se consulta en cada vuelta; con él activo, solo lo que lleve un rato callado."""
        if q is None:
            return True
        poll = self._settings.ticker_poll_seconds
        return time.time() - q.received_at > (poll * 2 if self.streaming.get(q.provider) else poll * 0.8)

    async def _assignment(self) -> dict[str, set[str]]:
        """Cada símbolo se sigue en el primer proveedor que lo ofrece; las posiciones, en el suyo."""
        offered = await self._market.symbols()
        out: dict[str, set[str]] = {}
        for s in await self._followed():
            if names := offered.get(s):
                out.setdefault(names[0], set()).add(s)
        active = {p.name for p in self._market.providers}
        for provider, s in await self._positions():
            if provider in active:
                out.setdefault(provider, set()).add(s)
        return out

    async def _stream_loop(self) -> None:
        wanted = await self._assignment()
        for name in list(self._streams):
            symbols, task = self._streams[name]
            if task.done() or frozenset(wanted.get(name, ())) != symbols:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                del self._streams[name]
                self.streaming[name] = False
        for name, symbols in wanted.items():
            if name not in self._streams:
                task = asyncio.create_task(self._stream(self._market.provider(name), sorted(symbols)))
                self._streams[name] = (frozenset(symbols), task)

    async def _stream(self, p: MarketDataProvider, symbols: list[str]) -> None:
        delay = 2.0
        while True:
            try:
                async for quotes in p.stream_quotes(symbols):
                    if not self.streaming.get(p.name):
                        self.streaming[p.name] = True
                        self._market.mark_ok(p.name)
                        log.info("stream_connected", provider=p.name, symbols=len(symbols))
                    delay = 2.0
                    self._accept(quotes)
            except ProviderError as exc:
                self.streaming[p.name] = False
                log.warning("stream_lost", provider=p.name, error=str(exc)[:200], retry_in=delay)
            await asyncio.sleep(delay)  # mientras tanto, los precios llegan por consulta periódica
            delay = min(60.0, delay * 2)

    def _accept(self, quotes: list[Quote]) -> None:
        self._market.put_quotes(quotes)
        for q in quotes:
            best = self._market.cached_quote(q.symbol)
            if best is q or (best is not None and best.provider == q.provider):
                self._pending[q.symbol] = q

    async def _poll_loop(self) -> None:
        symbols = await self._followed()
        if old := [s for s in symbols if self._is_old(self._market.cached_quote(s))]:
            self._accept(list((await self._market.refresh_quotes(old)).values()))
        for provider, s in await self._positions():
            if self._is_old(self._market.quotes.get((provider, s))):
                try:
                    self._accept(list((await self._market.provider(provider).fetch_quotes([s])).values()))
                except (ProviderError, DartanError) as exc:
                    log.warning("position_quote_failed", symbol=s, provider=provider, error=str(exc)[:200])
        await self._connection(symbols)

    async def _connection(self, symbols: list[str]) -> None:
        if not symbols:
            return
        alive = any(self._market.fresh(self._market.cached_quote(s)) for s in symbols)
        if alive:
            if self.connected is False:
                await self._alerts.system("disconnect", "Los precios vuelven a llegar. Todo funciona de nuevo.", severity="info")
            self.connected, self._down_since = True, None
            return
        self._down_since = self._down_since or time.time()
        if self.connected is not False and time.time() - self._down_since > 30:
            self.connected = False
            await self._alerts.system(
                "disconnect",
                "No llegan precios: ningún proveedor responde. Hasta que vuelvan, la aplicación no puede cerrar sola tus operaciones simuladas.",
                severity="critical",
            )

    async def _flush_loop(self) -> None:
        """Agrupa los precios de cada segundo en un solo mensaje."""
        if not self._pending:
            return
        batch, self._pending = self._pending, {}
        self._bus.publish("quotes", [q.as_dict() for q in batch.values()])
        await self._alerts.on_prices({s: q.last for s, q in batch.items()})

    async def _paper_loop(self) -> None:
        for user_id in await self._paper.users():
            await self._paper.tick(user_id)
        await self._each("tick")

    async def _each(self, turn: str) -> None:
        """El fallo de un bot no deja sin su turno a los demás."""

        async def one(bot: LeverageService) -> None:
            try:
                await getattr(bot, turn)()
            except Exception:
                log.exception("bot_failed", bot=bot.NAME, turn=turn)

        await asyncio.gather(*(one(bot) for bot in self._bots))

    async def _positions(self) -> list[tuple[str, str]]:
        own = [await s.open_symbols() for s in (self._paper, *self._bots)]
        return sorted({pair for pairs in own for pair in pairs})

    async def _strategy_loop(self) -> None:
        BACKGROUND.set(True)
        await self._strategies.step()

    async def _look_loop(self) -> None:
        await self._eye.look()

    @staticmethod
    def _deciding(bot: LeverageService):
        """Cada segundo, las decisiones. Cada bot a su ritmo: el que está abriendo algo no hace esperar a los demás."""

        async def step() -> None:
            await bot.step()

        step.__name__ = f"{bot.AUDIT}_step"
        return step

    async def _prepare_loop(self) -> None:
        """Las velas nuevas y el repaso de lo aprendido, sin frenar las decisiones."""
        BACKGROUND.set(True)
        if self._eye.watching() or await self._bot.active() or await self._leverage.active():
            await self._eye.refresh()
        await self._each("prepare")
        await self._forecast.prepare()

    async def _moves_loop(self) -> None:
        BACKGROUND.set(True)
        await self._moves.step()

    # ---- velas -------------------------------------------------------------------
    async def _scan_loop(self) -> None:
        BACKGROUND.set(True)
        async with self._sessions() as db:
            extra = (
                await db.scalars(
                    select(AlertRule.timeframe).where(AlertRule.enabled, AlertRule.timeframe.is_not(None)).distinct()
                )
            ).all()
        now = time.time()
        for tf in sorted({*self._settings.scan_tfs, *extra}, key=TF_SECONDS.get):
            size = TF_SECONDS[tf]
            for symbol in await self.watched():
                key = (symbol, tf)
                # Con 5 segundos de margen para que el exchange publique la vela recién cerrada.
                if now < self._scanned.get(key, 0) + 2 * size + 5 or self._retry.get(key, 0) > now:
                    continue
                try:
                    done = await self.scan(symbol, tf)
                except DartanError as exc:
                    log.warning("scan_failed", symbol=symbol, timeframe=tf, error=exc.message)
                    done = False
                if not done:
                    self._retry[key] = time.time() + 30
        self.last_scan = time.time()

    async def scan(self, symbol: str, tf: str) -> bool:
        """False si la última vela cerrada aún no está disponible y hay que reintentar."""
        cs, state, ev = await self._analysis.full(symbol, tf)
        if not cs.quality.usable or cs.quality.last_closed + 2 * TF_SECONDS[tf] <= time.time():
            return False
        if state is None or ev is None:  # mercado reciente, sin historia suficiente: se revisa en la próxima vela
            self._scanned[(symbol, tf)] = cs.quality.last_closed
            return True
        signal = None
        if ev.direction:
            signal = {
                "provider": cs.provider,
                "market": cs.market,
                "symbol": symbol,
                "timeframe": tf,
                "candle_time": state.candle_time,
                "direction": ev.direction,
                "score": ev.score,
                "price": state.close,
                "simulated": cs.simulated,
                "detail": signal_detail(ev, state),
            }
            async with self._sessions() as db:
                await db.execute(upsert_ignore(db, Signal, [signal]))
                await db.commit()
            self._bus.publish(
                "signal", {"symbol": symbol, "timeframe": tf, "direction": ev.direction, "score": ev.score}
            )
        await self._alerts.on_candle(symbol, tf, state, signal and alert_facts(ev), cs.simulated)
        self._scanned[(symbol, tf)] = state.candle_time
        return True


def alert_facts(ev) -> dict:
    agree = sum(e["verdict"] == "for" for e in ev.evidence)
    return {"side": ev.direction, "trigger": ev.triggers[0], "agree": agree, "score": ev.score}


def signal_detail(ev, state) -> dict:
    return {
        "summary": ev.summary,
        "triggers": ev.triggers,
        "evidence": ev.evidence,
        "risks": ev.risks,
        "plan": ev.plan,
        "higher": ev.higher,
        "trend": state.label,
        "phase": state.phase,
        "indicators": state.indicators,
        "conditions": [{"label": c.label, "bias": c.bias, "detail": c.detail} for c in state.conditions],
    }
