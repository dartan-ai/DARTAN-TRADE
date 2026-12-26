"""Las cuentas simuladas que comparten los bots: lo que tienen, lo que pagan y lo que se cierra solo.

Imitan un contrato perpetuo: comisión sobre todo lo movido, financiación por horas y liquidación. Cada bot lleva sus
propias cuentas, con dinero ficticio, sin tocar la cuenta de práctica. No existe ninguna vía hacia dinero real.
"""

import asyncio
import json
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import ClassVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts.service import AlertService
from app.analysis.trend import _n
from app.bot import learn
from app.bot.live import is_token
from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import Conflict, DartanError
from app.core.logging import get_logger
from app.db.audit import audit
from app.db.models import AlertRule, RiskSettings, SimBot, SimTrade
from app.market import groups
from app.market.service import CLOSED, MarketService
from app.paper.execution import simulate_fill
from app.plans.service import FEE_TOKENS

log = get_logger("bots")
D = Decimal
KEY, DAY = "bot", TF_SECONDS["1d"]
START, RUIN = 500, 50  # dinero ficticio de cada intento, y con cuánto se da por perdido y empieza otro
LATE = 300  # segundos sin mirar el mercado para avisar en pantalla
PASS = 10  # segundos entre repasos completos si nada cambia
DIARY = 60
PAST = 60  # intentos anteriores que enseña
CURVE = 300  # segundos de dinero que enseña en directo
MIN_ORDER = 10.0  # por encima del mínimo de Kraken en estos activos, que ronda los 3 a 5 dólares
FEE_PCT, SLIPPAGE_BPS = 0.05, 5.0  # comisión de Kraken Futures para quien compra al momento
MAINTENANCE = 0.05  # si lo que queda baja de esta parte de lo movido, se liquida
FUNDING_DAY = 0.0003  # media de las 12 monedas de 2020 a 2025
GROWN = " Después la agrandó hasta mover "
WHY = {
    "stop_loss": "Límite de pérdida", "signal": "La subida se ha acabado", "trim": "Ajuste de tamaño",
    "manual": "Vender todo y apagar", "liquidation": "Liquidada", "goal": "Objetivo alcanzado", "ruin": "Fin del intento",
    "rules": "Cambio de reglas", "target": "Ganancia buscada", "time": "Se acabó el tiempo",
}  # fmt: skip
WORDS = {1: "al alza", -1: "a la baja"}


def _pct(x: float, d: int = 1) -> str:
    return f"{_n(x, d)} %"


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def label(symbol: str) -> str:
    """El nombre de una acción o un fondo; en criptomonedas, sus siglas."""
    return (groups.name(symbol) if is_token(symbol) else None) or symbol.split("/")[0]


def _note(state: dict, kind: str, symbol: str | None, text: str) -> None:
    entry = {"at": utcnow().isoformat(), "kind": kind, "symbol": symbol, "text": text}
    state["diary"] = [entry, *state.get("diary", [])][:DIARY]


def fee_of(symbol: str) -> float:
    return FEE_TOKENS if is_token(symbol) else FEE_PCT


def _dec(x: float) -> Decimal:
    return D(str(round(x, 8)))


class SimService:
    """Un bot con sus cuentas. Qué abre y qué cierra lo decide cada clase en `step`."""

    Bot: ClassVar[type[SimBot]]
    Trade: ClassVar[type[SimTrade]]
    ID: ClassVar[str]  # cómo se llama en la dirección y en el registro
    NAME: ClassVar[str]
    HOW: ClassVar[str]  # con qué reglas abre: distingue sus operaciones de las de reglas anteriores
    LEVELS: ClassVar[tuple[int, ...]] = (1,)
    TEXTS: ClassVar[dict[str, tuple[str, str]]] = {}  # condiciones que apunta al abrir, al alza y a la baja

    def __init__(self, sessions: async_sessionmaker[AsyncSession], market: MarketService, alerts: AlertService, currency: str) -> None:
        self._sessions, self._market, self._alerts, self._currency = sessions, market, alerts, currency
        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._acted: dict[int, tuple[tuple, float]] = {}
        self._looked: dict[int, float] = {}
        self._closed: dict[int, tuple[int, int, list[SimTrade]]] = {}  # intento, cuántas cerradas y cuáles
        self._olds: dict[int, tuple[tuple, list[dict]]] = {}
        self._curve: dict[int, deque[float]] = defaultdict(lambda: deque(maxlen=CURVE))
        self._born = market._clock()
        self.told: Callable[[str], Awaitable[dict]] | None = None  # lo pone el contenedor: SocialService.context

    async def _context(self, symbol: str) -> dict:
        """Qué se decía y qué venía al abrir. Se apunta para aprender; no decide nada."""
        return await self.told(symbol) if self.told else {}

    # ---- cuentas ----------------------------------------------------------------------
    async def _load(self, user_id: int) -> tuple[SimBot, list[SimTrade]]:
        async with self._sessions() as db:
            c = await db.get(self.Bot, user_id)
            if c is None:
                c = self._new(user_id)
            mine = (self.Trade.user_id == user_id, self.Trade.run == c.run)
            # Las cerradas ya no cambian: se vuelven a leer solo cuando hay una más. Van antes que las abiertas, porque la
            # sesión no refresca lo que ya ha leído: una que se cierre a medias quedaría guardada como abierta para siempre.
            count = await db.scalar(select(func.count()).select_from(self.Trade).where(*mine, self.Trade.status != "open"))
            known = self._closed.get(user_id)
            if known is None or known[:2] != (c.run, count):
                done = list((await db.scalars(select(self.Trade).where(*mine, self.Trade.status != "open"))).all())
                known = self._closed[user_id] = (c.run, len(done), done)
            opened = list((await db.scalars(select(self.Trade).where(*mine, self.Trade.status == "open"))).all())
            return c, sorted((*known[2], *opened), key=lambda t: t.id)

    def _new(self, user_id: int) -> SimBot:
        return self.Bot(user_id=user_id, enabled=False, budget=D(START), daily_loss_pct=100.0, leverage=self.LEVELS[0], minute=True, both=True, run=1, state={})

    def _shut(self, symbol: str) -> bool:
        """Con la bolsa cerrada hay precio, pero no se puede comprar ni vender."""
        return any(symbol in p.closed for p in self._market.providers)

    def _mark(self, t: SimTrade) -> tuple[float, bool]:
        q = self._market.cached_quote(t.symbol, t.provider)
        if q and self._shut(t.symbol):
            return q.last, True  # vale el último precio hasta que abra: no debe frenar lo demás
        return ((q.bid if t.side > 0 else q.ask) or q.last, self._market.fresh(q)) if q else (float(t.entry_price), False)

    def _funding(self, t: SimTrade, price: float) -> float:
        """Lo pagado más lo que se debe desde la última vez que se anotó. A la baja no se cobra ni se paga."""
        if t.side < 0:
            return 0.0
        days = max(0.0, self._market._clock() - t.funded_at) / DAY
        return float(t.funding) + float(t.qty) * price * FUNDING_DAY * days

    def _trade(self, t: SimTrade) -> dict:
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

    def _story(self, t: SimTrade) -> str:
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
                text += "".join(f" La {name} fue {label(t.symbol)} {WORDS[t.side]}: {'gana' if t.pnl > 0 else 'pierde'} {_n(abs(float(t.pnl)))}." for name, t in (("mejor", done[-1]), ("peor", done[0])))
        else:
            text = "No ha cerrado ninguna operación."
        if m["open"]:
            now = sum(i["pnl"] for i in m["open"])
            text += f" Lo que tiene abierto va {'ganando' if now > 0 else 'perdiendo'} {_n(abs(now))}, y puede cambiar hasta que lo cierre."
        return {"closed": len(done), "wins": wins, "pnl": pnl, "costs": costs, "text": text}

    def _money(self, c: SimBot, trades: list[SimTrade]) -> dict:
        opened, closed = [self._trade(t) for t in trades if t.status == "open"], [t for t in trades if t.status != "open"]
        equity = float(c.budget) + sum(i["pnl"] for i in opened) + float(sum(t.pnl for t in closed))
        moved, net = sum(i["value"] for i in opened), sum(i["side"] * i["value"] for i in opened)
        return {
            "budget": float(c.budget), "equity": equity, "pnl": equity - float(c.budget), "moved": moved,
            "margin": sum(i["value"] / i["leverage"] for i in opened), "fresh": all(i["mark_fresh"] for i in opened),
            "fees": sum(i["fees"] for i in opened) + float(sum(t.fees for t in closed)), "funding": sum(i["funding"] for i in opened) + float(sum(t.funding for t in closed)),
            # movimiento en contra de todo lo abierto a la vez con el que se liquidaría
            "liquidation_drop_pct": min(100.0, max(0.0, (equity - MAINTENANCE * moved) / (moved - MAINTENANCE * net) * 100)) if moved else None,
            "open": opened,
        }  # fmt: skip

    async def view(self, user_id: int) -> dict:
        c, trades = await self._load(user_id)
        m, book = self._money(c, trades), c.state.get("notebook", {})
        return {
            "id": self.ID, "enabled": c.enabled, "leverage": c.leverage, "levels": self.LEVELS, "currency": self._currency, "attempt": c.run,
            **{k: v for k, v in m.items() if k != "fresh"},
            "closed": [self._trade(t) for t in sorted((t for t in trades if t.status != "open"), key=lambda t: t.closed_at, reverse=True)[:50]], "day": await self._day(user_id, m),
            "late_since": self._late(c), "headline": self._headline(c, m), "curve": list(self._curve[user_id]), "diary": c.state.get("diary", []), "ruin": RUIN,
            "past": await self._past(user_id, c.run), "learned": self._learned(book),
            "fee_pct": FEE_PCT, "funding_day_pct": FUNDING_DAY * 100,
        }  # fmt: skip

    def _headline(self, c: SimBot, m: dict) -> str:
        raise NotImplementedError

    async def _past(self, user_id: int, run: int) -> list[dict]:
        """Los intentos anteriores, del más nuevo al más antiguo. No cambian mientras no empiece otro."""
        if (known := self._olds.get(user_id)) and known[0] == run:
            return known[1]
        t = self.Trade
        async with self._sessions() as db:
            q = select(t.run, func.count(), func.max(t.id)).where(t.user_id == user_id, t.run != run, t.status != "open").group_by(t.run).order_by(t.run.desc()).limit(PAST)
            out = []
            for old, count, last in (await db.execute(q)).all():
                rows = (await db.execute(select(t.pnl, t.fees, t.funding).where(t.user_id == user_id, t.run == old, t.status != "open"))).all()
                end = await db.get(t, last)
                out.append({
                    "attempt": old, "trades": count, "wins": sum(r.pnl > 0 for r in rows), "pnl": float(sum(r.pnl for r in rows)), "costs": float(sum(r.fees + r.funding for r in rows)),
                    "ended": end.closed_at.isoformat(), "same_rules": end.seen.get("how") == self.HOW,
                })  # fmt: skip
        self._olds[user_id] = (run, out)
        return out

    # ---- lo que aprende --------------------------------------------------------------------
    def _groups(self, t: SimTrade) -> dict[str, float]:
        """En qué grupos de su cuaderno cae la operación y cuánto recuerda cada uno. Vacío si no aprende de ella."""
        return {}

    def _group_name(self, key: str) -> str:
        what, side = key.split("|")
        return f"{what} condiciones {WORDS[int(side)]}" if what.isdigit() else f"{label(what)} {WORDS[int(side)]}"

    def _learned(self, book: dict) -> dict:
        groups = [
            {"name": self._group_name(k), "trades": g["trades"], "wins": g["wins"], "pnl": g["pnl"], "change_pct": learn.correction(book, k) * 100} for k, g in book.get("groups", {}).items()
        ]
        return {
            "trades": book.get("trades", 0), "wins": book.get("wins", 0), "pnl": book.get("pnl", 0.0), "groups": sorted(groups, key=lambda g: -abs(g["change_pct"])), "log": book.get("log", []),
        }  # fmt: skip

    def _lesson(self, t: SimTrade, before: float, after: float) -> str:
        """Qué ha cambiado después de cerrar una operación."""
        pnl, name = float(t.pnl), f"{label(t.symbol)} {WORDS[t.side]}"
        did = f"{'Ha ganado' if pnl > 0 else 'Ha perdido'} {_n(abs(pnl))} con {name}"
        if abs(after - before) < 0.00005:
            return f"{did}, casi lo que esperaba. No cambia nada."
        now = f"un {_pct(abs(after) * 100, 2)} {'más' if after > 0 else 'menos'}"
        return f"{did}. Desde ahora espera {now} de lo que calcula la IA cuando vea algo así, y la elegirá {'antes' if after > before else 'menos'}."

    async def _study(self, t: SimTrade) -> None:
        keys = self._groups(t)
        if not keys:
            return
        moved = float(t.qty * t.entry_price)
        # en una liquidación se pierde también lo que quedaba: para aprender cuenta solo lo que hizo el precio
        got = t.side * float(t.exit_price / t.entry_price - 1) - 2 * fee_of(t.symbol) / 100 if t.exit_reason == "liquidation" else float(t.pnl) / moved
        async with self._sessions() as db:
            row = await db.get(self.Bot, t.user_id)
            state = json.loads(json.dumps(row.state))
            book, pnl = state.setdefault("notebook", {}), float(t.pnl)
            before, after = learn.learn(book, keys, got, t.seen.get("expected") or 0.0, pnl)
            learn.write(book, utcnow().isoformat(), self._lesson(t, before, after))
            row.state = state
            await db.commit()

    def _late(self, c: SimBot) -> float | None:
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
        """Lo lento, aparte de las decisiones."""

    async def active(self) -> bool:
        async with self._sessions() as db:
            held = select(self.Trade.id).where(self.Trade.status == "open").limit(1)
            return await self.enabled() or await db.scalar(held) is not None

    async def symbols(self) -> list[str]:
        """Lo que mira: necesita su precio en directo."""
        raise NotImplementedError

    async def step(self) -> None:
        """Cada segundo, las decisiones."""
        raise NotImplementedError

    @staticmethod
    def _off(c: SimBot, risk: RiskSettings | None) -> str | None:
        """Por qué no puede abrir nada, si no puede."""
        if not c.enabled:
            return "el bot está apagado"
        if risk and risk.kill_switch:
            return "la parada de emergencia está activada"
        return "la aplicación está en «Solo análisis»" if risk and risk.mode == "analysis" else None

    async def enabled(self) -> bool:
        async with self._sessions() as db:
            return await db.scalar(select(self.Bot.user_id).where(self.Bot.enabled).limit(1)) is not None

    async def open_symbols(self) -> list[tuple[str, str]]:
        """(proveedor, símbolo) de lo que tiene comprado: necesita precio aunque no esté en la lista de seguimiento."""
        async with self._sessions() as db:
            q = select(self.Trade.provider, self.Trade.symbol).where(self.Trade.status == "open").distinct()
            return [(r[0], r[1]) for r in (await db.execute(q)).all()]

    # ---- configuración ---------------------------------------------------------------
    async def switch(self, user_id: int, enabled: bool, leverage: int | None = None) -> dict:
        if leverage is not None and leverage not in self.LEVELS:
            raise DartanError("Ese nivel de apalancamiento no está disponible")
        async with self._locks[user_id], self._sessions() as db:
            c = await db.get(self.Bot, user_id)
            if c is None:
                c = self._new(user_id)
                db.add(c)
            state = json.loads(json.dumps(c.state))
            if enabled and state.get("reached"):
                raise Conflict("Ya ha llegado a su objetivo. Pulsa «Empezar otro intento» para probar de nuevo")
            if leverage is not None and c.leverage != leverage:
                _note(state, "on", None, f"Apalancamiento cambiado de x{c.leverage} a x{leverage}. Vale para las operaciones nuevas.")
                c.leverage = leverage
            if enabled and not c.enabled:
                _note(state, "on", None, f"Bot encendido con {_n(float(c.budget))} {self._currency} ficticios{f' y apalancamiento x{c.leverage}' if c.leverage > 1 else ''}.")
                if await db.scalar(select(AlertRule.id).where(AlertRule.user_id == user_id, AlertRule.kind == KEY)) is None:
                    db.add(AlertRule(user_id=user_id, kind=KEY, cooldown_minutes=0))
            elif c.enabled and not enabled:
                _note(state, "off", None, "Bot apagado. No abre nada más; lo que ya tiene conserva su límite de pérdida.")
            c.enabled, c.state, c.updated_at = enabled, state, utcnow()
            audit(db, user_id, f"{self.ID}.saved", enabled=enabled, leverage=c.leverage)
            await db.commit()
        self._acted.pop(user_id, None)
        return await self.view(user_id)

    async def stop(self, user_id: int) -> dict:
        """Apaga el bot y vende todo lo que tiene."""
        async with self._locks[user_id]:
            c, trades = await self._load(user_id)
            failed = []
            await self._write(user_id, [("off", None, "Bot apagado a mano.")] if c.enabled else [], enabled=False)  # primero deja de comprar, después vende
            for t in (t for t in trades if t.status == "open"):
                try:
                    pnl = await self._sell(t, "manual")
                    await self._write(user_id, [("sell", t.symbol, f"Cierra {t.symbol} porque has pulsado «Vender todo y apagar». {self._result(pnl)}")])
                except DartanError as exc:
                    failed.append(f"{t.symbol}: {exc.message}")
        if failed:
            raise DartanError("El bot está apagado, pero no se ha podido vender " + "; ".join(failed))
        return await self.view(user_id)

    async def restart(self, user_id: int) -> dict:
        """Empieza otro intento a petición. Las operaciones del anterior no se borran."""
        async with self._locks[user_id]:
            c, trades = await self._load(user_id)
            if any(t.status == "open" for t in trades):
                raise Conflict("Todavía tiene operaciones abiertas. Pulsa antes «Vender todo y apagar»")
            if not trades:
                raise Conflict("Este intento todavía no ha empezado")
            await self._again(c, self._money(c, trades)["equity"], enabled=True)
        return await self.view(user_id)

    async def _again(self, c: SimBot, final: float, enabled: bool) -> None:
        """Otro intento con dinero nuevo. Conserva el diario y lo que tenía apuntado."""
        state = {k: v for k, v in c.state.items() if k not in ("best", "reached", "liquidated")}
        _note(state, "on", None, f"Empieza el intento {c.run + 1} con {_n(START, 0)} {self._currency} ficticios. El anterior acabó con {_n(final)}.")
        async with self._sessions() as db:
            row = await db.get(self.Bot, c.user_id)
            row.run, row.enabled, row.budget, row.state = row.run + 1, enabled, D(START), state
            audit(db, c.user_id, f"{self.ID}.restarted", equity=round(final, 2))
            await db.commit()
        self._acted.pop(c.user_id, None)

    async def _write(self, user_id: int, news: list[tuple[str, str | None, str]], enabled: bool | None = None, **changes) -> None:
        """Apunta en su diario y cambia datos sueltos. Lee lo último guardado para no pisar lo que acaba de aprender."""
        async with self._sessions() as db:
            row = await db.get(self.Bot, user_id)
            if row is None:
                return
            state = json.loads(json.dumps(row.state)) | changes
            for kind, symbol, text in news:
                _note(state, kind, symbol, text)
            row.state = state
            if enabled is not None:
                row.enabled = enabled
            await db.commit()

    def _result(self, pnl: float) -> str:
        return f"{'Gana' if pnl > 0 else 'Pierde'} {_n(abs(pnl))} {self._currency}, con comisiones y financiación."

    async def _send(self, user_id: int, news: list[tuple[str, str | None, str]]) -> None:
        for kind, symbol, text in news:
            severity = "critical" if kind == "liquidated" else "info"
            await self._alerts.system(KEY, f"{self.NAME}: {text}"[:500], user_id=user_id, symbol=symbol, severity=severity)

    # ---- operaciones ---------------------------------------------------------------------
    async def _sell(self, t: SimTrade, reason: str, part: float = 1.0) -> float:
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
            done.status, done.exit_price, done.exit_reason, done.closed_at, done.funded_at = "closed", _dec(price), reason, datetime.fromtimestamp(now, UTC), now
            done.pnl = done.side * done.qty * (done.exit_price - done.entry_price) - done.fees - done.funding
            await db.commit()
        await self._study(done)
        return float(done.pnl)

    async def _add(self, t: SimTrade, value: float, mark: float) -> float:
        """Agranda una operación. Devuelve cuánto mueve después."""
        qty = _dec(value / mark)
        fill = simulate_fill(await self._market.order_book(t.symbol, t.provider), "buy" if t.side > 0 else "sell", qty, fee_of(t.symbol), SLIPPAGE_BPS)
        async with self._sessions() as db:
            row = await db.get(self.Trade, t.id)
            row.funding, row.funded_at = _dec(self._funding(row, mark)), int(self._market._clock())
            row.entry_price = _dec(float((row.entry_price * row.qty + fill.price * qty) / (row.qty + qty)))
            row.qty, row.fees = row.qty + qty, row.fees + fill.fee
            moved = float(row.qty) * mark
            row.why = f"{row.why.split(GROWN)[0]}{GROWN}{_n(moved)} {self._currency}."
            await db.commit()
        return moved

    async def tick(self) -> None:
        """Cada segundo: liquidación, límites de pérdida y financiación."""
        async with self._sessions() as db:
            users = list((await db.scalars(select(self.Bot.user_id))).all())
        for user_id in users:
            async with self._locks[user_id]:
                if not await self._renew(user_id):
                    await self._watch(user_id)
                    await self._over(user_id)
                c, trades = await self._load(user_id)
                if c.enabled or any(t.status == "open" for t in trades):
                    m = self._money(c, trades)
                    self._curve[user_id].append(round(m["budget"] + m["pnl"], 2))

    async def _renew(self, user_id: int) -> bool:
        """Si este intento operó con otras reglas, cierra lo que quede y empieza otro: así las cifras no se mezclan."""
        c, trades = await self._load(user_id)
        if all(t.seen.get("how") == self.HOW for t in trades):
            return False
        for t in (t for t in trades if t.status == "open"):
            mark, fresh = self._mark(t)
            if not fresh:
                return True  # espera a tener su precio
            if self._shut(t.symbol):  # con la bolsa cerrada vale el último precio, con sus costes
                price = mark * (1 - t.side * SLIPPAGE_BPS / 10_000)
                await self._book(t.id, "rules", price, float(t.qty) * price * fee_of(t.symbol) / 100)
                continue
            try:
                await self._sell(t, "rules")
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                return True
        c, trades = await self._load(user_id)
        await self._again(c, self._money(c, trades)["equity"], enabled=c.enabled)
        return True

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
            await self._write(user_id, news)
            await self._send(user_id, news)

    async def _all(self, c: SimBot) -> list[SimTrade]:
        return (await self._load(c.user_id))[1]

    async def _liquidate(self, c: SimBot, trades: list[SimTrade], m: dict) -> None:
        """Como en Kraken, se cierra todo y no se devuelve nada. Tampoco se puede deber dinero."""
        left = m["equity"]
        for t in trades:
            mark, _ = self._mark(t)
            await self._book(t.id, "liquidation", mark, left)  # lo que quedaba se pierde; si era negativo, no se debe
            left = 0.0
        news = [("liquidated", None, f"Liquidado. Movía {_n(m['moved'])} {self._currency} con {_n(m['budget'])} de presupuesto y la caída se ha llevado todo lo que quedaba.")]
        await self._write(c.user_id, news)
        await self._send(c.user_id, news)

    def _won(self, equity: float) -> bool:
        """Si ha llegado a su meta y puede parar."""
        return False

    async def _over(self, user_id: int) -> None:
        """Acaba el intento si se ha quedado casi sin nada o ha llegado a su meta."""
        c, trades = await self._load(user_id)
        m = self._money(c, trades)
        won = self._won(m["equity"])
        if not trades or not m["fresh"] or c.state.get("reached") or (m["equity"] > RUIN and not won):
            return
        opened = [t for t in trades if t.status == "open"]
        for t in (t for t in opened if not self._shut(t.symbol)):
            try:
                await self._sell(t, "goal" if won else "ruin")
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                return  # se reintenta en un segundo
        if any(self._shut(t.symbol) for t in opened):
            return  # se cierran en cuanto abra la bolsa
        c, trades = await self._load(user_id)
        final = self._money(c, trades)["equity"]
        text = f"El intento {c.run} {'ha llegado a su objetivo' if won else 'se ha quedado casi sin nada'}: acaba con {_n(final)} {self._currency}."
        if won:
            await self._write(user_id, [("goal", None, text)], enabled=False, reached=True)
        else:
            await self._again(c, final, enabled=c.enabled)
        await self._alerts.system(KEY, f"{self.NAME}: {text}", user_id=user_id, severity="info" if won else "warning")

    @staticmethod
    def _sign(trades: list[SimTrade], seen: tuple) -> tuple:
        """Lo que puede cambiar una decisión: lo que ve y lo que tiene abierto."""
        return (*seen, *(t.id for t in trades if t.status == "open"))
