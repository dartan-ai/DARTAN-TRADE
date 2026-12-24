"""Los dos bots que siguen las velas diarias, en cualquier segundo y al alza y a la baja: uno sin apalancar y otro que mueve L veces lo que pone.

Imitan un contrato perpetuo: comisión sobre todo lo movido, financiación por horas y liquidación. Cada uno lleva sus
propias cuentas, con dinero ficticio, sin tocar la cuenta de práctica. No existe ninguna vía hacia dinero real.
"""

import asyncio
import json
import math
from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import ClassVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts.service import AlertService
from app.analysis.trend import _n, price_text
from app.bot import rules
from app.bot.eye import Eye, explained, strength
from app.bot.live import is_token
from app.bot.rules import Reading
from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import Conflict, DartanError
from app.core.logging import get_logger
from app.db.audit import audit
from app.db.models import AlertRule, LeverageBot, LeverageTrade, PlainBot, PlainTrade, RiskSettings
from app.market.service import CLOSED, MarketService
from app.paper.execution import simulate_fill
from app.plans.service import FEE_TOKENS

log = get_logger("leverage")
D = Decimal
KEY, DAY = "bot", TF_SECONDS["1d"]
LATE = 300  # segundos sin mirar el mercado para avisar en pantalla
EVERY = 60  # segundos entre intentos cuando falta algún dato
GROW = 0.5  # agranda una operación cuando le falta al menos la mitad de lo que ya tiene
GROWN = " Después la agrandó hasta mover "
PASS = 10  # segundos entre repasos completos si ninguna condición cambia
DIARY = 60
LEVELS = (2, 3, 5, 10)
FEE_PCT, SLIPPAGE_BPS = 0.05, 5.0  # comisión de Kraken Futures para quien compra al momento
MAINTENANCE = 0.05  # si lo que queda baja de esta parte de lo movido, se liquida
FUNDING_DAY = 0.0003  # media de las 12 monedas de 2020 a 2025
EVIDENCE = json.loads((Path(__file__).parent / "leverage.json").read_text(encoding="utf-8"))
WHY = {
    "stop_loss": "Límite de pérdida", "signal": "La subida se ha acabado", "trim": "Pesaba demasiado",
    "manual": "Vender todo y apagar", "liquidation": "Liquidada", "goal": "Objetivo alcanzado", "ruin": "Fin del intento",
    "target": "Ganancia buscada", "time": "Pasaron 15 minutos",
}  # fmt: skip
WORDS = {1: "al alza", -1: "a la baja"}
MINUTE_ON = "Ahora puede abrir y cerrar operaciones en cualquier segundo."
MINUTE_OFF = "Ahora solo opera una vez al día, con el precio de cierre."
BOTH_ON = "Ahora apuesta también a la baja: abre operaciones que ganan si el precio cae."
BOTH_OFF = "Ahora solo apuesta al alza. Lo que tenga abierto a la baja lo cierra cuando acabe la bajada o llegue a su límite."


def _pct(x: float, d: int = 1) -> str:
    return f"{_n(x, d)} %"


def _many(n: int, side: int) -> str:
    return f"{n} de {len(rules.CHECKS)} condiciones {WORDS[side]}"


def _note(state: dict, kind: str, symbol: str | None, text: str) -> None:
    entry = {"at": utcnow().isoformat(), "kind": kind, "symbol": symbol, "text": text}
    state["diary"] = [entry, *state.get("diary", [])][:DIARY]


def _tell(state: dict, news: list[tuple[str, str | None, str]]) -> None:
    for kind, symbol, text in news:
        _note(state, kind, symbol, text)


def fee_of(symbol: str) -> float:
    return FEE_TOKENS if is_token(symbol) else FEE_PCT


def _dec(x: float) -> Decimal:
    return D(str(round(x, 8)))


class LeverageService:
    Bot, Trade = LeverageBot, LeverageTrade
    LEVELS, EVIDENCE, NAME, AUDIT = LEVELS, EVIDENCE, "Bot apalancado", "leverage"
    DAILY_LOSS, BUDGET = 100.0, 500  # 100: sin tope
    TEXTS: ClassVar[dict[str, tuple[str, str]]] = {}  # condiciones que apunta al abrir, al alza y a la baja

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], market: MarketService, alerts: AlertService, eye: Eye, currency: str
    ) -> None:
        self._sessions, self._market, self._alerts, self._eye, self._currency = sessions, market, alerts, eye, currency
        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._tried: dict[int, float] = {}
        self._acted: dict[int, tuple[tuple, float]] = {}
        self._looked: dict[int, float] = {}
        self._born = market._clock()
        self.told: Callable[[str], Awaitable[dict]] | None = None  # lo pone el contenedor: SocialService.context

    async def _context(self, symbol: str) -> dict:
        """Qué se decía y qué venía al abrir. Se apunta para aprender; no decide nada."""
        return await self.told(symbol) if self.told else {}

    # ---- cuentas ----------------------------------------------------------------------
    async def _load(self, user_id: int) -> tuple[LeverageBot, list[LeverageTrade]]:
        async with self._sessions() as db:
            c = await db.get(self.Bot, user_id)
            if c is None:
                c = self.Bot(user_id=user_id, enabled=False, budget=D(self.BUDGET), daily_loss_pct=self.DAILY_LOSS, leverage=self.LEVELS[0], minute=True, both=True, run=1, state={})
            q = select(self.Trade).where(self.Trade.user_id == user_id, self.Trade.run == c.run).order_by(self.Trade.id)
            return c, list((await db.scalars(q)).all())

    def _shut(self, symbol: str) -> bool:
        """Con la bolsa cerrada hay precio, pero no se puede comprar ni vender."""
        return any(symbol in p.closed for p in self._market.providers)

    def _mark(self, t: LeverageTrade) -> tuple[float, bool]:
        q = self._market.cached_quote(t.symbol, t.provider)
        if q and self._shut(t.symbol):
            return q.last, True  # vale el último precio hasta que abra: no debe frenar lo demás
        return ((q.bid if t.side > 0 else q.ask) or q.last, self._market.fresh(q)) if q else (float(t.entry_price), False)

    def _funding(self, t: LeverageTrade, price: float) -> float:
        """Lo pagado más lo que se debe desde la última vez que se anotó. A la baja no se cobra ni se paga."""
        if t.side < 0:
            return 0.0
        days = max(0.0, self._market._clock() - t.funded_at) / DAY
        return float(t.funding) + float(t.qty) * price * FUNDING_DAY * days

    def _trade(self, t: LeverageTrade) -> dict:
        entry, qty = float(t.entry_price), float(t.qty)
        out = {
            "id": t.id, "symbol": t.symbol, "side": t.side, "status": t.status, "leverage": t.leverage, "qty": qty, "entry_price": entry,
            "stop_loss": float(t.stop_loss), "fees": float(t.fees), "why": t.why, "opened_at": t.opened_at.isoformat(),
        }  # fmt: skip
        if t.status == "open":
            mark, fresh = self._mark(t)
            funding = self._funding(t, mark)
            return out | {"mark": mark, "mark_fresh": fresh, "value": qty * mark, "funding": funding, "pnl": t.side * qty * (mark - entry) - out["fees"] - funding}
        return out | {
            "funding": float(t.funding), "pnl": float(t.pnl), "exit_price": float(t.exit_price),
            "exit_label": "La bajada se ha acabado" if t.side < 0 and t.exit_reason == "signal" else WHY[t.exit_reason], "closed_at": t.closed_at.isoformat(),
            "moved": qty * entry, "story": self._story(t), "saw": [self.TEXTS[k][0 if t.side > 0 else 1] for k in (t.seen or {}).get("checks", []) if k in self.TEXTS],
        }  # fmt: skip

    def _called(self, symbol: str) -> str:
        return symbol.split("/")[0]

    def _story(self, t: LeverageTrade) -> str:
        """Qué hizo el precio, si acertó la dirección y en qué se queda después de pagar."""
        entry, moved = float(t.entry_price), float(t.qty) * float(t.entry_price)
        change = (float(t.exit_price) / entry - 1) * 100
        gross, costs, pnl = t.side * moved * change / 100, float(t.fees) + float(t.funding), float(t.pnl)
        did = "no se movió" if abs(change) < 0.005 else f"{'subió' if change > 0 else 'bajó'} un {_n(abs(change), 2)} %"
        if t.exit_reason == "liquidation":
            return f"El precio {did} y le cerraron todo a la fuerza, porque le quedaba muy poco para lo que movía. {'Gana' if pnl > 0 else 'Pierde'} {_n(abs(pnl))} {self._currency}."
        right = gross > 0
        text = f"Apostó a que {'subiría' if t.side > 0 else 'bajaría'} y el precio {did}: {'acertó y ganó' if right else 'falló y perdió'} {_n(abs(gross))}. "
        text += f"Pagó {_n(costs)} de costes, así que {'gana' if pnl > 0 else 'pierde'} {_n(abs(pnl))} {self._currency}."
        if right and pnl <= 0:
            text += " Los costes se comieron la ganancia."
        return text

    async def _day(self, user_id: int, m: dict) -> dict:
        """Lo que ha cerrado en las últimas 24 horas, también en intentos anteriores."""
        since = utcnow() - timedelta(days=1)
        async with self._sessions() as db:
            q = select(self.Trade).where(self.Trade.user_id == user_id, self.Trade.status != "open", self.Trade.closed_at >= since)
            done = sorted((await db.scalars(q)).all(), key=lambda t: t.pnl)
        pnl, costs, wins = sum(float(t.pnl) for t in done), sum(float(t.fees + t.funding) for t in done), sum(t.pnl > 0 for t in done)
        if done:
            text = f"Ha cerrado {len(done)} {'operación' if len(done) == 1 else 'operaciones'} y ha ganado en {wins}. En total {'gana' if pnl > 0 else 'pierde'} {_n(abs(pnl))} {self._currency}, con {_n(costs)} de costes ya descontados."
            if len(done) > 1:
                text += "".join(f" La {name} fue {self._called(t.symbol)} {WORDS[t.side]}: {'gana' if t.pnl > 0 else 'pierde'} {_n(abs(float(t.pnl)))}." for name, t in (("mejor", done[-1]), ("peor", done[0])))
        else:
            text = "No ha cerrado ninguna operación."
        if m["open"]:
            now = sum(i["pnl"] for i in m["open"])
            text += f" Lo que tiene abierto va {'ganando' if now > 0 else 'perdiendo'} {_n(abs(now))}, y puede cambiar hasta que lo cierre."
        return {"closed": len(done), "wins": wins, "pnl": pnl, "costs": costs, "text": text}

    def _money(self, c: LeverageBot, trades: list[LeverageTrade]) -> dict:
        items = [self._trade(t) for t in trades]
        opened = [i for i in items if i["status"] == "open"]
        equity = float(c.budget) + sum(i["pnl"] for i in items)
        moved, net = sum(i["value"] for i in opened), sum(i["side"] * i["value"] for i in opened)
        return {
            "budget": float(c.budget), "equity": equity, "pnl": equity - float(c.budget), "moved": moved,
            "margin": sum(i["value"] / i["leverage"] for i in opened), "fresh": all(i["mark_fresh"] for i in opened),
            "fees": sum(i["fees"] for i in items), "funding": sum(i["funding"] for i in items),
            # movimiento en contra de todo lo abierto a la vez con el que se liquidaría
            "liquidation_drop_pct": min(100.0, max(0.0, (equity - MAINTENANCE * moved) / (moved - MAINTENANCE * net) * 100)) if moved else None,
            "open": opened, "closed": [i for i in items if i["status"] != "open"],
        }  # fmt: skip

    async def view(self, user_id: int) -> dict:
        c, trades = await self._load(user_id)
        m, state = self._money(c, trades), c.state
        today = state.get("day") == self._eye.today
        base = state.get("base") if today else None
        return {
            "enabled": c.enabled, "daily_loss_pct": c.daily_loss_pct, "leverage": c.leverage, "minute": c.minute, "both": c.both, "currency": self._currency, "run": c.run,
            **{k: v for k, v in m.items() if k not in ("fresh", "closed")}, "closed": m["closed"][::-1][:50], "day": await self._day(user_id, m),
            "day_pnl": m["equity"] - base if base else 0.0, "paused": bool(today and state.get("paused")), "liquidated": bool(state.get("liquidated")),
            "late_since": self._late(c), "checked_at": state.get("checked_at"), "next_check": (self._eye.today + 1) * DAY, "headline": state.get("headline"),
            "readings": list(state.get("readings", {}).values()), "diary": state.get("diary", []), "now": self._eye.view(c.both), "needed": rules.ENTER,
            "risk_pct": rules.risk_pct(m["equity"], m["budget"]) * c.leverage, "fee_pct": FEE_PCT, "maintenance_pct": MAINTENANCE * 100,
            "levels": self.LEVELS, "evidence": self.EVIDENCE,
        }  # fmt: skip

    def _look(self, c: LeverageBot, trades: list[LeverageTrade], candle: int, at: float) -> None:
        """Está al día si ya revisó la última vela y tiene precios recientes de lo que lleva abierto."""
        if at and c.state.get("seen") == candle and self._money(c, trades)["fresh"]:
            self._looked[c.user_id] = at

    def _late(self, c: LeverageBot) -> float | None:
        """Desde cuándo lleva sin mirar el mercado, si es demasiado."""
        looked = self._looked.get(c.user_id, max(self._born, c.updated_at.timestamp() if c.updated_at else 0))
        return looked if c.enabled and self._market._clock() - looked > LATE else None

    def _due(self, user_id: int, sign: tuple) -> bool:
        """Decide en cuanto cambia una condición. Si no cambia ninguna, lo repasa todo cada pocos segundos."""
        clock, (last, at) = self._market._clock(), self._acted.get(user_id, ((), 0.0))
        if sign == last and 0 <= clock - at < PASS:
            return False
        self._acted[user_id] = (sign, clock)
        return True

    async def prepare(self) -> None:
        """Lo lento, aparte de las decisiones. Los bots diarios comparten las velas del ojo."""

    async def active(self) -> bool:
        async with self._sessions() as db:
            held = select(self.Trade.id).where(self.Trade.status == "open").limit(1)
            return await self.enabled() or await db.scalar(held) is not None

    async def symbols(self) -> list[str]:
        """Lo que mira: necesita su precio en directo."""
        return await self._eye._symbols() if await self.active() else []

    async def enabled(self) -> bool:
        async with self._sessions() as db:
            return await db.scalar(select(self.Bot.user_id).where(self.Bot.enabled).limit(1)) is not None

    async def open_symbols(self) -> list[tuple[str, str]]:
        """(proveedor, símbolo) de lo que tiene comprado: necesita precio aunque no esté en la lista de seguimiento."""
        async with self._sessions() as db:
            q = select(self.Trade.provider, self.Trade.symbol).where(self.Trade.status == "open").distinct()
            return [(r[0], r[1]) for r in (await db.execute(q)).all()]

    # ---- configuración ---------------------------------------------------------------
    async def configure(self, user_id: int, enabled: bool, budget: Decimal, daily_loss_pct: float, leverage: int, minute: bool, both: bool) -> dict:
        if leverage not in self.LEVELS:
            raise DartanError("Ese nivel de apalancamiento no está disponible")
        async with self._locks[user_id], self._sessions() as db:
            c = await db.get(self.Bot, user_id)
            if c is None:
                c = self.Bot(user_id=user_id, enabled=False, budget=budget, leverage=leverage, minute=minute, both=both, run=1, state={})
                db.add(c)
            state = json.loads(json.dumps(c.state))
            if enabled and state.get("liquidated"):
                raise Conflict("Este bot lo ha perdido todo. Pulsa «Empezar de nuevo» para darle otros fondos ficticios")
            if c.budget != budget and state.get("base"):
                state["base"] += float(budget - c.budget)  # cambiar el presupuesto no es ganar ni perder
            if c.leverage != leverage:
                _note(state, "on", None, f"Apalancamiento cambiado de x{c.leverage} a x{leverage}. Vale para las operaciones nuevas.")
            if c.minute != minute:
                _note(state, "on", None, MINUTE_ON if minute else MINUTE_OFF)
            if c.both != both:
                _note(state, "on", None, BOTH_ON if both else BOTH_OFF)
                state.pop("seen", None)  # revisa el mercado en el momento
            if enabled and not c.enabled:
                state.pop("seen", None)  # al encender revisa el mercado en el momento
                _note(state, "on", None, f"Bot encendido con {_n(float(budget))} {self._currency} ficticios{f" y apalancamiento x{leverage}" if leverage > 1 else ""}.")
                if await db.scalar(select(AlertRule.id).where(AlertRule.user_id == user_id, AlertRule.kind == KEY)) is None:
                    db.add(AlertRule(user_id=user_id, kind=KEY, cooldown_minutes=0))
            elif c.enabled and not enabled:
                _note(state, "off", None, "Bot apagado. No abre nada más; lo que ya tiene conserva su límite de pérdida.")
            c.enabled, c.budget, c.daily_loss_pct, c.leverage, c.minute, c.both = enabled, budget, daily_loss_pct, leverage, minute, both
            c.state, c.updated_at = state, utcnow()
            audit(db, user_id, f"{self.AUDIT}.saved", enabled=enabled, budget=str(budget), daily_loss_pct=daily_loss_pct, leverage=leverage, minute=minute, both=both)
            await db.commit()
            self._tried.pop(user_id, None)
        return await self.view(user_id)

    async def stop(self, user_id: int) -> dict:
        """Apaga el bot y vende todo lo que tiene."""
        async with self._locks[user_id]:
            c, trades = await self._load(user_id)
            state, failed = json.loads(json.dumps(c.state)), []
            if c.enabled:
                _note(state, "off", None, "Bot apagado a mano.")
            await self._save(user_id, state, enabled=False)  # primero deja de comprar, después vende
            for t in (t for t in trades if t.status == "open"):
                try:
                    pnl = await self._sell(t, "manual")
                    _note(state, "sell", t.symbol, f"Cierra {t.symbol} porque has pulsado «Vender todo y apagar». {self._result(pnl)}")
                except DartanError as exc:
                    failed.append(f"{t.symbol}: {exc.message}")
            await self._save(user_id, state)
        if failed:
            raise DartanError("El bot está apagado, pero no se ha podido vender " + "; ".join(failed))
        return await self.view(user_id)

    async def restart(self, user_id: int) -> dict:
        """Vuelve a empezar con el presupuesto entero. Las operaciones del intento anterior no se borran."""
        async with self._locks[user_id]:
            c, trades = await self._load(user_id)
            if any(t.status == "open" for t in trades):
                raise Conflict("Todavía tiene operaciones abiertas. Pulsa antes «Vender todo y apagar»")
            m = self._money(c, trades)
            state = {"diary": c.state.get("diary", [])}
            _note(state, "on", None, f"Empieza de nuevo con {_n(m['budget'])} {self._currency} ficticios. El intento anterior acabó con {_n(m['equity'])}.")
            async with self._sessions() as db:
                row = await db.get(self.Bot, user_id)
                if row is None:
                    raise Conflict("Este bot todavía no ha empezado")
                row.run, row.enabled, row.state = row.run + 1, False, state
                audit(db, user_id, f"{self.AUDIT}.restarted", equity=round(m["equity"], 2))
                await db.commit()
        return await self.view(user_id)

    async def _save(self, user_id: int, state: dict, enabled: bool | None = None) -> None:
        async with self._sessions() as db:
            row = await db.get(self.Bot, user_id)
            if row is None:
                return
            row.state = json.loads(json.dumps(state))
            if enabled is not None:
                row.enabled = enabled
            await db.commit()

    def _result(self, pnl: float) -> str:
        return f"{'Gana' if pnl > 0 else 'Pierde'} {_n(abs(pnl))} {self._currency}, con comisiones y financiación."

    async def _send(self, user_id: int, news: list[tuple[str, str | None, str]]) -> None:
        for kind, symbol, text in news:
            severity = "critical" if kind == "liquidated" else "warning" if kind == "pause" else "info"
            await self._alerts.system(KEY, f"{self.NAME}: {text}"[:500], user_id=user_id, symbol=symbol, severity=severity)

    # ---- operaciones ---------------------------------------------------------------------
    async def _sell(self, t: LeverageTrade, reason: str, part: float = 1.0) -> float:
        """Vende al precio del libro. Devuelve lo ganado o perdido con esa parte."""
        if self._shut(t.symbol):
            raise Conflict(CLOSED.format(t.symbol.split("/")[0].removesuffix("x")))
        qty = t.qty if part >= 1 else _dec(float(t.qty) * part)
        fill = simulate_fill(await self._market.order_book(t.symbol, t.provider), "sell" if t.side > 0 else "buy", qty, fee_of(t.symbol), SLIPPAGE_BPS)
        return await self._book(t.id, reason, float(fill.price), float(fill.fee), qty)

    async def _book(self, trade_id: int, reason: str, price: float, fee: float, qty: Decimal | None = None) -> float:
        async with self._sessions() as db:
            t = await db.get(self.Trade, trade_id)
            if t.status != "open":
                raise Conflict("Esa operación ya estaba cerrada")
            now, funding = int(self._market._clock()), _dec(self._funding(t, price))
            done = t
            if qty is not None and qty < t.qty:  # la parte vendida se apunta como una operación propia
                share = qty / t.qty
                done = self.Trade(
                    user_id=t.user_id, run=t.run, key=f"parte-{t.id}-{now}", symbol=t.symbol, provider=t.provider, leverage=t.leverage, side=t.side, qty=qty,
                    entry_price=t.entry_price, stop_loss=t.stop_loss, fees=t.fees * share, funding=funding * share, why=t.why, opened_at=t.opened_at, seen=t.seen,
                )  # fmt: skip
                t.qty, t.fees, t.funding, t.funded_at = t.qty - qty, t.fees - done.fees, funding - done.funding, now
                db.add(done)
            else:
                done.funding = funding
            done.fees += _dec(fee)
            done.status, done.exit_price, done.exit_reason, done.closed_at, done.funded_at = "closed", _dec(price), reason, utcnow(), now
            done.pnl = done.side * done.qty * (done.exit_price - done.entry_price) - done.fees - done.funding
            await db.commit()
            return float(done.pnl)

    async def tick(self) -> None:
        """Cada 2 segundos: liquidación, límites de pérdida y financiación."""
        async with self._sessions() as db:
            users = list((await db.scalars(select(self.Trade.user_id).where(self.Trade.status == "open").distinct())).all())
        for user_id in users:
            async with self._locks[user_id]:
                await self._watch(user_id)

    async def _watch(self, user_id: int) -> None:
        c, trades = await self._load(user_id)
        m, trades = self._money(c, trades), [t for t in trades if t.status == "open"]
        news: list = []
        if m["fresh"] and m["equity"] <= MAINTENANCE * m["moved"]:
            await self._liquidate(c, trades, m)
            return
        for t in trades:
            mark, fresh = self._mark(t)
            if not fresh or self._shut(t.symbol):
                continue
            if t.side * (mark - float(t.stop_loss)) <= 0:
                try:
                    pnl = await self._sell(t, "stop_loss")
                except DartanError as exc:
                    log.error("exit_failed", trade_id=t.id, error=exc.message)
                    continue
                news.append(("sell", t.symbol, f"Cierra {t.symbol} porque el precio ha llegado a su límite de pérdida. {self._result(pnl)}"))
            elif self._market._clock() - t.funded_at >= 3600:
                async with self._sessions() as db:
                    row = await db.get(self.Trade, t.id)
                    row.funding, row.funded_at = _dec(self._funding(row, mark)), int(self._market._clock())
                    await db.commit()
        if news:
            state = json.loads(json.dumps(c.state))
            _tell(state, news)
            await self._save(user_id, state)
            await self._send(user_id, news)

    async def _all(self, c: LeverageBot) -> list[LeverageTrade]:
        return (await self._load(c.user_id))[1]

    async def _liquidate(self, c: LeverageBot, trades: list[LeverageTrade], m: dict) -> None:
        """Como en Kraken, se cierra todo y no se devuelve nada. Tampoco se puede deber dinero."""
        left = m["equity"]
        for t in trades:
            mark, _ = self._mark(t)
            await self._book(t.id, "liquidation", mark, left)  # lo que quedaba se pierde; si era negativo, no se debe
            left = 0.0
        state = json.loads(json.dumps(c.state)) | {"liquidated": True, "headline": "Liquidado: ha perdido todo su dinero ficticio."}
        news = [("liquidated", None, f"Liquidado. Movía {_n(m['moved'])} {self._currency} con {_n(m['budget'])} de presupuesto y la caída se ha llevado todo lo que quedaba.")]
        _tell(state, news)
        await self._save(c.user_id, state, enabled=False)
        await self._send(c.user_id, news)

    # ---- decisiones ------------------------------------------------------------------------
    async def step(self) -> None:
        async with self._sessions() as db:
            users = list((await db.scalars(select(self.Bot.user_id))).all())
        for user_id in users:
            c, trades = await self._load(user_id)
            if not c.enabled and not any(t.status == "open" for t in trades):
                continue
            clock, candle, seen = self._market._clock(), (self._eye.today - 1) * DAY, None
            self._look(c, trades, candle, self._eye.at if c.minute else clock)
            if c.state.get("seen") != candle and clock - self._tried.get(user_id, 0) >= EVERY and clock % DAY >= 5:
                self._tried[user_id] = clock
                seen = await self._eye.closed()  # puede tardar: fuera del candado, para no frenar los límites de pérdida
            async with self._locks[user_id]:
                await self._step(user_id, candle, seen)

    def _new_day(self, c: LeverageBot, trades: list[LeverageTrade], state: dict, news: list) -> None:
        """Capital al empezar el día y tope de pérdida diaria."""
        m = self._money(c, trades)
        if not m["fresh"]:
            return
        if state.get("day") != self._eye.today:
            state.update(day=self._eye.today, base=round(m["equity"], 4), paused=False)
        lost = state["base"] - m["equity"]
        if c.enabled and not state["paused"] and lost > 0 and lost >= state["base"] * c.daily_loss_pct / 100:
            state["paused"] = True
            news.append(("pause", None, f"Hoy pierde {_n(lost)} {self._currency} y llega a tu tope del {_pct(c.daily_loss_pct)}. No abrirá más hasta mañana."))

    async def _step(self, user_id: int, candle: int, seen: tuple[dict[str, Reading | None], list[str]] | None) -> None:
        c, trades = await self._load(user_id)
        before = c.state
        state, news = json.loads(json.dumps(before)), []
        self._new_day(c, trades, state, news)
        if seen:
            await self._review(c, state, candle, *seen, news)
        elif c.minute and state.get("seen") == candle and (now := self._eye.current()) and self._due(user_id, self._sign(trades, {s: (r.count(1), r.count(-1)) for s, r in now.items()})):
            closed = await self._ended_now(trades, now, news)
            ready = {s: r for s, r in now.items() if r.count(r.side(c.both)) >= rules.ENTER}
            opened = []
            for symbol, (action, text) in (await self._opens(c, state, candle, ready, now, news)).items():
                if symbol in state.get("readings", {}):
                    state["readings"][symbol] |= {"action": action, "text": text}
                if action == "buy":
                    opened.append(symbol)
            await self._grow(c, state, {s: {1: r.count(1), -1: r.count(-1)} for s, r in now.items()}, news)
            for symbol, text in closed.items():
                if symbol in state.get("readings", {}):
                    state["readings"][symbol] |= {"action": "sell", "text": text}
            if opened or closed:
                did = [f"abrir {', '.join(opened)}"] if opened else []
                state["headline"] = f"Acaba de {' y de '.join(did + ([f"cerrar {', '.join(closed)}"] if closed else []))}."
        if news:
            self._acted.pop(user_id, None)  # ha cambiado algo: lo vuelve a mirar todo en el siguiente segundo
        _tell(state, news)
        if state != before:
            await self._save(user_id, state)
        await self._send(user_id, news)

    async def _ended_now(self, trades: list[LeverageTrade], now: dict[str, Reading], news: list) -> dict[str, str]:
        """Cierra lo que ha dejado de cumplir, sin esperar al cierre del día."""
        out = {}
        for t in (t for t in trades if t.status == "open" and t.symbol in now):
            if (left := now[t.symbol].count(t.side)) > rules.LEAVE:
                continue
            try:
                pnl = await self._sell(t, "signal")
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                continue
            over = "la subida se ha acabado" if t.side > 0 else "la bajada se ha acabado"
            out[t.symbol] = f"Cierra {t.symbol}, {WORDS[t.side]}, porque {over}: solo cumple {left} de {len(rules.CHECKS)} condiciones. {self._result(pnl)}"
            news.append(("sell", t.symbol, out[t.symbol]))
        return out

    def _target(self, c: LeverageBot, m: dict, t: LeverageTrade, value: float, far: float) -> float:
        """Cuánto movería si abriera ahora esa misma operación."""
        return rules.order_value(m["equity"], m["budget"], m["margin"] - value / t.leverage, far, FEE_PCT)[0] * t.leverage

    async def _grow(self, c: LeverageBot, state: dict, counts: dict[str, dict[int, int]], news: list) -> None:
        """Con dinero libre, agranda lo que tiene pequeño y sigue viendo claro. No cambia su límite de pérdida."""
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, c.user_id)
        if not c.enabled or state.get("paused") or (risk and (risk.kill_switch or risk.mode == "analysis")):
            return
        for t in [t for t in await self._all(c) if t.status == "open" and t.symbol in counts]:
            if counts[t.symbol][t.side] < rules.ENTER or self._shut(t.symbol):
                continue
            m, (mark, _) = self._money(c, await self._all(c)), self._mark(t)
            value, far = float(t.qty) * mark, t.side * (1 - float(t.stop_loss) / mark)
            if not m["fresh"] or far <= 0:
                continue
            more = self._target(c, m, t, value, far) - value
            if more < max(rules.MIN_ORDER * t.leverage, GROW * value):
                continue
            try:
                book = await self._market.order_book(t.symbol, t.provider)
                fill = simulate_fill(book, "buy" if t.side > 0 else "sell", qty := _dec(more / mark), fee_of(t.symbol), SLIPPAGE_BPS)
            except DartanError as exc:
                log.warning("grow_failed", trade_id=t.id, error=exc.message)
                continue
            async with self._sessions() as db:
                row = await db.get(self.Trade, t.id)
                row.funding, row.funded_at = _dec(self._funding(row, mark)), int(self._market._clock())
                row.entry_price = _dec(float((row.entry_price * row.qty + fill.price * qty) / (row.qty + qty)))
                row.qty, row.fees = row.qty + qty, row.fees + fill.fee
                moved = float(row.qty) * mark
                row.why = f"{row.why.split(GROWN)[0]}{GROWN}{_n(moved)} {self._currency}."
                await db.commit()
            news.append(("buy", t.symbol, f"Agranda su operación en {t.symbol}, {WORDS[t.side]}: tenía dinero libre. Pasa de mover {_n(value)} a {_n(moved)} {self._currency}."))

    async def _review(self, c: LeverageBot, state: dict, candle: int, found: dict[str, Reading | None], failed: list[str], news: list) -> None:
        held = {t.symbol: t for t in (await self._load(c.user_id))[1] if t.status == "open"}
        if self._eye.leader in failed or any(s in failed for s in held) or not found:
            return  # sin Bitcoin o sin lo que ya tiene no se decide nada: se reintenta en un minuto
        said: dict[str, tuple[str, str]] = {}
        for symbol, t in held.items():
            if (r := found.get(symbol)) is None:
                continue
            m = self._money(c, await self._all(c))
            left = r.count(t.side)
            value = next((i["value"] for i in m["open"] if i["id"] == t.id), 0.0) / t.leverage
            part = rules.excess(value, m["equity"]) if m["fresh"] and left > rules.LEAVE else 0.0
            keep = ("hold", f"Mantiene su operación {WORDS[t.side]}: cumple {left} de {len(rules.CHECKS)} condiciones.")
            if left > rules.LEAVE and not part:
                said[symbol] = keep
                continue
            try:
                pnl = await self._sell(t, "trim" if part else "signal", part or 1.0)
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                if not part:
                    return  # cerrar es lo primero: se reintenta en un minuto
                said[symbol] = keep
                continue
            over = "la subida se ha acabado" if t.side > 0 else "la bajada se ha acabado"
            why = f"pesaba demasiado; deja un {_pct(rules.ASSET_PCT, 0)}" if part else f"{over}: solo cumple {left} de {len(rules.CHECKS)} condiciones"
            said[symbol] = ("sell", f"Cierra {'una parte de ' if part else ''}{symbol}, {WORDS[t.side]}, porque {why}. {self._result(pnl)}")
            news.append(("sell", symbol, said[symbol][1]))
        ready = {s: r for s, r in found.items() if r and s not in said}
        said |= await self._opens(c, state, candle, ready, found, news)
        state["readings"] = {
            s: {
                "symbol": s, "score": r.count(r.side(c.both)) if r else None, "checks": explained(r, r.side(c.both)) if r else [],
                "move_pct": r.move * 100 if r else None, "action": said[s][0] if s in said else "none",
                "text": said[s][1] if s in said else "Aún no tiene historia suficiente para que el bot la valore.",
            }
            for s, r in found.items()
        }  # fmt: skip
        opened = [s for s, (k, _) in said.items() if k == "buy"]
        kept = sum(t.status == "open" for t in await self._all(c))
        state["headline"] = self._headline(c, opened, kept, found)
        state["checked_at"] = utcnow().isoformat()
        if not failed:
            state["seen"] = candle
            if not any(n[0] in ("buy", "sell") for n in news):
                _note(state, "wait", None, state["headline"])

    def _headline(self, c: LeverageBot, opened: list[str], kept: int, found: dict[str, Reading | None]) -> str:
        if opened:
            return f"Hoy ha abierto {', '.join(opened)}."
        text = f"Mantiene {kept} {'operación abierta' if kept == 1 else 'operaciones abiertas'}. " if kept else ""
        if any(r and r.count(r.side(c.both)) >= rules.ENTER for r in found.values()):
            return f"{text}Hoy no abre más. En la lista tienes el motivo de cada una."
        return f"{text}Hoy no abre nada: ninguna criptomoneda cumple las {rules.ENTER} condiciones que pide{'' if c.both else ' al alza'}."

    async def _opens(self, c: LeverageBot, state: dict, candle: int, ready: dict[str, Reading], found: dict, news: list) -> dict[str, tuple[str, str]]:
        """Qué hace con cada activo que no tiene, de más fuerte a menos."""
        top, said = found.get(self._eye.leader), {}
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, c.user_id)
        for symbol in sorted(ready, key=lambda s: strength(ready[s], ready[s].side(c.both))):
            r = ready[symbol]
            side = r.side(c.both)
            trades = await self._all(c)
            held = {t.symbol for t in trades if t.status == "open"}
            moment = self._now(trades) if c.minute else candle
            if symbol in held:
                continue
            if r.count(side) < rules.ENTER:
                why = f"cumple {_many(r.count(side), side)} y hacen falta {rules.ENTER}"
            elif top is None or top.count(side) < rules.LEADER_MIN:
                leader = "está cayendo y suele arrastrar a las demás" if side > 0 else "no está cayendo, y suele tirar de las demás"
                why = f"cumple {_many(r.count(side), side)}, pero Bitcoin {leader}"
            elif not c.enabled:
                why = "el bot está apagado"
            elif risk and (risk.kill_switch or risk.mode == "analysis"):
                why = "la parada de emergencia está activada" if risk.kill_switch else "la aplicación está en «Solo análisis»"
            elif state.get("paused"):
                why = "hoy ya ha llegado a tu tope de pérdida"
            elif any(t.key == self._key(c, symbol, moment) for t in trades):
                why = "hoy ya la abrió y la cerró"
            else:
                try:
                    why, text = await self._open(c, trades, symbol, r, side, moment)
                except DartanError as exc:
                    why, text = exc.message[:1].lower() + exc.message[1:], ""
                if text:
                    said[symbol] = ("buy", text)
                    news.append(("buy", symbol, text))
                    continue
            said[symbol] = ("wait", f"No abre: {why}.")
        return said

    def _now(self, trades: list[LeverageTrade]) -> str:
        """Distingue dos operaciones de la misma moneda abiertas en el mismo segundo."""
        return f"{int(self._market._clock())}-{len(trades)}"

    @staticmethod
    def _sign(trades: list[LeverageTrade], seen: dict[str, tuple[int, int]]) -> tuple:
        """Lo que puede cambiar una decisión: las condiciones de cada una y lo que tiene abierto."""
        return (*((s, *n) for s, n in seen.items()), *(t.id for t in trades if t.status == "open"))

    @staticmethod
    def _key(c: LeverageBot, symbol: str, candle: int | str) -> str:
        return f"{symbol.replace('/', '-')}-{c.run}-{candle}"

    async def _open(self, c: LeverageBot, trades: list[LeverageTrade], symbol: str, r: Reading, side: int, candle: int | str) -> tuple[str, str]:
        """(motivo, "") si no abre; ("", explicación) si abre."""
        m = self._money(c, trades)
        if not m["fresh"]:
            return "falta un precio reciente de lo que ya tiene", ""
        far = rules.stop_distance(r.move)
        value, reason = rules.order_value(m["equity"], m["budget"], m["margin"], far, FEE_PCT)
        if reason:
            return reason, ""
        book = await self._market.order_book(symbol)
        best = float((book.asks if side > 0 else book.bids)[0][0])
        usual = r.move / math.sqrt(rules.HORIZON)
        if abs(best / r.close - 1) > usual:
            return f"desde el cierre de ayer el precio ya se ha movido más de lo que espera en un día ({_pct(usual * 100)})", ""
        qty = _dec(value * c.leverage / best)
        fill = simulate_fill(book, "buy" if side > 0 else "sell", qty, FEE_PCT, SLIPPAGE_BPS)
        price = float(fill.price)
        moved, stop = price * float(qty), price * (1 - side * far)
        loss = moved * far + float(fill.fee) + moved * (1 - side * far) * FEE_PCT / 100
        puts = f" poniendo {_n(moved / c.leverage)} (x{c.leverage})" if c.leverage > 1 else ""
        text = (
            f"Abre {symbol} {WORDS[side]} con {_n(moved)} {self._currency}{puts}: ganará si {'sube' if side > 0 else 'baja'}. Cumple {r.count(side)} de "
            f"{len(rules.CHECKS)} condiciones. La IA calcula que en una semana puede moverse un {_pct(r.move * 100)} hacia cualquier lado, así que cerrará si "
            f"{'baja' if side > 0 else 'sube'} hasta {price_text(stop)}, un {_pct(far * 100)} {'menos' if side > 0 else 'más'}. En ese caso perdería unos {_n(loss)} {self._currency}."
        )
        context = await self._context(symbol)
        async with self._sessions() as db:
            db.add(
                self.Trade(
                    user_id=c.user_id, run=c.run, key=self._key(c, symbol, candle), symbol=symbol, provider=book.provider, leverage=c.leverage, side=side,
                    qty=qty, entry_price=fill.price, stop_loss=_dec(stop), fees=fill.fee, funding=D(0), funded_at=int(self._market._clock()), why=text,
                    opened_at=datetime.fromtimestamp(self._market._clock(), UTC),
                    seen={"checks": [k for k, ok in (r.checks if side > 0 else r.falls).items() if ok], "move": r.move, "momentum": r.momentum, "close": r.close, "size": 1, "context": context},
                )
            )  # fmt: skip
            await db.commit()
        if not self._market.cached_quote(symbol, book.provider):
            await self._market.refresh_quotes([symbol])
        return "", text


class PlainService(LeverageService):
    """El primer bot: lo mismo, moviendo solo el dinero que pone."""

    Bot, Trade = PlainBot, PlainTrade
    LEVELS, NAME, AUDIT = (1,), "Bot", "bot"
