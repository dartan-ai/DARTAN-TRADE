"""Cuenta de simulación. Usa precios y libros de órdenes de mercado; nunca envía órdenes a un exchange."""

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts.service import AlertService
from app.analysis.trend import _n, price_text
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.errors import Conflict, DartanError, MarketDataUnavailable, NotFound, RiskRejected
from app.core.events import EventBus
from app.core.logging import get_logger
from app.db.audit import audit
from app.db.models import EquityPoint, PaperAccount, PaperPosition, RiskSettings
from app.market.service import MarketService
from app.paper.execution import Fill, simulate_fill
from app.risk.engine import (
    QTY_STEP,
    Check,
    Held,
    Limits,
    Order,
    State,
    breaker_for,
    breakeven,
    check_order,
    loss_per_unit,
    position_size,
)
from app.services.analysis import AnalysisService
from app.strategies.library import STRATEGIES

log = get_logger("paper")
D = Decimal

NAMES = {k: s.name for k, s in STRATEGIES.items()} | {"bot": "Bot automático"}
REASONS = {
    "manual": "Cierre manual",
    "stop_loss": "Stop-loss",
    "trailing_stop": "Trailing stop",
    "take_profit": "Take-profit",
    "emergency": "Parada de emergencia",
    "strategy": "Regla de la estrategia",
    "bot": "Decisión del bot",
    "bot_stop": "Bot detenido a mano",
    "bot_trim": "Pesaba demasiado",
}
CLOSED_BY = {  # motivos que generan un aviso
    "stop_loss": "al llegar a su límite de pérdida (stop-loss)",
    "trailing_stop": "al llegar a su límite móvil, que sube con el precio (trailing stop)",
    "take_profit": "al llegar a su objetivo (take-profit)",
}


def dec(x: float) -> Decimal:
    return D(str(x))


@dataclass
class OrderRequest:
    client_order_id: str
    symbol: str
    stop_loss: Decimal
    take_profit: Decimal | None = None
    trailing_pct: float | None = None
    qty: Decimal | None = None  # None: la calcula el motor de riesgo
    amount: Decimal | None = None  # dinero que se quiere gastar, comisión incluida
    signal_id: int | None = None
    strategy: str | None = None


@dataclass
class Prepared:
    qty: Decimal
    sized_by: str | None
    fill: Fill | None
    checks: list[Check]
    provider: str
    market: str
    simulated: bool
    risk_amount: Decimal
    breakeven: Decimal
    target_profit: Decimal | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.fill is not None and self.error is None and all(c.ok for c in self.checks)


class PaperService:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        market: MarketService,
        analysis: AnalysisService,
        alerts: AlertService,
        bus: EventBus,
        settings: Settings,
    ) -> None:
        self._sessions, self._market, self._analysis = sessions, market, analysis
        self._alerts, self._bus, self._settings = alerts, bus, settings
        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    # ---- lectura -----------------------------------------------------------
    async def bootstrap(self, db: AsyncSession, user_id: int) -> None:
        capital = dec(self._settings.paper_initial_capital)
        db.add(RiskSettings(user_id=user_id))
        db.add(
            PaperAccount(
                user_id=user_id,
                initial_capital=capital,
                cash=capital,
                peak_equity=capital,
                day=utcnow().strftime("%Y-%m-%d"),
                day_start_equity=capital,
            )
        )
        db.add(EquityPoint(user_id=user_id, generation=1, equity=capital, cash=capital))

    async def _account(self, db: AsyncSession, user_id: int, lock: bool = False) -> PaperAccount:
        q = select(PaperAccount).where(PaperAccount.user_id == user_id)
        account = await db.scalar(q.with_for_update() if lock else q)
        if account is None:
            raise NotFound("La cuenta simulada no existe")
        return account

    async def _open(self, db: AsyncSession, a: PaperAccount) -> list[PaperPosition]:
        q = (
            select(PaperPosition)
            .where(
                PaperPosition.user_id == a.user_id,
                PaperPosition.generation == a.generation,
                PaperPosition.status == "open",
            )
            .order_by(PaperPosition.id)
        )
        return list((await db.scalars(q)).all())

    def _mark(self, p: PaperPosition) -> tuple[Decimal, bool]:
        """Precio de salida posible (bid) del mismo proveedor en que se abrió, y si es reciente."""
        q = self._market.cached_quote(p.symbol, p.provider)
        if q is None:
            return p.entry_price, False
        return dec(q.bid or q.last), self._market.fresh(q)

    def _state(
        self,
        a: PaperAccount,
        risk: RiskSettings,
        positions: list[PaperPosition],
        correlations: dict[str, float | None] | None = None,
    ) -> State:
        marks = [(p, *self._mark(p)) for p in positions]
        equity = a.cash + sum((p.qty * m for p, m, _ in marks), D(0))
        return State(
            equity=equity,
            cash=a.cash,
            day_start_equity=a.day_start_equity,
            peak_equity=max(a.peak_equity, equity),
            positions=[Held(p.symbol, p.qty * m, (correlations or {}).get(p.symbol)) for p, m, _ in marks],
            kill_switch=risk.kill_switch,
            breaker_reason=risk.breaker_reason,
            prices_reliable=all(f for *_, f in marks),
            trading=risk.mode != "analysis",
        )

    @staticmethod
    def limits(r: RiskSettings) -> Limits:
        return Limits(**{k: getattr(r, k) for k in Limits.__dataclass_fields__})

    def position_dict(self, p: PaperPosition) -> dict:
        mark, fresh = self._mark(p)
        out = {
            "id": p.id,
            "symbol": p.symbol,
            "provider": p.provider,
            "market": p.market,
            "simulated_data": p.simulated_data,
            "status": p.status,
            "qty": float(p.qty),
            "entry_price": float(p.entry_price),
            "entry_fee": float(p.entry_fee),
            "stop_loss": float(p.stop_loss),
            "take_profit": float(p.take_profit) if p.take_profit else None,
            "trailing_pct": p.trailing_pct,
            "initial_risk": float(p.initial_risk),
            "signal_id": p.signal_id,
            "strategy": NAMES.get(p.strategy, p.strategy),
            "opened_at": p.opened_at.isoformat(),
        }
        if p.status == "open":
            pnl = p.qty * (mark - p.entry_price) - p.entry_fee
            out |= {"mark": float(mark), "mark_fresh": fresh, "value": float(p.qty * mark)}
        else:
            pnl = p.realized_pnl or D(0)
            out |= {
                "exit_price": float(p.exit_price),
                "exit_fee": float(p.exit_fee),
                "exit_reason": p.exit_reason,
                "exit_label": REASONS.get(p.exit_reason, p.exit_reason),
                "closed_at": p.closed_at.isoformat(),
            }
        out |= {
            "pnl": float(pnl),
            "pnl_pct": float(pnl / (p.qty * p.entry_price) * 100),
            "r_multiple": float(pnl / p.initial_risk) if p.initial_risk else None,
        }
        return out

    async def summary(self, user_id: int) -> dict:
        async with self._sessions() as db:
            a = await self._account(db, user_id)
            risk = await db.get(RiskSettings, user_id)
            positions = await self._open(db, a)
            s = self._state(a, risk, positions)
            realized = sum(
                (
                    await db.scalars(
                        select(PaperPosition.realized_pnl).where(
                            PaperPosition.user_id == user_id,
                            PaperPosition.generation == a.generation,
                            PaperPosition.status == "closed",
                        )
                    )
                ).all(),
                D(0),
            )
        items = [self.position_dict(p) for p in positions]
        return {
            "simulated_account": True,
            "initial_capital": float(a.initial_capital),
            "equity": float(s.equity),
            "cash": float(a.cash),
            "invested": float(s.exposure),
            "exposure_pct": float(s.exposure / s.equity * 100) if s.equity else 0,
            "realized_pnl": float(realized),
            "unrealized_pnl": sum(i["pnl"] for i in items),
            "total_pnl": float(s.equity - a.initial_capital),
            "total_pnl_pct": float((s.equity / a.initial_capital - 1) * 100),
            "day_pnl": float(s.equity - a.day_start_equity),
            "daily_loss_pct": s.daily_loss_pct,
            "drawdown_pct": s.drawdown_pct,
            "fee_pct": a.fee_pct,
            "slippage_bps": a.slippage_bps,
            "prices_reliable": s.prices_reliable,
            "started_at": a.started_at.isoformat(),
            "positions": items,
        }

    async def closed_trades(
        self,
        db: AsyncSession,
        user_id: int,
        symbol: str | None = None,
        start: datetime | None = None,
        end: datetime | None = None,
        strategy: str | None = None,
    ) -> list[PaperPosition]:
        a = await self._account(db, user_id)
        q = select(PaperPosition).where(
            PaperPosition.user_id == user_id, PaperPosition.generation == a.generation, PaperPosition.status == "closed"
        )
        if symbol:
            q = q.where(PaperPosition.symbol == symbol)
        if strategy:
            q = q.where(PaperPosition.strategy.is_(None) if strategy == "manual" else PaperPosition.strategy == strategy)
        if start:
            q = q.where(PaperPosition.closed_at >= start)
        if end:
            q = q.where(PaperPosition.closed_at < end)
        return list((await db.scalars(q.order_by(PaperPosition.closed_at.desc(), PaperPosition.id.desc()))).all())

    async def equity_curve(self, user_id: int, max_points: int = 600) -> list[dict]:
        async with self._sessions() as db:
            a = await self._account(db, user_id)
            points = (
                await db.scalars(
                    select(EquityPoint)
                    .where(EquityPoint.user_id == user_id, EquityPoint.generation == a.generation)
                    .order_by(EquityPoint.at, EquityPoint.id)
                )
            ).all()
        step = max(1, len(points) // max_points)
        chosen = [*points[::step], *([points[-1]] if points and (len(points) - 1) % step else [])]
        return [{"time": int(p.at.timestamp()), "equity": float(p.equity), "cash": float(p.cash)} for p in chosen]

    # ---- órdenes -------------------------------------------------------------
    async def _prepare(
        self, db: AsyncSession, user_id: int, req: OrderRequest, lock: bool = False
    ) -> tuple[Prepared, PaperAccount]:
        currency = self._settings.quote_currency.upper()
        if not req.symbol.endswith(f"/{currency}"):
            raise DartanError(f"La cuenta de práctica es en {currency}: solo admite activos con precio en {currency}")
        # Las consultas de red van antes de bloquear filas en la base de datos.
        await self._market.require_open(req.symbol)
        book = await self._market.order_book(req.symbol)
        held = await self._open(db, await self._account(db, user_id))
        correlations = {
            p.symbol: await self._analysis.correlation(req.symbol, p.symbol) for p in held if p.symbol != req.symbol
        }
        a = await self._account(db, user_id, lock)
        positions = await self._open(db, a)
        risk = await db.get(RiskSettings, user_id, populate_existing=True)
        state, limits = self._state(a, risk, positions, correlations), self.limits(risk)
        ask = dec(book.asks[0][0]) * (1 + dec(a.slippage_bps) / 10_000)
        sized_by, fill, error, qty = None, None, None, req.qty
        if req.amount is not None:
            qty = (req.amount / (ask * (1 + dec(a.fee_pct) / 100))).quantize(QTY_STEP, rounding=ROUND_DOWN)
        elif qty is None:
            qty, sized_by = position_size(state, limits, req.symbol, ask, req.stop_loss, a.fee_pct, a.slippage_bps)
        try:
            if qty > 0:
                fill = simulate_fill(book, "buy", qty, a.fee_pct, a.slippage_bps)
                if req.amount is not None and fill.price > ask:
                    qty = (req.amount / (fill.price * (1 + dec(a.fee_pct) / 100))).quantize(QTY_STEP, rounding=ROUND_DOWN)
                    fill = simulate_fill(book, "buy", qty, a.fee_pct, a.slippage_bps) if qty > 0 else None
                elif req.qty is None and fill.price > ask:  # la profundidad consumida encarece la entrada
                    qty, sized_by = position_size(
                        state, limits, req.symbol, fill.price, req.stop_loss, a.fee_pct, a.slippage_bps
                    )
                    fill = simulate_fill(book, "buy", qty, a.fee_pct, a.slippage_bps) if qty > 0 else None
        except DartanError as exc:
            fill, error = None, exc.message
        entry = fill.price if fill else ask
        checks = check_order(
            state, limits, Order(req.symbol, qty, entry, req.stop_loss, req.take_profit, a.fee_pct, a.slippage_bps)
        )
        bid = dec(book.bids[0][0])
        if req.stop_loss >= bid:
            error = error or f"El stop debe quedar por debajo del precio de venta actual ({price_text(float(bid))})"
        risk_amount = (
            qty * loss_per_unit(entry, req.stop_loss, a.fee_pct, a.slippage_bps) if req.stop_loss < entry else D(0)
        )
        even = breakeven(entry, a.fee_pct, a.slippage_bps)
        # La misma cuenta que en el stop: lo que se «pierde» al vender en el objetivo, con el signo cambiado.
        gain = -qty * loss_per_unit(entry, req.take_profit, a.fee_pct, a.slippage_bps) if req.take_profit else None
        return Prepared(
            qty, sized_by, fill, checks, book.provider, book.market, book.simulated, risk_amount, even, gain, error
        ), a

    async def preview(self, user_id: int, req: OrderRequest) -> Prepared:
        async with self._sessions() as db:
            return (await self._prepare(db, user_id, req))[0]

    async def place(self, user_id: int, req: OrderRequest) -> PaperPosition:
        async with self._locks[user_id], self._sessions() as db:
            existing = await db.scalar(
                select(PaperPosition).where(
                    PaperPosition.user_id == user_id, PaperPosition.client_order_id == req.client_order_id
                )
            )
            if existing:  # reintento de la misma orden: se devuelve la original, no se duplica
                if existing.symbol != req.symbol:
                    raise Conflict("Ese identificador de orden ya se usó con otro activo")
                return existing
            prep, a = await self._prepare(db, user_id, req, lock=True)
            failed = [c for c in prep.checks if not c.ok]
            if not prep.ok or prep.fill is None:
                message = prep.error or (
                    f"{failed[0].label}: {failed[0].detail}" if failed else "No se pudo simular la ejecución"
                )
                audit(
                    db,
                    user_id,
                    "paper.order_rejected",
                    symbol=req.symbol,
                    qty=str(prep.qty),
                    strategy=req.strategy,
                    reason=message,
                    failed=[c.code for c in failed],
                )
                await db.commit()
                raise RiskRejected(message, details=[c.as_dict() for c in prep.checks])
            f = prep.fill
            p = PaperPosition(
                user_id=user_id,
                generation=a.generation,
                client_order_id=req.client_order_id,
                symbol=req.symbol,
                provider=prep.provider,
                market=prep.market,
                simulated_data=prep.simulated,
                qty=prep.qty,
                entry_price=f.price,
                entry_reference=f.reference,
                entry_fee=f.fee,
                stop_loss=req.stop_loss,
                take_profit=req.take_profit,
                trailing_pct=req.trailing_pct,
                high_water=f.price,
                initial_risk=prep.risk_amount,
                signal_id=req.signal_id,
                strategy=req.strategy,
            )
            a.cash -= prep.qty * f.price + f.fee
            db.add(p)
            await db.flush()
            audit(
                db,
                user_id,
                "paper.order_filled",
                position_id=p.id,
                symbol=p.symbol,
                qty=str(p.qty),
                price=str(f.price),
                fee=str(f.fee),
                stop=str(p.stop_loss),
                provider=p.provider,
                strategy=p.strategy,
            )
            await db.commit()
        self._changed(user_id)
        return p

    @staticmethod
    def _split(p: PaperPosition, qty: Decimal) -> PaperPosition:
        """Separa una parte de la posición, con su comisión y su riesgo, para venderla sin cerrar el resto."""
        k = qty / p.qty
        part = PaperPosition(
            **{c.key: getattr(p, c.key) for c in PaperPosition.__table__.columns if c.key != "id"}
            | {"client_order_id": f"parte-{uuid4().hex}", "qty": qty, "entry_fee": p.entry_fee * k, "initial_risk": p.initial_risk * k}
        )
        p.qty, p.entry_fee, p.initial_risk = p.qty - qty, p.entry_fee - part.entry_fee, p.initial_risk - part.initial_risk
        return part

    async def close(
        self, user_id: int, position_id: int, reason: str = "manual", qty: Decimal | None = None
    ) -> PaperPosition:
        """Cierra la posición o, con `qty`, solo esa cantidad. Devuelve la operación cerrada."""
        async with self._locks[user_id]:
            async with self._sessions() as db:
                p = await db.get(PaperPosition, position_id)
                if p is None or p.user_id != user_id:
                    raise NotFound("La posición no existe")
                if p.status != "open":
                    raise Conflict("La posición ya está cerrada")
                await self._market.require_open(p.symbol, p.provider)
                book = await self._market.order_book(p.symbol, p.provider)
                a = await self._account(db, user_id, lock=True)
                if p.generation != a.generation:
                    raise Conflict("La posición pertenece a una cuenta reiniciada")
                if qty is not None and not 0 < qty <= p.qty:
                    raise DartanError("La cantidad debe ser positiva y no superar la que tienes")
                if qty is not None and qty < p.qty:
                    p = self._split(p, qty)
                    db.add(p)
                    await db.flush()
                f = simulate_fill(book, "sell", p.qty, a.fee_pct, a.slippage_bps)
                p.status, p.exit_price, p.exit_reference, p.exit_fee = "closed", f.price, f.reference, f.fee
                p.exit_reason, p.closed_at = reason, utcnow()
                p.realized_pnl = p.qty * (f.price - p.entry_price) - p.entry_fee - f.fee
                a.cash += p.qty * f.price - f.fee
                audit(
                    db,
                    user_id,
                    "paper.position_closed",
                    position_id=p.id,
                    symbol=p.symbol,
                    price=str(f.price),
                    reason=reason,
                    pnl=str(p.realized_pnl),
                )
                others = [o for o in await self._open(db, a) if o.id != p.id]
                equity = a.cash + sum((o.qty * self._mark(o)[0] for o in others), D(0))
                db.add(EquityPoint(user_id=user_id, generation=a.generation, equity=equity, cash=a.cash))
                await db.commit()
        kind = {"stop_loss": "stop_loss", "trailing_stop": "stop_loss", "take_profit": "take_profit"}.get(reason)
        if kind:
            tag = "[SIMULADO] " if p.simulated_data else ""
            await self._alerts.system(
                kind,
                f"{tag}{p.symbol}: la operación simulada se ha cerrado sola a {price_text(float(p.exit_price))}, {CLOSED_BY[reason]}. "
                f"Resultado: {'ganancia' if p.realized_pnl > 0 else 'pérdida'} de {_n(abs(float(p.realized_pnl)))} "
                f"{p.symbol.split('/')[1]}, comisiones incluidas.",
                user_id=user_id,
                symbol=p.symbol,
                dedupe=f"position:{p.id}",
            )
        self._changed(user_id)
        return p

    async def modify(
        self,
        user_id: int,
        position_id: int,
        stop_loss: Decimal | None,
        take_profit: Decimal | None,
        trailing_pct: float | None,
        fields: set[str],
    ) -> PaperPosition:
        async with self._locks[user_id], self._sessions() as db:
            p = await db.get(PaperPosition, position_id)
            if p is None or p.user_id != user_id or p.status != "open":
                raise NotFound("La posición no existe o ya está cerrada")
            mark, fresh = self._mark(p)
            if not fresh:
                raise MarketDataUnavailable("No hay un precio reciente para validar el cambio")
            if "stop_loss" in fields:
                if stop_loss is None or not D(0) < stop_loss < mark:
                    raise DartanError("El stop debe ser positivo y quedar por debajo del precio actual")
                if stop_loss < p.stop_loss:
                    # Alejar el stop aumentaría el riesgo ya aprobado.
                    raise RiskRejected("El stop solo se puede subir: bajarlo aumentaría el riesgo aprobado")
                p.stop_loss = stop_loss
            if "take_profit" in fields:
                if take_profit is not None and take_profit <= mark:
                    raise DartanError("El take-profit debe quedar por encima del precio actual")
                p.take_profit = take_profit
            if "trailing_pct" in fields:
                p.trailing_pct = trailing_pct
            audit(
                db,
                user_id,
                "paper.position_modified",
                position_id=p.id,
                stop=str(p.stop_loss),
                target=str(p.take_profit),
                trailing=p.trailing_pct,
            )
            await db.commit()
        self._changed(user_id)
        return p

    async def emergency(self, user_id: int) -> dict:
        """Bloquea órdenes nuevas primero y después cierra todo lo abierto."""
        async with self._locks[user_id], self._sessions() as db:
            risk = await db.get(RiskSettings, user_id)
            risk.kill_switch = True
            audit(db, user_id, "risk.emergency_stop")
            ids = [p.id for p in await self._open(db, await self._account(db, user_id))]
            await db.commit()
        closed, failed = [], []
        for pid in ids:
            try:
                closed.append((await self.close(user_id, pid, "emergency")).id)
            except DartanError as exc:
                failed.append({"id": pid, "error": exc.message})
        self._changed(user_id)
        return {"closed": closed, "failed": failed}

    async def reset(self, user_id: int, capital: Decimal, fee_pct: float, slippage_bps: float) -> None:
        """Empieza una cuenta nueva. Las operaciones anteriores se conservan con su número de generación."""
        async with self._locks[user_id], self._sessions() as db:
            a = await self._account(db, user_id, lock=True)
            if await self._open(db, a):
                raise Conflict("Cierra las posiciones abiertas antes de reiniciar la cuenta")
            a.initial_capital = a.cash = a.peak_equity = a.day_start_equity = capital
            a.day, a.fee_pct, a.slippage_bps = utcnow().strftime("%Y-%m-%d"), fee_pct, slippage_bps
            a.generation += 1
            a.started_at = utcnow()
            risk = await db.get(RiskSettings, user_id)
            risk.breaker_reason = risk.breaker_until = None
            db.add(EquityPoint(user_id=user_id, generation=a.generation, equity=capital, cash=capital))
            audit(db, user_id, "paper.account_reset", capital=str(capital), fee_pct=fee_pct, slippage_bps=slippage_bps)
            await db.commit()
        self._changed(user_id)

    async def rearm(self, user_id: int) -> None:
        """Rearme manual tras un drawdown: el máximo de referencia pasa a ser el capital actual."""
        async with self._locks[user_id], self._sessions() as db:
            risk = await db.get(RiskSettings, user_id)
            if not risk.breaker_reason:
                return
            if risk.breaker_until:
                raise Conflict("El límite diario se levanta solo a las 00:00 UTC")
            a = await self._account(db, user_id, lock=True)
            a.peak_equity = self._state(a, risk, await self._open(db, a)).equity
            audit(db, user_id, "risk.breaker_rearmed", reason=risk.breaker_reason)
            risk.breaker_reason = None
            await db.commit()
        self._changed(user_id)

    # ---- vigilancia ---------------------------------------------------------------
    async def users(self) -> list[int]:
        async with self._sessions() as db:
            return list((await db.scalars(select(PaperAccount.user_id))).all())

    async def open_symbols(self) -> list[tuple[str, str]]:
        """(proveedor, símbolo) de las posiciones abiertas: necesitan precio aunque no estén en la lista."""
        async with self._sessions() as db:
            q = (
                select(PaperPosition.provider, PaperPosition.symbol)
                .join(
                    PaperAccount,
                    (PaperAccount.user_id == PaperPosition.user_id)
                    & (PaperAccount.generation == PaperPosition.generation),
                )
                .where(PaperPosition.status == "open")
                .distinct()
            )
            return [(r[0], r[1]) for r in (await db.execute(q)).all()]

    async def tick(self, user_id: int) -> None:
        """Revisa salidas, límites de pérdidas y curva de capital con los últimos precios."""
        to_close: list[tuple[int, str]] = []
        async with self._locks[user_id], self._sessions() as db:
            a = await self._account(db, user_id)
            for p in await self._open(db, a):
                mark, fresh = self._mark(p)
                if not fresh or not await self._market.is_open(p.symbol, p.provider):
                    continue  # sin precio reciente o con la bolsa cerrada no se puede vender
                if p.trailing_pct:
                    p.high_water = max(p.high_water, mark)
                    trail = p.high_water * (1 - dec(p.trailing_pct) / 100)
                    if trail > p.stop_loss and mark > p.entry_price:
                        p.stop_loss = trail
                if mark <= p.stop_loss:
                    to_close.append(
                        (p.id, "trailing_stop" if p.trailing_pct and p.stop_loss >= p.entry_price else "stop_loss")
                    )
                elif p.take_profit and mark >= p.take_profit:
                    to_close.append((p.id, "take_profit"))
            await db.commit()
        for pid, reason in to_close:
            try:
                await self.close(user_id, pid, reason)
            except DartanError as exc:
                log.error("exit_failed", position_id=pid, reason=reason, error=exc.message)
        await self._guard(user_id)

    async def _guard(self, user_id: int) -> None:
        now, tripped = utcnow(), None
        async with self._locks[user_id], self._sessions() as db:
            a = await self._account(db, user_id, lock=True)
            risk = await db.get(RiskSettings, user_id)
            state = self._state(a, risk, await self._open(db, a))
            if not state.prices_reliable:
                return
            today = now.strftime("%Y-%m-%d")
            if a.day != today:
                a.day, a.day_start_equity = today, state.equity
                state = self._state(a, risk, await self._open(db, a))
            a.peak_equity = max(a.peak_equity, state.equity)
            if risk.breaker_until and now >= risk.breaker_until:
                audit(db, user_id, "risk.breaker_expired", reason=risk.breaker_reason)
                risk.breaker_reason = risk.breaker_until = None
            if not risk.breaker_reason and (hit := breaker_for(state, self.limits(risk))):
                tripped, manual = hit
                midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                risk.breaker_reason, risk.breaker_until = tripped, None if manual else midnight
                audit(db, user_id, "risk.breaker_tripped", reason=tripped)
            last = await db.scalar(
                select(func.max(EquityPoint.at)).where(
                    EquityPoint.user_id == user_id, EquityPoint.generation == a.generation
                )
            )
            if last is None or now - last >= timedelta(minutes=5):
                db.add(EquityPoint(user_id=user_id, generation=a.generation, equity=state.equity, cash=a.cash))
            await db.commit()
        if tripped:
            await self._alerts.system(
                "loss_limit",
                f"{tripped}. Las compras nuevas quedan bloqueadas.",
                user_id=user_id,
                severity="critical",
                dedupe=f"breaker:{now:%Y-%m-%d}:{tripped[:40]}",
            )
            self._changed(user_id)

    def _changed(self, user_id: int) -> None:
        self._bus.publish("account", {"user_id": user_id})
