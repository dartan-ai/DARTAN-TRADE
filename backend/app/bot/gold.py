"""Bot «oro y bolsa»: sigue las subidas del oro y de diez acciones y fondos, sin dinero prestado.

Mira a la vez nueve periodos, de 5 a 360 horas de mercado. Cada uno compra cuando el precio supera su máximo y vende
cuando pierde un límite que va subiendo. Cuantos más periodos dicen «sube», más pone, y lo que ha ganado o perdido antes
con cada activo le hace poner más o menos. Es la regla de Zarattini, Pagani y Barbon (2025) en horas en vez de en días.
Pruebas en docs/BOT-MAS-ACTIVOS.md.
"""

import asyncio
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select

from app.analysis.trend import _n, price_text
from app.bot import learn
from app.bot.account import (
    MIN_ORDER,
    PASS,
    SLIPPAGE_BPS,
    D,
    SimService,
    _dec,
    _pct,
    fee_of,
    label,
    log,
    plural,
)
from app.bot.live import HOUR, sessions, weekday
from app.core.errors import DartanError
from app.db.models import FastBot, FastTrade, RiskSettings
from app.paper.execution import simulate_fill
from app.plans.service import broken

GOLD = "PAXG"
STOCKS = ("NVDAx", "SPCXx", "TSLAx", "AAPLx", "MSFTx", "GOOGLx", "AMZNx", "METAx", "SPYx", "QQQx")  # los más conocidos entre los que más se negocian en Kraken
WINDOWS = (5, 10, 20, 30, 60, 90, 150, 250, 360)  # horas de mercado
RISK = 0.5  # cuánto se busca que se mueva cada mitad en un año
SPREAD = 1.6  # los activos no se mueven todos a la vez
YEAR, MEMORY = 252 * 24, 60  # horas de mercado al año y las que pesan al medir cuánto se mueve
BAND = 0.2  # solo ajusta si lo que tiene se aparta más de una quinta parte de lo que quiere
TRUST = 0.01  # ganar o perder de media esto en cada operación con un activo le haría poner el doble o casi nada
LEAST, MOST = 0.25, 1.75  # entre qué partes de lo normal puede poner por lo aprendido
TOTAL = 0.95  # de su dinero, como mucho
DEAR = 0.15  # % que puede costar cruzar el libro de una acción, con deslizamiento: por encima no abre
RETRY = 60
GAP = 6 * HOUR  # una acción puede pasar horas sin que nadie la negocie
EVIDENCE = json.loads((Path(__file__).parent / "quick_tests.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Trend:
    """Cómo quedó cada periodo en el último cierre. Los que no tienen historia suficiente no cuentan como subida."""

    tops: tuple[float, ...]  # precio desde el que ese periodo dice «sube»; infinito si falta historia
    stops: tuple[float, ...]  # límite con el que deja de decirlo
    on: tuple[bool, ...]  # los que ya lo decían al cierre
    vol: float  # cuánto se mueve en un año

    def rising(self, price: float) -> tuple[bool, ...]:
        """Qué periodos dirían «sube» con el precio de ahora si el cierre anterior fuera lo único que se sabe."""
        return tuple(price > stop if on else price >= top for top, stop, on in zip(self.tops, self.stops, self.on, strict=True))

    def exit(self, on: tuple[bool, ...]) -> float:
        """El precio en el que dejaría de decirlo hasta el último de los que ahora lo dicen."""
        return min(stop for stop, ok in zip(self.stops, on, strict=True) if ok)


def follow(closes: list[float]) -> Trend | None:
    """Repasa los cierres de más antiguo a más nuevo. None si no hay ni para medir cuánto se mueve."""
    c = pd.Series(closes, dtype=float)
    vol = float(c.pct_change().ewm(span=MEMORY, min_periods=30).std().iloc[-1]) * math.sqrt(YEAR) if len(c) > 30 else math.nan
    if not vol > 0:
        return None
    x, tops, stops, on = c.to_numpy(), [], [], []
    for n in WINDOWS:
        if len(x) < n:
            tops.append(math.inf)
            stops.append(math.inf)
            on.append(False)
            continue
        high, low = c.rolling(n).max().to_numpy(), c.rolling(n).min().to_numpy()
        stop = None
        for i in range(n - 1, len(x)):
            mid = (high[i] + low[i]) / 2
            if stop is not None:
                stop = max(stop, mid)
                if x[i] <= stop:
                    stop = None
            elif x[i] >= high[i] > low[i]:
                stop = mid
        tops.append(float(np.max(x[-n + 1 :])))
        stops.append(float((high[-1] + low[-1]) / 2 if stop is None else stop))
        on.append(stop is not None)
    return Trend(tuple(tops), tuple(stops), tuple(on), vol)


def trust(learned: float) -> float:
    """Cuánto pone de lo normal en un activo, según lo que le ha ido pasando con él."""
    return min(MOST, max(LEAST, 1 + learned / TRUST))


def weights(shares: dict[str, float], vols: dict[str, float], among: int) -> dict[str, float]:
    """Parte de su dinero que quiere en cada uno. La mitad es para el oro y la otra mitad para la bolsa, entre `among`."""
    stocks = [s for s in shares if not s.startswith(GOLD)]
    out = {}
    for s, share in shares.items():
        full = min(RISK / vols[s], 1.0) if s not in stocks else RISK / vols[s] / among * SPREAD
        out[s] = 0.5 * share * full
    for group in ([s for s in out if s not in stocks], stocks):  # ninguna mitad usa el dinero de la otra
        total = sum(out[s] for s in group)
        for s in group:
            out[s] *= min(1.0, 0.5 / total) * TOTAL if total else 1.0
    return out


class GoldService(SimService):
    Bot, Trade, ID, NAME, HOW = FastBot, FastTrade, "gold", "Bot «oro y bolsa»", "tendencia por horas"

    def __init__(self, sessions, market, alerts, currency: str) -> None:
        super().__init__(sessions, market, alerts, currency)
        self._trends: dict[str, tuple[int, Trend | None]] = {}
        self._tried: dict[str, float] = {}
        self._seen: dict[str, list[bool]] = {}
        self._at = 0.0

    async def _offered(self) -> list[str]:
        offered = await self._market.symbols()
        return [s for s in (f"{b}/{self._currency}" for b in (GOLD, *STOCKS)) if s in offered]

    async def symbols(self) -> list[str]:
        return await self._offered() if await self.active() else []

    # ---- lo que ve -------------------------------------------------------------------------
    async def prepare(self) -> None:
        """Repasa los cierres cada hora."""
        for symbol in await self.symbols():
            clock = self._market._clock()
            last = int(clock) // HOUR * HOUR - HOUR
            if self._trends.get(symbol, (0, None))[0] == last or clock % HOUR < 2 or self._resting(symbol) or clock - self._tried.get(symbol, 0) < RETRY:
                continue
            self._tried[symbol] = clock
            try:
                cs = await self._market.candles(symbol, "1h", closed_only=True)
            except DartanError:
                continue
            rows = cs.closed(clock)
            if not cs.quality.usable or not rows or int(rows[-1][0]) < last - GAP:
                continue
            rows = sessions(rows)
            self._trends[symbol] = (last, None if broken(rows) else await asyncio.to_thread(follow, [float(r[4]) for r in rows]))

    def _look(self) -> dict[str, tuple[Trend, tuple[bool, ...], float]]:
        """Qué periodos dicen «sube» en cada uno, con el precio de este segundo."""
        out, clock = {}, self._market._clock()
        for symbol, (last, trend) in self._trends.items():
            q = self._market.cached_quote(symbol)
            if trend is None or not self._market.fresh(q) or self._resting(symbol) or clock > last + 3 * HOUR:
                continue
            rising = trend.rising(q.last)
            on = [(was and q.last > stop) or up for was, up, stop in zip(self._seen.get(symbol, rising), rising, trend.stops, strict=True)]  # sigue hasta perder su límite
            self._seen[symbol] = on
            out[symbol] = (trend, tuple(on), q.last)
        if out:
            self._at = clock
        return out

    def _resting(self, symbol: str) -> bool:
        return not symbol.startswith(GOLD) and (self._shut(symbol) or not weekday(int(self._market._clock())))

    async def view(self, user_id: int) -> dict:
        out = await super().view(user_id)
        held, now, book = {t["symbol"] for t in out["open"]}, self._look(), (await self._load(user_id))[0].state.get("notebook", {})
        return out | {
            "kind": "trend", "checked_at": self._at or None, "sees": [self._reading(s, now.get(s), s in held, book) for s in await self._offered()],
            "tested": EVIDENCE["gold"], "pace": "una hora",
        }  # fmt: skip

    def _reading(self, symbol: str, n: tuple[Trend, tuple[bool, ...], float] | None, held: bool, book: dict) -> dict:
        base = {"symbol": symbol, "name": "Oro" if symbol.startswith(GOLD) else label(symbol), "side": 1, "held": held, "of": len(WINDOWS), "expected_pct": None, "checks": []}
        base["learned_pct"] = (trust(learn.correction(book, f"{symbol}|1")) - 1) * 100
        if n is None:
            resting = self._resting(symbol)
            text = "La bolsa está cerrada. La mira en cuanto abra." if resting else "Todavía no tiene precios suficientes para valorarlo."
            return base | {"price": None, "count": None, "good": False, "text": text}
        count = sum(n[1])
        text = f"Sube en {count} de {len(WINDOWS)} periodos, de 5 a 360 horas de mercado." if count else "No sube en ninguno de los periodos que mira."
        return base | {"price": n[2], "count": count, "good": count > 0, "text": text}

    def _groups(self, t: FastTrade) -> dict[str, float]:
        return {f"{t.symbol}|1": 0.98} if t.seen.get("how") == self.HOW else {}

    def _lesson(self, t: FastTrade, before: float, after: float) -> str:
        pnl, was, now = float(t.pnl), trust(before), trust(after)
        did = f"{'Ha ganado' if pnl > 0 else 'Ha perdido'} {_n(abs(pnl))} con {self._name(t.symbol)}"
        if abs(now - was) < 0.0005:
            return f"{did}. No cambia lo que pone en él."
        return f"{did}. Desde ahora pone {'más' if now > was else 'menos'} dinero en él: un {_pct(now * 100)} de lo normal, cuando antes ponía un {_pct(was * 100)}."

    def _learned(self, book: dict) -> dict:
        out = super()._learned(book)
        for g, key in zip(sorted(out["groups"], key=lambda g: g["name"]), sorted(book.get("groups", {}), key=self._group_name), strict=True):
            g["change_pct"] = (trust(learn.correction(book, key)) - 1) * 100
        return out

    def _group_name(self, key: str) -> str:
        return self._name(key.split("|")[0]).capitalize() if key.startswith(GOLD) else self._name(key.split("|")[0])

    def _headline(self, c: FastBot, m: dict) -> str:
        if not c.enabled:
            return "Está apagado. Al encenderlo, sigue las subidas del oro y de diez acciones y fondos."
        n = len(m["open"])
        if not n:
            return "Ahora no tiene nada comprado. Compra en cuanto el oro o alguna acción superan sus máximos."
        return f"Tiene {plural(n, 'inversión', 'inversiones')}, por {_n(m['moved'])} {self._currency}. Compra más cuando suben en más periodos y vende cuando dejan de subir."

    # ---- decisiones ---------------------------------------------------------------------------
    async def step(self) -> None:
        now = self._look()
        if not now or any(s not in self._tried and not self._resting(s) for s in await self._offered()):
            return  # al arrancar espera a haber mirado todos: si no, compraría de más y vendería en seguida
        async with self._sessions() as db:
            users = list((await db.scalars(select(self.Bot.user_id))).all())
        for user_id in users:
            c, trades = await self._load(user_id)
            if not c.enabled:
                continue
            if self._money(c, trades)["fresh"]:
                self._looked[user_id] = self._market._clock()
            if self._due(user_id, self._sign(trades, tuple((s, *on) for s, (_, on, _) in now.items()))):
                async with self._locks[user_id]:
                    await self._decide(user_id, now)

    async def _decide(self, user_id: int, now: dict[str, tuple[Trend, tuple[bool, ...], float]]) -> None:
        c, trades = await self._load(user_id)
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, user_id)
        m = self._money(c, trades)
        if self._off(c, risk) or not m["fresh"]:
            return
        # las acciones con la bolsa cerrada conservan su sitio en el reparto
        every = {s: t for s, (_, t) in self._trends.items() if t}
        book = c.state.get("notebook", {})
        shares = {s: trust(learn.correction(book, f"{s}|1")) * sum(now[s][1] if s in now else self._seen.get(s, ())) / len(WINDOWS) for s in every}
        # las que todavía no se han cargado también conservan su sitio: si no, al arrancar compraría de más en las primeras
        among = sum(not s.startswith(GOLD) and self._trends.get(s, (0, True))[1] is not None for s in await self._offered())
        want, held, news = weights(shares, {s: t.vol for s, t in every.items()}, among), {t.symbol: t for t in trades if t.status == "open"}, []
        for symbol in sorted(now, key=lambda s: want[s]):  # primero lo que se vende
            trend, on, price = now[symbol]
            t, goal = held.get(symbol), want[symbol] * m["equity"]
            value = float(t.qty) * price if t else 0.0
            if t and goal > 0 and abs((stop := trend.exit(on)) / float(t.stop_loss) - 1) > 1e-4:
                await self._raise(t.id, stop)
            if (t is None and goal < MIN_ORDER) or abs(goal - value) <= BAND * goal or (goal > 0 and abs(goal - value) < MIN_ORDER):
                continue
            try:
                text = await self._sell_some(t, goal, value) if goal < value else await self._buy(c, t, symbol, goal - value, price, trend, on)
            except DartanError as exc:
                log.warning("adjust_failed", bot=self.ID, symbol=symbol, error=exc.message)
                continue
            if text:
                news.append(("sell" if goal < value else "buy", symbol, text))
        if news:
            self._acted[user_id] = ((), self._market._clock() - PASS)
            await self._write(user_id, news)
            await self._send(user_id, news)

    async def _raise(self, trade_id: int, stop: float) -> None:
        async with self._sessions() as db:
            row = await db.get(self.Trade, trade_id)
            row.stop_loss = _dec(stop)
            await db.commit()

    async def _sell_some(self, t: FastTrade, goal: float, value: float) -> str:
        name = self._name(t.symbol)
        if goal <= 0:
            pnl = await self._sell(t, "signal")
            return f"Vende {name} porque ha dejado de subir en todos los periodos que mira. {self._result(pnl)}"
        pnl = await self._sell(t, "trim", 1 - goal / value)
        return f"Vende una parte de {name}: ahora quiere tener {_n(goal)} {self._currency}. {self._result(pnl)}"

    @staticmethod
    def _name(symbol: str) -> str:
        return "oro" if symbol.startswith(GOLD) else label(symbol)

    async def _buy(self, c: FastBot, t: FastTrade | None, symbol: str, value: float, price: float, trend: Trend, on: tuple[bool, ...]) -> str:
        m, name = self._money(c, await self._all(c)), self._name(symbol)
        value = min(value, m["equity"] * TOTAL - m["moved"])
        if value < MIN_ORDER:
            return ""
        if t:
            before = float(t.qty) * price
            return f"Compra más {name}: pasa de {_n(before)} a {_n(await self._add(t, value, price))} {self._currency}, porque sube en {sum(on)} de {len(WINDOWS)} periodos."
        book, fee = await self._market.order_book(symbol), fee_of(symbol)
        fill = simulate_fill(book, "buy", qty := _dec(value / float(book.asks[0][0])), fee, SLIPPAGE_BPS)
        if fee != fee_of("BTC/USD") and fill.cost_pct() > DEAR:
            return ""  # ahora hay demasiada diferencia entre comprar y vender
        got = float(fill.price)
        stop = trend.exit(on)
        moved = got * float(qty)
        text = (
            f"Compra {name} por {_n(moved)} {self._currency}, sin dinero prestado. Sube en {sum(on)} de los {len(WINDOWS)} periodos que mira. Si deja de subir en alguno, vende una parte. "
            f"Lo vende todo si baja hasta {price_text(stop)}, un {_pct((1 - stop / got) * 100)} menos."
        )
        context, clock = await self._context(symbol), self._market._clock()
        async with self._sessions() as db:
            db.add(
                FastTrade(
                    user_id=c.user_id, run=c.run, key=f"{symbol.replace('/', '-')}-{c.run}-{int(clock)}", symbol=symbol, provider=book.provider, leverage=1, side=1, qty=qty,
                    entry_price=fill.price, stop_loss=_dec(stop), fees=fill.fee, funding=D(0), funded_at=int(clock), why=text, opened_at=datetime.fromtimestamp(clock, UTC),
                    seen={"how": self.HOW, "checks": [], "windows": sum(on), "vol": trend.vol, "close": price, "context": context},
                )
            )  # fmt: skip
            await db.commit()
        if not self._market.cached_quote(symbol, book.provider):
            await self._market.refresh_quotes([symbol])
        return text
