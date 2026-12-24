"""Bot «estilo MetaTrader»: jugadas de segundos o minutos con hasta 500 veces su dinero, como en los vídeos.

Cuando un precio da un arreón, pone casi todo a que sigue, y añade operaciones hasta 5 con lo que va ganando. El bróker
lo cierra todo si pierde la mitad de la garantía. Un intento va de 500 a 4.000 o a quedarse casi sin nada, y entonces
empieza otro solo. Pruebas en docs/BOT-METATRADER.md. No existe ninguna vía hacia dinero real.
"""

import json
import math
from collections import deque
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.analysis.trend import _n, price_text
from app.bot.account import KEY, RUIN, START, WORDS, D, SimService, _dec, _note, log, plural
from app.core.clock import utcnow
from app.db.models import RiskSettings, SimBot, TurboBot, TurboTrade
from app.providers.base import ProviderError

GOAL = 4000
# Lo que cuesta como poco abrir y cerrar, en % de lo movido. Son supuestos sobre cuentas normales, sin comisión aparte.
SPREADS = {"BTC": 0.02, "ETH": 0.03, "SOL": 0.06, "EUR": 0.009, "GBP": 0.011, "AUD": 0.017, "PAXG": 0.010}
NAMES = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "EUR": "Euro", "GBP": "Libra", "AUD": "Dólar australiano", "PAXG": "Oro"}
WORLD = ("EUR", "GBP", "AUD", "PAXG")  # el mercado mundial cierra el fin de semana
SLIP = 0.001  # % de deslizamiento por lado
CLOSE_OUT = 0.5  # el bróker cierra todo si queda la mitad de lo puesto como garantía
PUT, TRADES = 0.95, 5  # parte del dinero libre que pone cada vez y operaciones de una jugada
ADD = 0.2  # añade otra cuando puede poner al menos esta parte de lo que ya tiene puesto
BURST = 3.0  # cuántas veces lo normal tiene que moverse el último minuto
TARGET = 10.0  # cierra ganando si el precio recorre 10 veces lo que le separa del cierre forzoso
HOUR, MINUTE, HOLD = 3600, 60, 3600  # segundos
WARM, SILENCE, MEMORY = 600, 60, 1800
YORK = ZoneInfo("America/New_York")
EVIDENCE = json.loads((Path(__file__).parent / "turbo.json").read_text(encoding="utf-8"))
KEPT = 60  # intentos que enseña


def market_open(t: float) -> bool:
    """Si está abierto el mercado mundial de divisas y oro: de domingo a viernes a las 17:00 de Nueva York, salvo Navidad y Año Nuevo."""
    day = datetime.fromtimestamp(t, YORK) + timedelta(hours=7)  # la jornada empieza a las 17:00 del día anterior
    return day.weekday() < 5 and (day.month, day.day) not in ((12, 25), (1, 1))


class Pace:
    """El precio de cada segundo y cuántas veces lo normal se ha movido el último minuto."""

    def __init__(self) -> None:
        self.at = 0
        self._seen: deque[float] = deque(maxlen=MINUTE + 1)
        self._count = 0
        self._var = self._weight = 0.0
        self.was = False  # el arreón tiene que aparecer: no vale el que ya estaba

    def _push(self, price: float) -> None:
        self._seen.append(price)
        self.at += 1
        self._count += 1
        if len(self._seen) > MINUTE:
            back = price / self._seen[0] - 1
            self._var += (back * back / MINUTE - self._var) / MEMORY
            self._weight += (1 - self._weight) / MEMORY

    def fill(self, rows: list) -> None:
        """Velas cerradas de un minuto: rellena lo que no ha visto uniendo sus cierres."""
        self.__init__()
        rows = rows[-120:]
        for i in range(len(rows) - 1, 0, -1):
            if rows[i][0] - rows[i - 1][0] > 5 * MINUTE:
                rows = rows[i:]  # hubo un corte: vale lo de después
                break
        if len(rows) < 2:
            return
        self.at = int(rows[0][0]) + MINUTE - 1
        for a, b in pairwise(rows):
            steps = int(b[0] - a[0])
            for k in range(1, steps + 1):
                self._push(a[4] + (b[4] - a[4]) * k / steps)

    def add(self, t: int, price: float) -> bool:
        """Apunta el precio de este segundo. False si ha pasado demasiado tiempo sin precios y hay que rellenar."""
        if self.at == 0 or t - self.at > 3 * MINUTE:
            return False
        while self.at < t:
            self._push(price)
        return True

    def burst(self) -> float | None:
        """Movimiento del último minuto en veces lo normal. Positivo si sube."""
        if self._count <= WARM or self._weight <= 0.2 or self._var <= 0:
            return None
        return (self._seen[-1] / self._seen[0] - 1) / math.sqrt(self._var / self._weight * MINUTE)


class TurboService(SimService):
    Bot, Trade, ID, NAME, HOW = TurboBot, TurboTrade, "turbo", "Bot «estilo MetaTrader»", "arreón"
    LEVELS = (50, 100, 200, 500)

    def __init__(self, sessions, market, alerts, currency: str) -> None:
        super().__init__(sessions, market, alerts, currency)
        self._paces: dict[str, Pace] = {}
        self._home: dict[str, str] = {}  # siempre el mismo proveedor: mezclar dos parecería un arreón
        self._asked: dict[str, float] = {}
        self._now: dict[str, float | None] = {}
        self._at = 0.0
        self._best: dict[tuple[int, int], float] = {}
        self._days: dict[int, tuple[float, dict]] = {}

    def _new(self, user_id: int) -> SimBot:
        c = super()._new(user_id)
        c.leverage = self.LEVELS[-1]
        return c

    # ---- precios ------------------------------------------------------------------------
    async def symbols(self) -> list[str]:
        if not await self.active():
            return []
        offered = await self._market.symbols()
        for s in (f"{b}/{self._currency}" for b in SPREADS):
            if s in offered:
                self._home.setdefault(s, offered[s][0])
        return list(self._home)

    @staticmethod
    def _called(symbol: str) -> str:
        return NAMES.get(symbol.split("/")[0], symbol)

    def _resting(self, symbol: str) -> bool:
        return symbol.split("/")[0] in WORLD and not market_open(self._market._clock())

    def _price(self, symbol: str, provider: str | None = None) -> tuple[float, float, bool]:
        """(precio medio, lo que cuesta cada lado en tanto por uno, si es reciente)."""
        q = self._market.cached_quote(symbol, provider or self._home.get(symbol))
        if q is None:
            return 0.0, 0.0, False
        mid = (q.bid + q.ask) / 2 if q.bid and q.ask else q.last
        half = max((q.ask - q.bid) / mid if q.bid and q.ask else 0.0, SPREADS[symbol.split("/")[0]] / 100) / 2
        return mid, half + SLIP / 100, self._market.fresh(q)

    def _mark(self, t: TurboTrade) -> tuple[float, bool]:
        mid, _, fresh = self._price(t.symbol, t.provider)
        return (mid, fresh) if mid else (float(t.entry_price), False)

    def _funding(self, t: TurboTrade, price: float) -> float:
        return float(t.funding)  # el bróker cobra intereses por noches, y una jugada dura una hora como mucho

    async def prepare(self) -> None:
        """Rellena las últimas horas al arrancar o después de un corte."""
        for symbol in await self.symbols():
            pace, clock = self._paces.setdefault(symbol, Pace()), self._market._clock()
            if clock - pace.at <= SILENCE or clock - self._asked.get(symbol, 0) < 60 or self._resting(symbol):
                continue
            self._asked[symbol] = clock
            try:
                rows = await self._market.provider(self._home[symbol]).fetch_candles(symbol, "1m", 120)
            except ProviderError as exc:
                log.warning("turbo_history_failed", symbol=symbol, error=str(exc)[:200])
                continue
            pace.fill([r for r in rows if r[0] + MINUTE <= clock])

    def _look(self) -> dict[str, float]:
        """Los arreones que acaban de aparecer en este segundo."""
        out, clock = {}, self._market._clock()
        self._now = {}
        for symbol, pace in self._paces.items():
            mid, _, fresh = self._price(symbol)
            if self._resting(symbol) or not fresh or not pace.add(int(clock), mid):
                self._now[symbol] = None
                continue
            z = self._now[symbol] = pace.burst()
            found = z is not None and abs(z) >= BURST
            if found and not pace.was:
                out[symbol] = z
            pace.was = found
        if any(z is not None for z in self._now.values()):
            self._at = clock
        return out

    # ---- lo que se ve ----------------------------------------------------------------------
    async def view(self, user_id: int) -> dict:
        c, trades = await self._load(user_id)
        opened = [t for t in trades if t.status == "open"]
        out = await super().view(user_id)
        totals = c.state.get("totals", {})
        started = min((t.opened_at for t in trades), default=None)
        if opened:
            mid, _, _ = self._price(opened[0].symbol, opened[0].provider)
            out["liquidation_drop_pct"] = abs(mid / float(opened[0].stop_loss) - 1) * 100 if mid else None
        return out | {
            "kind": "burst", "checked_at": self._at or None, "goal": GOAL, "best": self._best.get((user_id, c.run), max(START, out["equity"])), "reached": False, "slots": TRADES,
            "sees": [self._reading(s, opened) for s in self._home], "tested": EVIDENCE,
            "until": opened[0].seen["until"] if opened else None, "started": started.isoformat() if started else None,
            "totals": {"attempts": 0, "reached": 0, "put": 0, "got": 0.0, "best": 0.0} | totals, "attempts": c.state.get("attempts", []),
        }  # fmt: skip

    async def _ended(self, user_id: int) -> list[TurboTrade]:
        return []  # son miles: los intentos se apuntan resumidos

    async def _day(self, user_id: int, m: dict) -> dict:
        at, day = self._days.get(user_id, (0.0, {}))
        if not day or not 0 <= self._market._clock() - at < 20:
            day = await super()._day(user_id, m | {"open": []})
            self._days[user_id] = (self._market._clock(), day)
        return day

    def _reading(self, symbol: str, opened: list[TurboTrade]) -> dict:
        z, held = self._now.get(symbol), any(t.symbol == symbol for t in opened)
        if self._resting(symbol):
            text = "El mercado mundial está cerrado. Vuelve a mirarlo cuando abra."
        elif z is None:
            text = "Está juntando precios."
        elif held:
            text = "Tiene aquí la jugada."
        else:
            did = "sube" if z > 0 else "baja"
            text = f"En el último minuto {did} {_n(abs(z), 1)} veces lo normal. Entra cuando pasa de {_n(BURST, 0)}."
            if abs(z) >= BURST:
                text = f"Este arreón ya lo {'vio con otra jugada abierta' if opened else 'aprovechó'}. Espera al siguiente."
        return {
            "symbol": symbol, "name": self._called(symbol), "side": -1 if z is not None and z < 0 else 1, "held": held, "price": self._price(symbol)[0] or None,
            "strength_pct": None if z is None else min(100.0, abs(z) / BURST * 100), "text": text,
        }  # fmt: skip

    def _headline(self, c: SimBot, m: dict) -> str:
        if not c.enabled:
            return "Está apagado. Al encenderlo, busca arreones y pone casi todo su dinero en cada jugada."
        if m["open"]:
            t, pnl = m["open"][0], sum(i["pnl"] for i in m["open"])
            return (
                f"Está jugando con {self._called(t['symbol'])} {WORDS[t['side']]}, con {plural(len(m['open']), 'operación', 'operaciones')}. Va {'ganando' if pnl > 0 else 'perdiendo'} {_n(abs(pnl))}. "
                f"El bróker le cierra todo si {'baja' if t['side'] > 0 else 'sube'} a {price_text(t['stop_loss'])}."
            )
        seen = {s: z for s, z in self._now.items() if z is not None}
        if not seen:
            return "Está juntando precios. Tarda menos de un minuto."
        s = max(seen, key=lambda s: abs(seen[s]))
        return f"Espera un arreón. El que más se mueve ahora es {self._called(s)}: {'sube' if seen[s] > 0 else 'baja'} {_n(abs(seen[s]), 1)} veces lo normal, y entra a partir de {_n(BURST, 0)}."

    # ---- jugadas ------------------------------------------------------------------------------
    def _state(self, c: SimBot, trades: list[TurboTrade]) -> tuple[float, float, list[TurboTrade]]:
        """(dinero ahora, garantía puesta, operaciones abiertas)."""
        opened = [t for t in trades if t.status == "open"]
        return self._money(c, trades)["equity"], sum(float(t.qty) * float(t.entry_price) / t.leverage for t in opened), opened

    @staticmethod
    def _wall(equity: float, margin: float, opened: list[tuple[float, float, int]], mid: float) -> float:
        """Precio con el que el bróker lo cierra todo. `opened`: (cantidad, entrada, dirección)."""
        side, qty = opened[0][2], sum(q for q, _, _ in opened)
        return max(0.0, mid - side * (equity - CLOSE_OUT * margin) / qty)

    async def step(self) -> None:
        new = self._look()
        async with self._sessions() as db:
            users = list((await db.scalars(select(TurboBot.user_id).where(TurboBot.enabled))).all())
        for user_id in users:
            if any(z is not None for z in self._now.values()):
                self._looked[user_id] = self._market._clock()
            if new:
                async with self._locks[user_id]:
                    await self._decide(user_id, new)

    async def _decide(self, user_id: int, new: dict[str, float]) -> None:
        c, trades = await self._load(user_id)
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, user_id)
        if self._off(c, risk) or any(t.status == "open" for t in trades) or self._money(c, trades)["equity"] <= RUIN:
            return
        symbol = max(new, key=lambda s: abs(new[s]))
        z, side, level = new[symbol], 1 if new[symbol] > 0 else -1, c.leverage
        mid, _, _ = self._price(symbol)
        far = TARGET * CLOSE_OUT / level
        put = PUT * self._money(c, trades)["equity"]
        text = (
            f"{self._called(symbol)} ha dado un arreón: en un minuto {'sube' if side > 0 else 'baja'} {_n(abs(z), 1)} veces lo normal. Apuesta a que sigue. Pone {_n(put)} {self._currency} y mueve {_n(put * level, 0)} (x{level}): "
            f"con un 0,1 % a favor gana {_n(put * level / 1000)}, y en contra pierde lo mismo. Si va ganando, añade hasta {TRADES} operaciones."
        )
        play = {"how": self.HOW, "checks": [], "burst": z, "first": mid, "target": mid * (1 + side * far), "until": self._market._clock() + HOLD, "context": await self._context(symbol)}
        await self._open(c, trades, symbol, side, level, put, text, play)
        await self._write(user_id, [("buy", symbol, text)])

    async def _open(self, c: SimBot, trades: list[TurboTrade], symbol: str, side: int, level: int, put: float, text: str, play: dict) -> None:
        equity, margin, opened = self._state(c, trades)
        mid, half, _ = self._price(symbol, opened[0].provider if opened else None)
        qty, now = _dec(put * level / mid), self._market._clock()
        cost = float(qty) * mid * half
        # abrir ya descuenta lo que costará cerrar, igual que en la pantalla de un bróker
        wall = _dec(self._wall(equity - 2 * cost, margin + put, [*((float(t.qty), float(t.entry_price), t.side) for t in opened), (float(qty), mid, side)], mid))
        async with self._sessions() as db:
            for t in opened:
                (await db.get(TurboTrade, t.id)).stop_loss = wall
            db.add(
                TurboTrade(
                    user_id=c.user_id, run=c.run, key=f"{c.run}-{len(trades)}-{int(now * 1000)}", symbol=symbol, provider=opened[0].provider if opened else self._home[symbol], leverage=level,
                    side=side, qty=qty, entry_price=_dec(mid), stop_loss=wall, fees=_dec(2 * cost), funding=D(0), funded_at=int(now), why=text[:600],
                    opened_at=datetime.fromtimestamp(now, UTC), seen=play | {"exit_cost": cost},
                )
            )  # fmt: skip
            await db.commit()

    async def _watch(self, user_id: int) -> None:
        """Cada segundo: cierre forzoso, meta, objetivo, tiempo y operaciones que añade."""
        c, trades = await self._load(user_id)
        equity, margin, opened = self._state(c, trades)
        if not opened:
            return
        first, (mid, fresh) = opened[0], self._mark(opened[0])
        if not fresh:
            return
        self._best[user_id, c.run] = max(self._best.get((user_id, c.run), START), equity)
        gone, side = first.side * (mid / first.seen["first"] - 1), first.side
        if equity <= CLOSE_OUT * margin:
            reason, why = "liquidation", "el bróker cierra todo, porque ha perdido la mitad de la garantía"
        elif equity >= GOAL:
            reason, why = "goal", f"ha llegado a {_n(GOAL, 0)}"
        elif gone >= TARGET * CLOSE_OUT / first.leverage:
            reason, why = "target", "ha llegado a la ganancia que buscaba"
        elif self._market._clock() >= first.seen["until"]:
            reason, why = "time", "ha pasado una hora"
        else:
            put = PUT * (equity - margin)
            if len(opened) < TRADES and put >= ADD * margin and c.enabled:
                text = f"Va ganando, así que añade otra operación de {self._called(first.symbol)} {WORDS[side]}: pone {_n(put)} {self._currency} más y mueve {_n(put * first.leverage, 0)}."
                await self._open(c, trades, first.symbol, side, first.leverage, put, text, {k: v for k, v in first.seen.items() if k != "exit_cost"})
                await self._write(user_id, [("buy", first.symbol, text)])
            return
        _, half, _ = self._price(first.symbol, first.provider)
        left = equity
        for i, t in enumerate(opened):
            extra = float(t.qty) * mid * half - float(t.seen["exit_cost"])  # el cierre ya estaba apuntado con el coste de entonces
            left -= extra
            if i == len(opened) - 1 and left < 0:
                extra += left  # lo que falte lo asume el bróker: no puede deber dinero
            await self._book(t.id, reason, mid, extra)
        lasted = self._market._clock() - first.opened_at.timestamp()
        text = f"Cierra la jugada de {self._called(first.symbol)} a los {self._time(lasted)}: {why}. Le quedan {_n(max(0.0, left))} {self._currency}."
        await self._write(user_id, [("liquidated" if reason == "liquidation" else "sell", first.symbol, text)])

    async def _sell(self, t: TurboTrade, reason: str, part: float = 1.0) -> float:
        mid, half, _ = self._price(t.symbol, t.provider)  # a mano se cierra con el último precio, aunque el mercado esté cerrado
        return await self._book(t.id, reason, mid or float(t.entry_price), float(t.qty) * mid * half - float(t.seen["exit_cost"]) if mid else 0.0)

    async def _write(self, user_id: int, news: list[tuple[str, str | None, str]]) -> None:
        """Solo en su diario: con tantas jugadas, un aviso por cada una no dejaría ver los demás."""
        state = json.loads(json.dumps((await self._load(user_id))[0].state))
        for kind, symbol, text in news:
            _note(state, kind, symbol, text)
        await self._save(user_id, state)

    @staticmethod
    def _time(seconds: float) -> str:
        n = max(1, round(seconds))
        return plural(n, "segundo", "segundos") if n < 120 else plural(round(n / 60), "minuto", "minutos") if n < 7200 else f"{_n(n / 3600, 1)} horas"

    # ---- intentos ------------------------------------------------------------------------------
    async def _over(self, user_id: int) -> None:
        c, trades = await self._load(user_id)
        if not trades or any(t.status == "open" for t in trades):
            return
        equity = self._money(c, trades)["equity"]
        if RUIN < equity < GOAL:
            return
        text = await self._again(c, equity, enabled=c.enabled)
        if equity >= GOAL:
            await self._alerts.system(KEY, f"{self.NAME}: {text}", user_id=user_id, severity="info")

    async def _again(self, c: SimBot, final: float, enabled: bool) -> str:
        """Apunta cómo acabó el intento y empieza otro."""
        trades = await self._all(c)
        started, ended = min(t.opened_at for t in trades), max(t.closed_at for t in trades)
        seconds = max(1.0, (ended - started).total_seconds())
        best = max(final, self._best.pop((c.user_id, c.run), START))
        result = "goal" if final >= GOAL else "ruin" if final <= RUIN else "manual"
        done = {
            "number": c.run, "result": result, "final": round(final, 2), "best": round(best, 2), "seconds": round(seconds), "leverage": trades[-1].leverage,
            "plays": len({t.seen["until"] for t in trades}), "trades": len(trades), "ended": utcnow().isoformat(),
        }  # fmt: skip
        old = {"attempts": 0, "reached": 0, "put": 0, "got": 0.0, "best": 0.0} | c.state.get("totals", {})
        totals = {
            "attempts": old["attempts"] + 1, "reached": old["reached"] + (result == "goal"), "put": old["put"] + START, "got": round(old["got"] + final, 2), "best": round(max(old["best"], best), 2),
        }  # fmt: skip
        ends = {"goal": f"ha llegado a {_n(GOAL, 0)}", "ruin": "lo ha perdido casi todo", "manual": "lo has terminado tú"}[result]
        text = f"Intento {c.run}: {ends} en {self._time(seconds)}. Acaba con {_n(final)} {self._currency} y llegó a tener {_n(best)}."
        c.state = c.state | {"attempts": [done, *c.state.get("attempts", [])][:KEPT], "totals": totals}
        _note(c.state, "goal" if result == "goal" else "liquidated" if result == "ruin" else "off", None, text)
        await super()._again(c, final, enabled)
        return text
