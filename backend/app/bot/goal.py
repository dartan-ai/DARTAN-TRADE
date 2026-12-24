"""Bot «objetivo grande»: intenta pasar de 500 a 4.000 ficticios apostando fuerte, al alza y a la baja.

Opera criptomonedas y las acciones, fondos y metales más negociados de Kraken. Mira velas de 4 horas y mueve 5 veces lo que tiene, en un máximo de 3 operaciones, más 2 de prueba a mitad de tamaño. Cada 4 horas repasa el pasado reciente y,
si otra forma de entrar demuestra ser mejor, la cambia. Si se queda casi sin nada, empieza otro intento sin olvidar lo
aprendido. En las pruebas lo perdió casi todo la mayoría de las veces. No existe ninguna vía hacia dinero real.
"""

import asyncio
import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.analysis.trend import _n, price_text
from app.bot import rules, ways
from app.bot.leverage import DAY, KEY, SLIPPAGE_BPS, WORDS, LeverageService, _dec, _note, _tell, fee_of, is_token, log
from app.bot.practice import PracticeService, lessons, look
from app.core.clock import utcnow
from app.core.errors import Conflict, DartanError
from app.db.audit import audit
from app.db.models import AlertRule, GoalBot, GoalTrade, RiskSettings
from app.market import groups
from app.market.history import HistoryService
from app.paper.execution import simulate_fill
from app.plans.service import FEE_TOKENS, broken

START, GOAL, RUIN = 500, 4000, 50
TRIALS, TRIAL_SIZE, TRIAL_CHECKS = 2, 0.5, 3  # apuestas de prueba, a mitad de tamaño, donde su forma de entrar no entraría
HISTORY = 365 * DAY  # para repasar 90 días hace falta mucha historia previa: la previsión aprende con ella
KEEP = 40
# Los que en diciembre de 2026 tenían compradores y vendedores de sobra. De los demás tokens, casi ninguno se negocia.
TOKENS = (
    "SPYx", "QQQx", "GLDx", "NVDAx", "SPCXx", "AAPLx", "MSFTx", "GOOGLx", "AMZNx", "METAx", "TSLAx", "AMDx", "INTCx",
    "SNDKx", "SKHYx", "MSTRx", "COINx", "HOODx", "CRCLx", "ANTx",
)  # fmt: skip
GUIDE = "SPYx"  # el S&P 500 hace con ellos el papel de Bitcoin
DEAR = 0.15  # % que puede costar cruzar el libro de un token, con deslizamiento: por encima no abre
MARKETS = {"crypto": "Criptomonedas", "stock": "Acciones", "fund": "Fondos de bolsa", "metal": "Metales", "forex": "Divisas"}
TEXTS = {
    "supertrend": ("Sube con un límite detrás.", "Baja con un límite detrás."),
    "averages": ("Su precio medio reciente supera al de antes.", "Su precio medio reciente está por debajo del de antes."),
    "breakout": ("Lo último que hizo fue superar su máximo de 3 días.", "Lo último que hizo fue perder su mínimo de 3 días."),
    "long_mean": ("Está más cara que su media de 17 días.", "Está más barata que su media de 17 días."),
}


def sessions(rows: list) -> list:
    """Solo días laborables, como en las pruebas: el fin de semana casi no se negocia."""
    return [r for r in rows if weekday(int(r[0]))]


def weekday(t: int) -> bool:
    return time.gmtime(t).tm_wday < 5


def label(symbol: str) -> str:
    return (groups.name(symbol) if is_token(symbol) else None) or symbol.split("/")[0]


class GoalService(PracticeService):
    Bot, Trade, TF = GoalBot, GoalTrade, "4h"
    DAILY_LOSS, BUDGET, LEVELS = 100.0, START, (ways.LEVERAGE,)  # sin tope diario: las pruebas se hicieron sin él
    NAME, AUDIT = "Bot «objetivo grande»", "goal"
    EVIDENCE = json.loads((Path(__file__).parent / "goal.json").read_text(encoding="utf-8"))

    def __init__(self, sessions, market, alerts, eye, currency: str, history: HistoryService) -> None:
        super().__init__(sessions, market, alerts, eye, currency)
        self._history, self._studied = history, {}

    # ---- lo que se ve -------------------------------------------------------------------
    async def view(self, user_id: int) -> dict:
        out = await LeverageService.view(self, user_id)
        c, _ = await self._load(user_id)
        state, current = c.state, c.state.get("way", 0)
        attempts = state.get("attempts", [])
        review = state.get("review")
        for k in ("now", "minute", "both", "levels", "needed", "risk_pct", "daily_loss_pct", "paused"):
            out.pop(k)
        return out | {
            "next_check": self._next(), "fee_tokens_pct": FEE_TOKENS, "markets": len(await self._offered()), "goal": GOAL, "ruin": RUIN, "best": max(state.get("best", START), out["equity"]),
            "attempt": len(attempts) + (0 if state.get("reached") else 1), "attempts": attempts[::-1], "reached": bool(state.get("reached")),
            "way": ways.WAYS[current].text, "changes": state.get("changes", []), "learned": state.get("learned", []),
            "review": review and {
                "at": review["at"], "text": review["text"],
                "rows": sorted(
                    ({"way": w.text, "first": START * a, "last": START * b, "current": i == current} for i, (w, a, b) in enumerate(zip(ways.WAYS, review["first"], review["last"], strict=True))),
                    key=lambda r: -r["first"],
                ),
            },
            "lessons": self._notebook(await self._ended(user_id)), "limits": {"max_positions": ways.POSITIONS + TRIALS, "min_order": rules.MIN_ORDER}, "evidence": self.EVIDENCE,
        }  # fmt: skip

    @staticmethod
    def _notebook(ended: list[GoalTrade]) -> dict:
        kinds = (("Con su forma de entrar", [t for t in ended if t.seen["size"] >= 1]), ("Apuestas de prueba", [t for t in ended if t.seen["size"] < 1]))
        where: dict[str, list[GoalTrade]] = {}
        for t in ended:
            where.setdefault(MARKETS[groups.group(t.symbol)], []).append(t)
        market = [{"name": name, **lessons(items)["total"]} for name, items in where.items()]
        return lessons(ended) | {"market": sorted(market, key=lambda g: -g["pnl"]), "kind": [{"name": name, **lessons(items)["total"]} for name, items in kinds if items]}

    # ---- encender, apagar y volver a empezar ----------------------------------------------
    async def switch(self, user_id: int, enabled: bool) -> dict:
        async with self._locks[user_id], self._sessions() as db:
            c = await db.get(GoalBot, user_id)
            if c is None:
                c = GoalBot(user_id=user_id, enabled=False, budget=Decimal(START), daily_loss_pct=self.DAILY_LOSS, leverage=ways.LEVERAGE, minute=True, both=True, run=1, state={})
                db.add(c)
            state = json.loads(json.dumps(c.state))
            if enabled and state.get("reached"):
                raise Conflict("Ya ha llegado a su objetivo. Pulsa «Empezar otro intento» para probar de nuevo")
            if enabled and not c.enabled:
                state.pop("seen", None)  # al encender revisa el mercado en el momento
                _note(state, "on", None, f"Bot encendido. Busca pasar de {_n(START, 0)} a {_n(GOAL, 0)} {self._currency} ficticios.")
                if await db.scalar(select(AlertRule.id).where(AlertRule.user_id == user_id, AlertRule.kind == KEY)) is None:
                    db.add(AlertRule(user_id=user_id, kind=KEY, cooldown_minutes=0))
            elif c.enabled and not enabled:
                _note(state, "off", None, "Bot apagado. No abre nada más; lo que ya tiene conserva su límite de pérdida.")
            c.enabled, c.state, c.updated_at = enabled, state, utcnow()
            audit(db, user_id, "goal.saved", enabled=enabled)
            await db.commit()
            self._tried.pop(user_id, None)
        return await self.view(user_id)

    async def restart(self, user_id: int) -> dict:
        async with self._locks[user_id]:
            c, trades = await self._load(user_id)
            if any(t.status == "open" for t in trades):
                raise Conflict("Todavía tiene operaciones abiertas. Pulsa antes «Vender todo y apagar»")
            if not trades and not c.state.get("reached"):
                raise Conflict("Este intento todavía no ha empezado")
            state = json.loads(json.dumps(c.state))
            if not state.get("reached"):
                self._finish(c, trades, state, "manual")
            await self._begin(user_id, state, enabled=True)
        return await self.view(user_id)

    def _finish(self, c: GoalBot, trades: list[GoalTrade], state: dict, result: str) -> float:
        """Apunta cómo acabó el intento."""
        m = self._money(c, trades)
        state["attempts"] = [
            *state.get("attempts", []),
            {
                "number": len(state.get("attempts", [])) + 1, "result": result, "final": round(m["equity"], 2), "trades": len(trades),
                "best": round(max(state.get("best", START), m["equity"]), 2), "ended": utcnow().isoformat(),
                "started": min((t.opened_at for t in trades), default=utcnow()).isoformat(),
            },
        ]  # fmt: skip
        return m["equity"]

    async def _begin(self, user_id: int, state: dict, enabled: bool) -> None:
        """Otro intento con dinero nuevo. Conserva su forma de entrar, sus repasos y su cuaderno."""
        state = {k: state[k] for k in ("way", "review", "changes", "learned", "told", "attempts", "diary", "studied") if k in state}
        number = len(state["attempts"]) + 1
        _note(state, "on", None, f"Empieza el intento {number} con {_n(START, 0)} {self._currency} ficticios. Entra como ha aprendido: {ways.WAYS[state.get('way', 0)].text}.")
        async with self._sessions() as db:
            row = await db.get(GoalBot, user_id)
            row.run, row.enabled, row.state = row.run + 1, enabled, state
            audit(db, user_id, "goal.attempt", number=number)
            await db.commit()
        self._tried.pop(user_id, None)

    async def _liquidate(self, c: GoalBot, trades: list[GoalTrade], m: dict) -> None:
        await super()._liquidate(c, trades, m)
        await self._over(c.user_id, was_on=c.enabled)

    async def _watch(self, user_id: int) -> None:
        await super()._watch(user_id)
        await self._over(user_id)

    async def _over(self, user_id: int, was_on: bool | None = None) -> None:
        """Acaba el intento si ha llegado a la meta o se ha quedado casi sin nada."""
        c, trades = await self._load(user_id)
        m, state = self._money(c, trades), json.loads(json.dumps(c.state))
        if state.get("reached") or not trades or not m["fresh"] or RUIN < m["equity"] < GOAL:
            return
        won = m["equity"] >= GOAL
        opened = [t for t in trades if t.status == "open"]
        waiting = [t for t in opened if self._shut(t.symbol)]  # se cierran en cuanto abra la bolsa
        for t in (t for t in opened if t not in waiting):
            try:
                await self._sell(t, "goal" if won else "ruin")
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                return  # se reintenta en 2 segundos
        if waiting:
            return
        c, trades = await self._load(user_id)
        self._lessons(state, await self._ended(user_id))
        final = self._finish(c, trades, state, "goal" if won else "ruin")
        number, days = len(state["attempts"]), self._days(state["attempts"][-1])
        text = f"Intento {number}: {'ha llegado a su objetivo' if won else 'se ha quedado casi sin nada'}. Acaba con {_n(final)} {self._currency} en {days}."
        if won:
            state |= {"reached": True, "headline": text}
            _note(state, "goal", None, text)
            await self._save(user_id, state, enabled=False)
        else:
            _note(state, "liquidated", None, text)
            await self._begin(user_id, state, enabled=c.enabled if was_on is None else was_on)
        await self._alerts.system(KEY, f"{self.NAME}: {text}", user_id=user_id, severity="info" if won else "warning")

    @staticmethod
    def _days(attempt: dict) -> str:
        n = max(1, round((datetime.fromisoformat(attempt["ended"]) - datetime.fromisoformat(attempt["started"])).total_seconds() / DAY))
        return f"{n} {'día' if n == 1 else 'días'}"

    # ---- aprender ------------------------------------------------------------------------
    async def step(self) -> None:
        async with self._sessions() as db:
            users = list((await db.scalars(select(GoalBot.user_id).where(GoalBot.enabled))).all())
        for user_id in users:
            await self._study(user_id)  # antes de decidir, como en las pruebas
        await super().step()

    async def stop(self, user_id: int) -> dict:
        await super().stop(user_id)
        async with self._locks[user_id]:
            c, _ = await self._load(user_id)
            state = json.loads(json.dumps(c.state))
            self._lessons(state, await self._ended(user_id))
            await self._save(user_id, state)
        return await self.view(user_id)

    async def _study(self, user_id: int) -> None:
        """Al cerrar cada vela de 4 horas compara sus formas de entrar con precios recientes."""
        c, _ = await self._load(user_id)
        clock = self._market._clock()
        bar = int(clock) // ways.BAR
        if c.state.get("studied") == bar or clock - self._studied.get(user_id, 0) < 600 or clock % ways.BAR < 5:
            return
        self._studied[user_id] = clock
        if (b := await self._bars(bar * ways.BAR)) is None:
            return
        found = await asyncio.to_thread(ways.review, b, c.state.get("way", 0))
        async with self._locks[user_id]:
            c, _ = await self._load(user_id)
            state, old, new = json.loads(json.dumps(c.state)), c.state.get("way", 0), found["way"]
            best, last = ways.WAYS[found["best"]], found["last"]
            if new != old:
                text = (
                    f"Cambia su forma de entrar. Ahora pide {ways.WAYS[new].text}. Fue la mejor de {len(ways.WAYS)} en 60 días y también ganó a la suya en los últimos 30 días: "
                    f"{_n(START, 0)} habrían acabado en {_n(START * last[new], 0)}, y con la de antes en {_n(START * last[old], 0)}."
                )
                state["changes"] = [{"at": utcnow().isoformat(), "from": ways.WAYS[old].text, "to": ways.WAYS[new].text, "text": text}, *state.get("changes", [])][:KEEP]
            elif found["best"] == old:
                text = f"No cambia nada: su forma de entrar ha sido la mejor de las {len(ways.WAYS)} que compara con precios recientes."
            else:
                text = f"No cambia nada: probó a pedir {best.text}, pero en los últimos 30 días no mejoró a la suya."
            state |= {"way": new, "studied": bar, "review": {"at": utcnow().isoformat(), "text": text, "first": found["first"], "last": last}}
            if new != old:
                _note(state, "learn", None, text)
            await self._save(user_id, state)

    async def _bars(self, end: int) -> ways.Bars | None:
        series = {}
        for symbol in await self._eye._symbols():
            try:
                h = await self._history.load(symbol, self.TF, end - HISTORY, end)
            except DartanError as exc:
                log.warning("study_history_failed", symbol=symbol, error=exc.message)
                continue
            if len(h.rows) > ways.FIRST + ways.LAST + 201:
                series[symbol] = h.rows
        if self._eye.leader not in series or len(series) < 6:
            return None
        return await asyncio.to_thread(ways.bars, series, self._eye.leader, end)

    def _lessons(self, state: dict, ended: list[GoalTrade]) -> None:
        """Una línea por operación cerrada: qué apunta y qué cambia en la siguiente."""
        ended = sorted(ended, key=lambda t: (t.closed_at, t.id))
        for i in range(state.get("told", 0), len(ended)):
            t = ended[i]
            same = [x for x in ended[: i + 1] if x.side == t.side]
            wins, pnl = sum(x.pnl > 0 for x in same), float(t.pnl)
            text = (
                f"{label(t.symbol)} {WORDS[t.side]}: {'gana' if pnl > 0 else 'pierde'} {_n(abs(pnl))} {self._currency}. {'Era de prueba y entró' if t.seen['size'] < 1 else 'Entró'} viendo {len(t.seen['checks'])} de 4 condiciones. "
                f"Apunta que {WORDS[t.side]} lleva {wins} {'ganada' if wins == 1 else 'ganadas'} de {len(same)}. "
                f"En la siguiente no cambia nada: decide si cambia en su repaso de cada 4 horas, y ahora pide {ways.WAYS[state.get('way', 0)].text}."
            )
            state["learned"] = [{"at": t.closed_at.isoformat(), "symbol": t.symbol, "pnl": pnl, "text": text}, *state.get("learned", [])][:KEEP]
        state["told"] = len(ended)

    # ---- decisiones --------------------------------------------------------------------------
    async def _hourly(self, candle: int) -> tuple[dict[str, dict], list[str]]:
        found, failed = await super()._hourly(candle)
        seen, late = await self._tokens(candle)
        return found | seen, failed + late

    async def _offered(self) -> list[str]:
        offered = await self._market.symbols()
        return [s for s in (f"{b}/{self._currency}" for b in TOKENS) if s in offered]

    async def _tokens(self, candle: int) -> tuple[dict[str, dict], list[str]]:
        """Acciones, fondos y metales con la bolsa abierta. Lo que no tiene datos suficientes se salta sin frenar lo demás."""
        out, failed = {}, []
        for symbol in await self._offered() if weekday(candle) else []:
            if self._shut(symbol):
                continue
            try:
                cs = await self._market.candles(symbol, self.TF, closed_only=True)
            except DartanError:
                failed.append(symbol)
                continue
            rows = sessions(cs.closed(self._market._clock()))
            if cs.quality.usable and rows and int(rows[-1][0]) == candle and not broken(rows) and (r := await asyncio.to_thread(look, rows)):
                out[symbol] = r
        return out, failed

    async def _practice(self, user_id: int, candle: int, found: dict[str, dict] | None, failed: list[str]) -> None:
        c, trades = await self._load(user_id)
        before = c.state
        state, news = json.loads(json.dumps(before)), []
        self._new_day(c, trades, state, [])
        if (m := self._money(c, trades))["fresh"]:
            state["best"] = round(max(state.get("best", START), m["equity"]), 2)
        if found:
            for key, guide in (("top", self._eye.leader), ("top_tokens", f"{GUIDE}/{self._currency}")):
                lead = found.get(guide)
                state[key] = [len(lead["up"]), len(lead["down"])] if lead else None
            said = await self._close_ended(trades, found, news)
            said |= await self._open_new(c, state, candle, {s: r for s, r in found.items() if said.get(s, ("",))[0] != "hold"}, news)
            state["readings"] = {s: self._reading(s, r, *said[s]) for s, r in found.items()} | {s: self._unread(s, candle) for s in await self._offered() if s not in found}
            state["checked_at"] = utcnow().isoformat()
            held = sum(t.status == "open" for t in (await self._load(user_id))[1])
            moved = [label(s) for k, s, _ in news if k == "buy"]
            state["headline"] = (
                f"Acaba de abrir {', '.join(moved)}." if moved
                else f"Tiene {held} {'operación abierta' if held == 1 else 'operaciones abiertas'} y las vigila cada 2 segundos." if held
                else "Ahora no tiene nada abierto. Vuelve a mirar cuando cierre la próxima vela de 4 horas."
            )  # fmt: skip
            if not failed:
                state["seen"] = candle
        _tell(state, news)
        self._lessons(state, await self._ended(user_id))
        if state != before:
            await self._save(user_id, state)
        await self._over(user_id)

    async def _open_new(self, c: GoalBot, state: dict, candle: int, found: dict[str, dict], news: list) -> dict[str, tuple[str, str]]:
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, c.user_id)
        way, said = ways.WAYS[state.get("way", 0)], {}
        clear = {s: max(len(r["up"]), len(r["down"])) for s, r in found.items()}
        own = {s: way.side(len(r["up"]), len(r["down"]), state["top_tokens" if is_token(s) else "top"]) for s, r in found.items()}
        trial = {s: 0 if clear[s] < TRIAL_CHECKS else 1 if len(r["up"]) >= len(r["down"]) else -1 for s, r in found.items()}
        for sides, most, size in ((own, ways.POSITIONS, 1.0), (trial, TRIALS, TRIAL_SIZE)):  # primero las suyas y después las de prueba
            count = {s: len(found[s]["up" if side > 0 else "down"]) if side else 0 for s, side in sides.items()}
            for symbol in sorted(found, key=lambda s: (-count[s], -sides[s] * found[s]["momentum"])):
                r = found[symbol]
                trades = (await self._load(c.user_id))[1]
                if said.get(symbol, ("",))[0] == "buy" or (symbol in said and not sides[symbol]):
                    continue  # ya ha entrado, o ya se dijo por qué no y tampoco sirve de prueba
                if not sides[symbol]:
                    why = f"cumple {len(r['up'])} de 4 al alza y {len(r['down'])} de 4 a la baja, y ahora pide {way.text}"
                elif off := self._off(c, risk):
                    why = off
                elif sum(t.status == "open" and (t.seen["size"] < 1) == (size < 1) for t in trades) >= most:
                    why = f"ya tiene {most} operaciones {'de prueba' if size < 1 else 'normales'} abiertas, su máximo"
                elif any(t.key == self._key(c, symbol, candle) for t in trades):
                    why = "ya operó con ella en esta vela"
                else:
                    try:
                        why, text = await self._enter(c, trades, symbol, r, sides[symbol], candle, size)
                    except DartanError as exc:
                        why, text = exc.message[:1].lower() + exc.message[1:], ""
                    if text:
                        said[symbol] = ("buy", text)
                        news.append(("buy", symbol, text))
                        continue
                said[symbol] = ("wait", f"No abre: {why}.")
        return said

    async def _enter(self, c: GoalBot, trades: list[GoalTrade], symbol: str, r: dict, side: int, candle: int, size: float) -> tuple[str, str]:
        m, far = self._money(c, trades), rules.stop_distance(r["move"])
        if not m["fresh"]:
            return "falta un precio reciente de lo que ya tiene", ""
        if m["equity"] >= GOAL:
            return "ya ha llegado a su objetivo y está cerrando lo que tiene", ""
        value = m["equity"] * ways.LEVERAGE / ways.POSITIONS * size
        if value < rules.MIN_ORDER:
            return "no le queda dinero suficiente", ""
        checks = r["up" if side > 0 else "down"]
        book = await self._market.order_book(symbol)
        fee = fee_of(symbol)
        qty = _dec(value / float((book.asks if side > 0 else book.bids)[0][0]))
        fill = simulate_fill(book, "buy" if side > 0 else "sell", qty, fee, SLIPPAGE_BPS)
        if is_token(symbol) and fill.cost_pct() > DEAR:
            return "ahora mismo hay demasiada diferencia entre su precio de compra y el de venta", ""
        price = float(fill.price)
        moved, stop = price * float(qty), price * (1 - side * far)
        text = (
            f"{'Apuesta de prueba, a mitad de tamaño. ' if size < 1 else ''}Abre {f'{label(symbol)} ({symbol})' if is_token(symbol) else symbol} {WORDS[side]}, moviendo {_n(moved)} {self._currency}: gana unos {_n(moved / 100)} por cada 1 % que {'suba' if side > 0 else 'baje'}, y pierde lo mismo al revés. "
            f"Cumple {len(checks)} de 4 condiciones. Cerrará si {'baja' if side > 0 else 'sube'} hasta {price_text(stop)}, y entonces perdería unos "
            f"{_n(moved * (far + 2 * fee / 100))} {self._currency}."
        )
        context = await self._context(symbol)
        async with self._sessions() as db:
            db.add(
                GoalTrade(
                    user_id=c.user_id, run=c.run, key=self._key(c, symbol, candle), symbol=symbol, provider=book.provider, leverage=c.leverage, qty=qty, side=side,
                    seen={"checks": checks, "move": r["move"], "momentum": r["momentum"], "close": r["close"], "size": size, "way": c.state.get("way", 0), "context": context},
                    entry_price=fill.price, stop_loss=_dec(stop), fees=fill.fee, funding=Decimal(0), funded_at=int(self._market._clock()), why=text,
                    opened_at=datetime.fromtimestamp(self._market._clock(), UTC),
                )
            )  # fmt: skip
            await db.commit()
        if not self._market.cached_quote(symbol, book.provider):
            await self._market.refresh_quotes([symbol])
        return "", text

    def _unread(self, symbol: str, candle: int) -> dict:
        shut = self._shut(symbol) or not weekday(candle)
        text = "La bolsa está cerrada. La revisará cuando abra." if shut else "Todavía no hay datos suficientes para valorarla."
        return {"symbol": symbol, "up": 0, "down": 0, "action": "closed" if shut else "none", "text": text, "price": None, "checks": [], "name": label(symbol)}

    @staticmethod
    def _reading(symbol: str, r: dict, action: str, text: str) -> dict:
        up = len(r["up"]) >= len(r["down"])
        return PracticeService._reading(symbol, r, action, text) | {"checks": [TEXTS[k][0 if up else 1] for k in r["up" if up else "down"]], "name": label(symbol) if is_token(symbol) else None}
