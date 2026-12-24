"""Bot «rápido»: imita a quien opera divisas y oro con mucho dinero prestado y operaciones de minutos.

Sigue los arreones del precio, al alza y a la baja, y apuesta más cuanto más claro lo ve. Paga la diferencia entre compra
y venta de un bróker, y este le cierra todo si pierde la mitad de lo que tiene puesto. Al quedarse casi sin nada empieza
otro intento. En las pruebas perdió casi todo con cualquier apalancamiento. No existe ninguna vía hacia dinero real.
"""

import json
import math
from collections import deque
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.analysis.trend import _n, price_text
from app.bot.leverage import KEY, WORDS, LeverageService, _dec, _note, _tell, log
from app.bot.practice import PracticeService, lessons
from app.core.clock import utcnow
from app.core.errors import Conflict, DartanError
from app.db.audit import audit
from app.db.models import AlertRule, FastBot, FastTrade, RiskSettings
from app.providers.base import ProviderError

START, RUIN = 500, 50
# Lo que cuesta como poco abrir y cerrar, en % de lo movido. Son diferencias normales de una cuenta de particular sin comisión aparte.
SPREADS = {"EUR": 0.009, "GBP": 0.011, "AUD": 0.017, "PAXG": 0.010}
NAMES = {"EUR": "Euro", "GBP": "Libra", "AUD": "Dólar australiano", "PAXG": "Oro"}
SLIP = 0.001  # % de deslizamiento por lado
LEVELS = (30, 50, 100, 200, 500)
CAPPED, CAP = ("AUD", "PAXG"), 20  # con x30, el máximo europeo para particulares, en estos dos es x20
BETS = {2: 0.60, 3: 0.95}  # parte de su dinero que pone según cuántas de las 3 condiciones cumple
CLOSE_OUT = 0.5  # el bróker cierra todo si queda la mitad de lo puesto como garantía
HOUR, MINUTE, HOLD = 3600, 60, 900  # segundos
WARM, SILENCE = 600, 60  # segundos de precios para empezar, y sin precios para olvidar lo visto
MEMORY = 1800  # segundos que pesan en cuánto se mueve
TREND, BURST, AGREE, ROOM = 2.0, 4.5, 1.0, 3.0
WIN, LOSE = 3.0, 1.0  # cierra ganando 3 veces lo que se mueve en 15 minutos, o perdiendo 1
TEXTS = {"hour": ("Lleva una hora subiendo.", "Lleva una hora bajando."), "minute": ("El último minuto también sube.", "El último minuto también baja."), "room": ("Se mueve bastante más de lo que cuesta operar.",) * 2}
YORK = ZoneInfo("America/New_York")


def market_open(t: float) -> bool:
    """Si está abierto el mercado mundial de divisas y oro: de domingo a viernes a las 17:00 de Nueva York, salvo Navidad y Año Nuevo."""
    day = datetime.fromtimestamp(t, YORK) + timedelta(hours=7)  # la jornada empieza a las 17:00 del día anterior
    return day.weekday() < 5 and (day.month, day.day) not in ((12, 25), (1, 1))


def reopens(t: float) -> int:
    hour = int(t) // 3600 * 3600
    while not market_open(hour):
        hour += 3600
    return hour


class Pace:
    """El precio de cada segundo durante la última hora y cuánto se está moviendo."""

    def __init__(self) -> None:
        self.at = 0
        self._seen: deque[float] = deque(maxlen=HOUR + 1)
        self._var = self._weight = 0.0
        self.was = False  # la ocasión tiene que aparecer: no vale la que ya estaba

    def _push(self, price: float) -> None:
        self._seen.append(price)
        self.at += 1
        if len(self._seen) > MINUTE:
            back = price / self._seen[-1 - MINUTE] - 1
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

    def read(self, cost: float) -> dict | None:
        """`cost`: lo que cuesta abrir y cerrar, en tanto por uno."""
        n = len(self._seen)
        if n <= WARM or self._weight <= 0.2 or self._var <= 0:
            return None
        now, speed = self._seen[-1], math.sqrt(self._var / self._weight)
        hour = (now / self._seen[0] - 1) / (speed * math.sqrt(HOUR)) if n > HOUR else 0.0
        minute = (now / self._seen[-1 - MINUTE] - 1) / (speed * math.sqrt(MINUTE))
        move = speed * math.sqrt(HOLD)
        room = move / cost
        burst = abs(minute) >= BURST and room >= 1
        found = burst or (abs(hour) >= TREND and room >= ROOM)
        lead = minute if burst else hour if found else hour + minute
        side = 1 if lead >= 0 else -1
        checks = [k for k, ok in (("hour", side * hour >= AGREE), ("minute", side * minute >= AGREE), ("room", room >= ROOM)) if ok]
        return {"side": side, "checks": checks, "found": found, "hour": hour, "minute": minute, "move": move, "room": room, "close": now}


class FastService(LeverageService):
    Bot, Trade = FastBot, FastTrade
    LEVELS, BUDGET, NAME, AUDIT, TEXTS = LEVELS, START, "Bot «rápido»", "fast", TEXTS
    EVIDENCE = json.loads((Path(__file__).parent / "fast.json").read_text(encoding="utf-8"))

    def __init__(self, sessions, market, alerts, eye, currency: str) -> None:
        super().__init__(sessions, market, alerts, eye, currency)
        self._paces: dict[str, Pace] = {}
        self._home: dict[str, str] = {}  # siempre el mismo proveedor: mezclar dos parecería un arreón
        self._asked: dict[str, float] = {}
        self._shown: dict[int, float] = {}

    # ---- precios ------------------------------------------------------------------------
    async def symbols(self) -> list[str]:
        if not await self.active():
            return []
        offered = await self._market.symbols()
        for s in (f"{b}/{self._currency}" for b in SPREADS):
            if s in offered:
                self._home.setdefault(s, offered[s][0])
        return list(self._home)

    def _price(self, symbol: str, provider: str | None = None) -> tuple[float, float, bool]:
        """(precio medio, lo que cuesta cada lado en tanto por uno, si es reciente)."""
        q = self._market.cached_quote(symbol, provider or self._home.get(symbol))
        if q is None:
            return 0.0, 0.0, False
        mid = (q.bid + q.ask) / 2 if q.bid and q.ask else q.last
        half = max((q.ask - q.bid) / mid if q.bid and q.ask else 0.0, SPREADS[symbol.split("/")[0]] / 100) / 2
        return mid, half + SLIP / 100, self._market.fresh(q)

    def _mark(self, t: FastTrade) -> tuple[float, bool]:
        mid, _, fresh = self._price(t.symbol, t.provider)
        return (mid, fresh) if mid else (float(t.entry_price), False)

    async def prepare(self) -> None:
        """Rellena la última hora al arrancar o después de un corte."""
        for symbol in await self.symbols():
            pace, clock = self._paces.setdefault(symbol, Pace()), self._market._clock()
            if clock - pace.at <= SILENCE or clock - self._asked.get(symbol, 0) < 60:
                continue
            self._asked[symbol] = clock
            try:
                rows = await self._market.provider(self._home[symbol]).fetch_candles(symbol, "1m", 120)
            except ProviderError as exc:
                log.warning("fast_history_failed", symbol=symbol, error=str(exc)[:200])
                continue
            pace.fill([r for r in rows if r[0] + MINUTE <= clock])

    def _look_now(self) -> dict[str, dict]:
        out, now = {}, int(self._market._clock())
        for symbol, pace in self._paces.items():
            mid, half, fresh = self._price(symbol)
            if fresh and pace.add(now, mid) and (r := pace.read(2 * half)):
                r["new"] = r["found"] and not pace.was
                pace.was = r["found"]
                out[symbol] = r
        return out

    # ---- lo que se ve ----------------------------------------------------------------------
    def _called(self, symbol: str) -> str:
        return NAMES.get(symbol.split("/")[0], symbol)

    async def view(self, user_id: int) -> dict:
        c, trades = await self._load(user_id)
        m, state, now = self._money(c, trades), c.state, self._market._clock()
        attempts, opened = state.get("attempts", []), market_open(now)
        m["liquidation_drop_pct"] = max(0.0, (m["equity"] - CLOSE_OUT * m["margin"]) / m["moved"] * 100) if m["moved"] else None
        async with self._sessions() as db:
            ended = list((await db.scalars(select(FastTrade).where(FastTrade.user_id == user_id, FastTrade.status != "open"))).all())
        book = lessons(ended)
        book["clear"] = [g | {"name": g["name"].replace("de 4", "de 3")} for g in book["clear"]]
        book["coin"] = [g | {"name": NAMES.get(g["name"].split("/")[0], g["name"])} for g in book["coin"]]
        return {
            "enabled": c.enabled, "leverage": c.leverage, "levels": LEVELS, "currency": self._currency, "run": c.run, "ruin": RUIN,
            **{k: v for k, v in m.items() if k not in ("fresh", "closed")}, "closed": m["closed"][::-1][:50], "day": await self._day(user_id, m),
            "attempt": len(attempts) + 1, "attempts": attempts[::-1], "best": max(state.get("best", START), m["equity"]),
            "late_since": self._late(c), "checked_at": state.get("checked_at"), "headline": state.get("headline"), "readings": list(state.get("readings", {}).values()),
            "diary": state.get("diary", []), "market_open": opened, "reopens": None if opened else reopens(now),
            "spreads": [{"name": NAMES[b], "pct": p, "leverage": self._level(c, b)} for b, p in SPREADS.items()], "lessons": book, "evidence": self.EVIDENCE,
        }  # fmt: skip

    @staticmethod
    def _level(c: FastBot, symbol: str) -> int:
        return CAP if c.leverage == LEVELS[0] and symbol.split("/")[0] in CAPPED else c.leverage

    # ---- encender, ajustar y volver a empezar ------------------------------------------------
    async def switch(self, user_id: int, enabled: bool, leverage: int) -> dict:
        if leverage not in LEVELS:
            raise DartanError("Ese nivel de apalancamiento no está disponible")
        async with self._locks[user_id], self._sessions() as db:
            c = await db.get(FastBot, user_id)
            if c is None:
                c = FastBot(user_id=user_id, enabled=False, budget=Decimal(START), daily_loss_pct=self.DAILY_LOSS, leverage=leverage, minute=True, both=True, run=1, state={})
                db.add(c)
            state = json.loads(json.dumps(c.state))
            if c.leverage != leverage:
                _note(state, "on", None, f"Apalancamiento cambiado de x{c.leverage} a x{leverage}. Vale para las operaciones nuevas.")
            if enabled and not c.enabled:
                _note(state, "on", None, f"Bot encendido con {_n(START, 0)} {self._currency} ficticios de salida y apalancamiento x{leverage}.")
                if await db.scalar(select(AlertRule.id).where(AlertRule.user_id == user_id, AlertRule.kind == KEY)) is None:
                    db.add(AlertRule(user_id=user_id, kind=KEY, cooldown_minutes=0))
            elif c.enabled and not enabled:
                _note(state, "off", None, "Bot apagado. No abre nada más; lo que tiene se cierra en su límite o a los 15 minutos.")
            c.enabled, c.leverage, c.state, c.updated_at = enabled, leverage, state, utcnow()
            audit(db, user_id, "fast.saved", enabled=enabled, leverage=leverage)
            await db.commit()
        return await self.view(user_id)

    async def restart(self, user_id: int) -> dict:
        async with self._locks[user_id]:
            c, trades = await self._load(user_id)
            if any(t.status == "open" for t in trades):
                raise Conflict("Todavía tiene operaciones abiertas. Pulsa antes «Vender todo y apagar»")
            if not trades:
                raise Conflict("Este intento todavía no ha empezado")
            await self._again(c, trades, "manual", enabled=True)
        return await self.view(user_id)

    async def _again(self, c: FastBot, trades: list[FastTrade], result: str, enabled: bool) -> str:
        """Apunta cómo acabó el intento y empieza otro con dinero nuevo."""
        m, old = self._money(c, trades), c.state
        attempts = old.get("attempts", [])
        number, start = len(attempts) + 1, min(t.opened_at for t in trades)
        hours = max(1, round((datetime.fromtimestamp(self._market._clock(), UTC) - start).total_seconds() / 3600))
        lasted = f"{hours} {'hora' if hours == 1 else 'horas'}" if hours < 48 else f"{round(hours / 24)} días"
        attempts = [*attempts, {
            "number": number, "result": result, "final": round(m["equity"], 2), "trades": len(trades), "wins": sum(t.pnl > 0 for t in trades), "leverage": c.leverage,
            "best": round(max(old.get("best", START), m["equity"]), 2), "lasted": lasted, "started": start.isoformat(), "ended": utcnow().isoformat(),
        }]  # fmt: skip
        state = {"attempts": attempts, "diary": old.get("diary", []), "readings": old.get("readings", {})}
        text = f"Intento {number}: {'se ha quedado casi sin nada' if result == 'ruin' else 'lo has terminado tú'}. Ha durado {lasted} y acaba con {_n(m['equity'])} {self._currency}."
        _note(state, "liquidated" if result == "ruin" else "off", None, text)
        _note(state, "on", None, f"Empieza el intento {number + 1} con {_n(START, 0)} {self._currency} ficticios y apalancamiento x{c.leverage}.")
        async with self._sessions() as db:
            row = await db.get(FastBot, c.user_id)
            row.run, row.enabled, row.state = row.run + 1, enabled, state
            audit(db, c.user_id, "fast.attempt", number=number + 1)
            await db.commit()
        return text

    # ---- operaciones ----------------------------------------------------------------------------
    async def _sell(self, t: FastTrade, reason: str, part: float = 1.0) -> float:
        mid, half, fresh = self._price(t.symbol, t.provider)
        if not fresh:
            raise DartanError("No hay un precio reciente")
        value = float(t.qty) * mid
        return await self._book(t.id, reason, mid, value * half - float(t.seen["exit_cost"]))  # el cierre ya estaba apuntado con el coste de entonces

    async def _watch(self, user_id: int) -> None:
        """Cada segundo: garantía del bróker, límites y tiempo máximo."""
        c, trades = await self._load(user_id)
        m, opened, news = self._money(c, trades), [t for t in trades if t.status == "open"], []
        if m["fresh"] and m["equity"] <= CLOSE_OUT * m["margin"]:
            left = m["equity"]
            for i, t in enumerate(opened):
                # si la pérdida supera lo que tenía, el bróker la asume: en Europa un particular no puede acabar debiendo
                await self._book(t.id, "liquidation", self._mark(t)[0], min(0.0, left) if i == 0 else 0.0)
            news.append(("sell", None, f"El bróker le cierra todo: ha perdido la mitad de lo que tenía puesto como garantía. Le quedan {_n(max(0.0, left))} {self._currency}."))
        else:
            now = self._market._clock()
            for t in opened:
                mark, fresh = self._mark(t)
                if not fresh:
                    continue
                reason = "stop_loss" if t.side * (mark - float(t.stop_loss)) <= 0 else "target" if t.side * (mark - t.seen["target"]) >= 0 else "time" if now >= t.seen["until"] else None
                if reason is None:
                    continue
                try:
                    pnl = await self._sell(t, reason)
                except DartanError as exc:
                    log.error("exit_failed", trade_id=t.id, error=exc.message)
                    continue
                why = {"stop_loss": "el precio ha llegado a su límite de pérdida", "target": "ha llegado a la ganancia que buscaba", "time": "han pasado 15 minutos"}[reason]
                news.append(("sell", t.symbol, f"Cierra {NAMES[t.symbol.split('/')[0]]} {WORDS[t.side]} porque {why}. {self._result(pnl)}"))
        if news:
            state = json.loads(json.dumps(c.state))
            _tell(state, news)
            await self._save(user_id, state)
            c, trades = await self._load(user_id)
        if trades and not any(t.status == "open" for t in trades) and self._money(c, trades)["equity"] <= RUIN:
            text = await self._again(c, trades, "ruin", enabled=c.enabled)
            await self._alerts.system(KEY, f"{self.NAME}: {text}", user_id=user_id, severity="warning")

    def _result(self, pnl: float) -> str:
        return f"{'Gana' if pnl > 0 else 'Pierde'} {_n(abs(pnl))} {self._currency}, con lo que cobra el bróker."

    # ---- decisiones -------------------------------------------------------------------------------
    async def step(self) -> None:
        found = self._look_now()
        async with self._sessions() as db:
            users = list((await db.scalars(select(FastBot.user_id).where(FastBot.enabled))).all())
        for user_id in users:
            clock = self._market._clock()
            if found:
                self._looked[user_id] = clock
            new = {s: r for s, r in found.items() if r["new"] and len(r["checks"]) in BETS}
            if new or not 0 <= clock - self._shown.get(user_id, 0) < 5:
                self._shown[user_id] = clock
                async with self._locks[user_id]:
                    await self._decide(user_id, found, new)

    async def _decide(self, user_id: int, found: dict[str, dict], new: dict[str, dict]) -> None:
        c = (await self._load(user_id))[0]
        state, news = json.loads(json.dumps(c.state)), []
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, user_id)
        off = PracticeService._off(c, risk)
        for symbol in sorted(new, key=lambda s: -len(new[s]["checks"])):
            if not off and (text := await self._enter(c, symbol, new[symbol])):
                news.append(("buy", symbol, text))
        m = self._money(c, (await self._load(user_id))[1])
        if m["fresh"]:
            state["best"] = round(max(state.get("best", START), m["equity"]), 2)
        held = {i["symbol"] for i in m["open"]}
        state["readings"] = {s: self._reading(s, found.get(s), s in held, off) for s in self._home}
        state["checked_at"] = utcnow().isoformat()
        state["headline"] = (
            f"Ahora no opera: {off}." if off
            else f"Tiene {len(held)} {'operación abierta' if len(held) == 1 else 'operaciones abiertas'}. Las cierra en su límite, en su ganancia o a los 15 minutos." if held
            else "Ahora no tiene nada abierto. Mira los precios cada segundo y entra en cuanto uno da un arreón."
        )  # fmt: skip
        _tell(state, news)
        await self._save(user_id, state)

    async def _enter(self, c: FastBot, symbol: str, r: dict) -> str:
        """Explicación de lo que abre, o vacío si no puede."""
        trades = (await self._load(c.user_id))[1]
        m, (mid, half, fresh) = self._money(c, trades), self._price(symbol)
        if not fresh or not m["fresh"] or m["equity"] <= RUIN or any(t.symbol == symbol and t.status == "open" for t in trades):
            return ""
        side, level = r["side"], self._level(c, symbol)
        put = min(BETS[len(r["checks"])] * m["equity"], 0.95 * m["equity"] - m["margin"])
        if put < 0.02 * m["equity"]:
            return ""
        qty = _dec(put * level / mid)
        moved, cost = float(qty) * mid, float(qty) * mid * half
        stop, target = mid * (1 - side * LOSE * r["move"]), mid * (1 + side * WIN * r["move"])
        text = (
            f"Abre {NAMES[symbol.split('/')[0]]} {WORDS[side]}. Pone {_n(put)} {self._currency} y mueve {_n(moved)} (x{level}): por cada 0,1 % a favor gana {_n(moved / 1000)}, y en contra pierde lo mismo. "
            f"Cumple {len(r['checks'])} de 3 condiciones. Abrir y cerrar le cuesta {_n(2 * cost)}. Cierra ganando en {price_text(target)}, perdiendo en {price_text(stop)} o a los 15 minutos."
        )
        context, now = await self._context(symbol), self._market._clock()
        async with self._sessions() as db:
            db.add(
                FastTrade(
                    user_id=c.user_id, run=c.run, key=self._key(c, symbol, self._now(trades)), symbol=symbol, provider=self._home[symbol], leverage=level, side=side,
                    qty=qty, entry_price=_dec(mid), stop_loss=_dec(stop), fees=_dec(2 * cost), funding=Decimal(0), funded_at=int(now), why=text, opened_at=datetime.fromtimestamp(now, UTC),
                    seen={
                        "checks": r["checks"], "move": r["move"], "momentum": r["hour"], "minute": r["minute"], "room": r["room"], "close": r["close"], "size": BETS[len(r["checks"])],
                        "exit_cost": cost, "target": target, "until": now + HOLD, "open_market": market_open(now), "context": context,
                    },
                )
            )  # fmt: skip
            await db.commit()
        return text

    @staticmethod
    def _reading(symbol: str, r: dict | None, held: bool, off: str | None) -> dict:
        name = NAMES[symbol.split("/")[0]]
        if r is None:
            return {"symbol": symbol, "name": name, "side": 0, "checks": [], "action": "none", "text": "Está juntando precios. Necesita la última hora para decidir.", "price": None}
        n = len(r["checks"])
        text = (
            "Ya tiene una operación abierta aquí." if held
            else f"No abre: {off}." if off
            else "Ha dado un arreón, pero no cumple bastantes condiciones." if r["found"] and n not in BETS
            else "Ya aprovechó este arreón o no le quedaba dinero libre. Espera al siguiente." if r["found"]
            else "Se mueve muy poco: abrir y cerrar costaría más de lo que suele moverse en 15 minutos." if r["room"] < 1
            else "Todavía no hay un arreón bastante fuerte."
        )  # fmt: skip
        return {
            "symbol": symbol, "name": name, "side": r["side"], "checks": [TEXTS[k][0 if r["side"] > 0 else 1] for k in r["checks"]],
            "action": "hold" if held else "wait", "text": text, "price": r["close"],
        }  # fmt: skip
