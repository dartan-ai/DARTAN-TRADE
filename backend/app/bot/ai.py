"""Los bots que opera la IA: al alza y a la baja, en 12 criptomonedas y en cualquier segundo.

La IA dice cuánto espera ganar en cada ocasión y cada bot lo corrige con lo que le ha pasado a él (learn.py). Llenan sus
huecos con lo mejor que hay en cada momento, sin esperar (con poco dinero si esperan perder), y salen cuando el movimiento lleva un rato parado o llegan a su
límite de pérdida. En las pruebas operar tanto pierde dinero: es lo que se eligió para que practiquen. docs/BOT-MAS-ACTIVOS.md.
"""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from sqlalchemy import select

from app.analysis.trend import _n, price_text
from app.bot import learn, rules
from app.bot.account import (
    FEE_PCT,
    MIN_ORDER,
    PASS,
    SLIPPAGE_BPS,
    WORDS,
    D,
    SimService,
    _dec,
    _pct,
    label,
    log,
    plural,
)
from app.bot.live import Now, Sight
from app.core.errors import DartanError
from app.db.models import (
    LeverageBot,
    LeverageTrade,
    PlainBot,
    PlainTrade,
    PracticeBot,
    PracticeTrade,
    RiskSettings,
    SimBot,
    SimTrade,
)
from app.paper.execution import simulate_fill

EVIDENCE = json.loads((Path(__file__).parent / "quick_tests.json").read_text(encoding="utf-8"))
AGAIN = 300  # segundos antes de volver a entrar en la misma moneda
PACES = {"15m": "15 minutos", "1h": "una hora"}
TRIAL = 0.25  # parte de una operación normal que pone cuando espera perder demasiado
CALM = 3600  # segundos que debe llevar parado el movimiento para cerrar: casi todos los que cerraban antes eran falsas alarmas
SPARE = 0.95  # sin dinero prestado deja algo libre para las comisiones


def size(equity: float, moved: float, leverage: int, slots: int) -> float:
    """Cuánto mueve la siguiente operación: una parte igual para cada una, sin pasar de lo que permite su nivel."""
    most = equity * (leverage if leverage > 1 else SPARE)
    value = min(most / slots, most - moved)
    return value if value >= MIN_ORDER else 0.0


class AiService(SimService):
    TEXTS, HOW = rules.CHECKS, "ia activa"
    SLOTS = 8  # operaciones a la vez
    PACE: ClassVar[str]  # tamaño de las velas que mira
    LEAST_HOPE = -0.002  # por debajo entra con menos dinero, no se para: sin operar no aprende

    def __init__(self, sessions, market, alerts, currency: str, sight: Sight) -> None:
        super().__init__(sessions, market, alerts, currency)
        self._sight = sight

    async def symbols(self) -> list[str]:
        return await self._sight.symbols() if await self.active() else []

    # ---- lo que espera ---------------------------------------------------------------------
    @staticmethod
    def _keys(symbol: str, side: int, count: int) -> dict[str, float]:
        """Los grupos de su cuaderno: esa moneda en esa dirección, y esas condiciones en esa dirección."""
        return {f"{symbol}|{side}": 0.98, f"{count}|{side}": 0.99}

    def _groups(self, t: SimTrade) -> dict[str, float]:
        return self._keys(t.symbol, t.side, len(t.seen.get("checks", []))) if t.seen.get("how") == self.HOW else {}

    def _hope(self, symbol: str, n: Now, side: int, book: dict) -> tuple[float, float] | None:
        """(lo que calcula la IA, lo que le corrige su experiencia), o None si no hay ocasión en esa dirección."""
        x = n.expected[side]
        return None if x is None else (x, learn.total(book, list(self._keys(symbol, side, len(n.snap.checks(side))))))

    def _best(self, symbol: str, n: Now, book: dict) -> tuple[int, float, float] | None:
        """(dirección, lo que calcula la IA, corrección) de la mejor de las dos direcciones."""
        found = [(side, *hope) for side in (1, -1) if (hope := self._hope(symbol, n, side, book))]
        return max(found, key=lambda f: f[1] + f[2]) if found else None

    # ---- lo que se ve ---------------------------------------------------------------------
    async def view(self, user_id: int) -> dict:
        out = await super().view(user_id)
        c, trades = await self._load(user_id)
        faded = {t.symbol: t.seen["faded"] for t in trades if t.status == "open" and "faded" in t.seen}
        held, now, book = {t["symbol"]: t["side"] for t in out["open"]}, self._sight.current(), c.state.get("notebook", {})
        sees = [self._reading(s, n, held.get(s, 0), len(held), book, faded.get(s)) for s, n in now.items()]
        test = EVIDENCE[self.ID]
        return out | {
            "kind": "ai", "slots": self.SLOTS, "checked_at": self._sight.at or None, "pace": PACES[self.PACE],
            "sees": sorted(sees, key=lambda r: (not r["held"], r["expected_pct"] is None, -(r["expected_pct"] or 0))), "tested": test,
        }  # fmt: skip

    def _reading(self, symbol: str, n: Now, held: int, used: int, book: dict, faded: float | None) -> dict:
        best = self._best(symbol, n, book)
        side = held or (best[0] if best else 1 if len(n.snap.up) >= len(n.snap.down) else -1)
        checks, hope = n.snap.checks(side), self._hope(symbol, n, side, book)
        good = hope is not None and sum(hope) > self.LEAST_HOPE
        if held and faded:
            left = max(1, math.ceil((faded + CALM - self._market._clock()) / 60))
            text = f"Tiene una operación {WORDS[held]}. El movimiento se ha parado: si no vuelve, la cierra dentro de {plural(left, 'minuto', 'minutos')}."
        elif held:
            text = f"Tiene una operación {WORDS[held]}. El movimiento sigue. Si se para una hora seguida, la cierra."
        elif hope is None:
            text = "No hay un movimiento claro en ninguna dirección."
        elif not good:
            text = f"Se mueve {WORDS[side]}, pero espera perder demasiado en ocasiones así. Si le sobra un hueco, entra con la cuarta parte, para seguir aprendiendo."
        elif used >= self.SLOTS:
            text = f"Entraría {WORDS[side]}, pero ya tiene todas sus operaciones ocupadas. Va por orden, de la que más espera a la que menos."
        else:
            text = f"Entra {WORDS[side]} en cuanto pueda."
        return {
            "symbol": symbol, "name": label(symbol), "side": side, "held": bool(held), "price": n.snap.price, "count": len(checks), "of": len(rules.CHECKS), "good": good,
            "expected_pct": sum(hope) * 100 if hope else None, "learned_pct": hope[1] * 100 if hope else None, "checks": [self.TEXTS[k][0 if side > 0 else 1] for k in checks], "text": text,
        }  # fmt: skip

    def _headline(self, c: SimBot, m: dict) -> str:
        n = len(m["open"])
        if not c.enabled:
            return "Está apagado. Al encenderlo, busca ocasiones en 12 criptomonedas, tanto si suben como si bajan."
        if not self._sight.current():
            return "Está cargando los últimos precios. Tarda un par de minutos."
        if not n:
            return "Ahora no tiene nada abierto. Entra en cuanto vea un movimiento claro en alguna moneda."
        rest = " En cuanto cierre una, entra en la siguiente mejor." if n >= self.SLOTS else " Llena las que faltan en cuanto vea otra ocasión."
        return f"Tiene {plural(n, 'operación abierta', 'operaciones abiertas')} de {self.SLOTS} posibles.{rest}"

    # ---- decisiones --------------------------------------------------------------------------
    async def step(self) -> None:
        now = self._sight.current()
        if self._sight.leader not in now:
            return
        async with self._sessions() as db:
            users = list((await db.scalars(select(self.Bot.user_id))).all())
        for user_id in users:
            c, trades = await self._load(user_id)
            if not c.enabled and not any(t.status == "open" for t in trades):
                continue
            if self._money(c, trades)["fresh"]:
                self._looked[user_id] = self._market._clock()
            if self._due(user_id, self._sign(trades, tuple((s, len(n.snap.up), len(n.snap.down)) for s, n in now.items()))):
                async with self._locks[user_id]:
                    await self._decide(user_id, now)

    async def _decide(self, user_id: int, now: dict[str, Now]) -> None:
        c, trades = await self._load(user_id)
        news: list = []
        for t in (t for t in trades if t.status == "open" and t.symbol in now):
            if not await self._calm(t, now[t.symbol].over(t.side)):
                continue
            try:
                pnl = await self._sell(t, "signal")
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                continue
            news.append(("sell", t.symbol, f"Cierra {t.symbol}, {WORDS[t.side]}, porque el movimiento se ha acabado: lleva una hora parado. {self._result(pnl)}"))
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, user_id)
        if self._off(c, risk) is None and not c.state.get("reached"):
            c, _ = await self._load(user_id)  # con lo que acaba de aprender al cerrar
            best = {s: b for s, n in now.items() if (b := self._best(s, n, c.state.get("notebook", {})))}
            for symbol in sorted(best, key=lambda s: -(best[s][1] + best[s][2])):
                try:
                    if text := await self._enter(c, symbol, now[symbol], *best[symbol]):
                        news.append(("buy", symbol, text))
                except DartanError as exc:
                    log.warning("enter_failed", bot=self.ID, symbol=symbol, error=exc.message)
        if news:
            self._acted[user_id] = ((), self._market._clock() - PASS)  # ha cambiado algo: lo vuelve a mirar en el siguiente segundo
            await self._write(user_id, news)
            await self._send(user_id, news)

    async def _calm(self, t: SimTrade, over: bool) -> bool:
        """Si el movimiento lleva parado lo bastante para cerrar. Apunta cuándo se paró y lo borra si vuelve."""
        clock, since = self._market._clock(), t.seen.get("faded")
        if over == (since is not None):
            return over and clock - since >= CALM
        seen = {k: v for k, v in t.seen.items() if k != "faded"} | ({"faded": clock} if over else {})
        async with self._sessions() as db:
            row = await db.get(self.Trade, t.id)
            if row.status == "open":
                row.seen = seen
                await db.commit()
        return False

    async def _enter(self, c: SimBot, symbol: str, n: Now, side: int, expected: float, learned: float) -> str:
        """Explicación de lo que abre, o vacío si no puede."""
        trades = await self._all(c)
        opened, m, key = [t for t in trades if t.status == "open"], self._money(c, trades), f"{symbol.replace('/', '-')}-{c.run}-{int(self._market._clock()) // AGAIN}"
        if len(opened) >= self.SLOTS or any(t.symbol == symbol for t in opened) or any(t.key == key for t in trades[-200:]) or not m["fresh"]:
            return ""  # en las pruebas decidía cada 5 minutos: no repite moneda antes
        value = size(m["equity"], m["moved"], c.leverage, self.SLOTS)
        if not value:
            return ""
        trial = expected + learned <= self.LEAST_HOPE
        if trial:
            value = max(MIN_ORDER, value * TRIAL)
        far = rules.stop_distance(n.snap.move)
        book = await self._market.order_book(symbol)
        qty = _dec(value / float((book.asks if side > 0 else book.bids)[0][0]))
        fill = simulate_fill(book, "buy" if side > 0 else "sell", qty, FEE_PCT, SLIPPAGE_BPS)
        price = float(fill.price)
        moved, stop = price * float(qty), price * (1 - side * far)
        checks = n.snap.checks(side)
        puts = f", poniendo {_n(moved / c.leverage)} (x{c.leverage})" if c.leverage > 1 else ""
        text = (
            f"Abre {symbol} {WORDS[side]} con {_n(moved)} {self._currency}{puts}: gana si {'sube' if side > 0 else 'baja'}. {self._why(expected, learned, trial)} "
            f"Cumple {len(checks)} de {len(rules.CHECKS)} condiciones. "
            f"Cierra si {'baja' if side > 0 else 'sube'} hasta {price_text(stop)}, y entonces perdería unos {_n(moved * (far + 2 * FEE_PCT / 100))} {self._currency}."
        )
        context, clock = await self._context(symbol), self._market._clock()
        async with self._sessions() as db:
            db.add(
                self.Trade(
                    user_id=c.user_id, run=c.run, key=key, symbol=symbol, provider=book.provider, leverage=c.leverage, side=side, qty=qty, entry_price=fill.price,
                    stop_loss=_dec(stop), fees=fill.fee, funding=D(0), funded_at=int(clock), why=text, opened_at=datetime.fromtimestamp(clock, UTC),
                    seen={
                        "how": self.HOW, "checks": checks, "move": n.snap.move, "momentum": n.snap.momentum, "close": n.snap.price, "expected": expected, "learned": learned, "context": context,
                    },
                )
            )  # fmt: skip
            await db.commit()
        if not self._market.cached_quote(symbol, book.provider):
            await self._market.refresh_quotes([symbol])
        return text

    def _why(self, expected: float, learned: float, trial: bool) -> str:
        """Qué espera y cuánto de eso sale de lo que le ha pasado a él."""

        def words(x: float) -> str:
            return f"{'ganar' if x >= 0 else 'perder'} un {_pct(abs(x) * 100, 2)}"

        text = f"En ocasiones parecidas, la IA calcula {words(expected)} de media después de costes"
        if abs(learned) >= 0.00005:
            text += f", y con lo que ha aprendido de sus operaciones espera {words(expected + learned)}"
        return text + ("." if expected + learned > 0 else ". Entra solo con la cuarta parte de lo normal, para seguir aprendiendo." if trial else ". Entra igualmente, para practicar.")


class PlainService(AiService):
    Bot, Trade, ID, NAME, PACE = PlainBot, PlainTrade, "plain", "Bot sin apalancar", "1h"
    SLOTS = 5


class LeverageService(AiService):
    Bot, Trade, ID, NAME, PACE = LeverageBot, LeverageTrade, "leverage", "Bot apalancado", "1h"
    LEVELS = (2, 3, 5)


class PracticeService(AiService):
    Bot, Trade, ID, NAME, PACE = PracticeBot, PracticeTrade, "practice", "Bot de prácticas", "15m"
    LEAST_HOPE = -math.inf  # siempre lleno: es el que más practica
