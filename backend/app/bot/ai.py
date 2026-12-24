"""Los bots que opera la IA: al alza y a la baja, en 12 criptomonedas y en cualquier segundo.

La IA dice cuánto espera ganar en cada ocasión. Entran si espera ganar y la ocasión aguanta 4 horas; salen cuando el
movimiento lleva 4 horas acabado o llega a su límite de pérdida. Solo se diferencian en cuánto mueven y en cuántas
operaciones lo reparten. Pruebas en docs/BOT-CAMBIO-DE-ESTRATEGIA.md.
"""

import json
import math
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.analysis.trend import _n, price_text
from app.bot import rules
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
    _tell,
    label,
    log,
    plural,
)
from app.bot.live import HOLD, Now, Sight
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
)
from app.paper.execution import simulate_fill

EVIDENCE = json.loads((Path(__file__).parent / "ai.json").read_text(encoding="utf-8"))
SPARE = 0.95  # sin dinero prestado deja algo libre para las comisiones


def size(equity: float, moved: float, leverage: int, slots: int) -> float:
    """Cuánto mueve la siguiente operación: una parte igual para cada una, sin pasar de lo que permite su nivel."""
    most = equity * (leverage if leverage > 1 else SPARE)
    value = min(most / slots, most - moved)
    return value if value >= MIN_ORDER else 0.0


class AiService(SimService):
    TEXTS, HOW = rules.CHECKS, "ia"
    SLOTS = 8  # operaciones a la vez

    def __init__(self, sessions, market, alerts, currency: str, sight: Sight) -> None:
        super().__init__(sessions, market, alerts, currency)
        self._sight = sight

    async def symbols(self) -> list[str]:
        return await self._sight.symbols() if await self.active() else []

    # ---- lo que se ve ---------------------------------------------------------------------
    async def view(self, user_id: int) -> dict:
        out = await super().view(user_id)
        held = {t["symbol"]: t["side"] for t in out["open"]}
        now = self._sight.current()
        return out | {
            "kind": "ai", "slots": self.SLOTS, "checked_at": self._sight.at or None,
            "sees": [self._reading(s, now[s], held.get(s, 0), len(held)) for s in sorted(now, key=lambda s: self._rank(now[s], s in held))],
            "tested": {"accounts": EVIDENCE["accounts"], "levels": [{"leverage": x, **EVIDENCE["tests"][f"x{x}, {self.SLOTS}"]} for x in self.LEVELS]},
        }  # fmt: skip

    @staticmethod
    def _rank(n: Now, held: bool) -> tuple:
        return not held, not n.ready, not n.good, -n.hours, -(n.expected if math.isfinite(n.expected) else -1)

    def _reading(self, symbol: str, n: Now, held: int, used: int) -> dict:
        side = held or n.side
        checks = n.snap.checks(side)
        if held:
            text = f"Tiene una operación {WORDS[held]}. {'El movimiento sigue.' if len(checks) > rules.LEAVE else f'El movimiento parece acabado: la cierra si sigue así {HOLD} horas.'}"
        elif not math.isfinite(n.expected):
            text = "No hay un movimiento claro en ninguna dirección."
        elif not n.good:
            text = f"Se mueve {WORDS[side]}, pero la IA no espera ganar en ocasiones así."
        elif n.ready:
            text = f"Vale la pena. {'Ya tiene todas sus operaciones ocupadas.' if used >= self.SLOTS else 'Entra en cuanto pueda.'}"
        else:
            text = f"Puede valer la pena. Espera a que aguante {HOLD} horas seguidas y lleva {n.hours}."
        return {
            "symbol": symbol, "name": label(symbol), "side": side, "held": bool(held), "price": n.snap.price, "count": len(checks), "of": len(rules.CHECKS), "good": n.ready,
            "expected_pct": n.expected * 100 if math.isfinite(n.expected) and side == n.side else None, "checks": [self.TEXTS[k][0 if side > 0 else 1] for k in checks], "text": text,
        }  # fmt: skip

    def _headline(self, c: SimBot, m: dict) -> str:
        now, n = self._sight.current(), len(m["open"])
        if not c.enabled:
            return "Está apagado. Al encenderlo, la IA busca ocasiones en 12 criptomonedas, tanto si suben como si bajan."
        if not now:
            return "Está cargando los precios de los últimos meses. Tarda un par de minutos."
        waiting = sum(x.good and not x.ready and s not in {t["symbol"] for t in m["open"]} for s, x in now.items())
        text = f"Tiene {plural(n, 'operación abierta', 'operaciones abiertas')} de {self.SLOTS} posibles." if n else "Ahora no tiene nada abierto: la IA no espera ganar con ninguna."
        if not n and waiting:
            text = "Ahora no tiene nada abierto."
        return text + (f" Hay {plural(waiting, 'ocasión que puede valer', 'ocasiones que pueden valer')} la pena, y espera a que aguante{'n' if waiting > 1 else ''} {HOLD} horas." if waiting else "")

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
            if self._due(user_id, self._sign(trades, tuple((s, n.ready, n.side, n.over[1], n.over[-1]) for s, n in now.items()))):
                async with self._locks[user_id]:
                    await self._decide(user_id, now)

    async def _decide(self, user_id: int, now: dict[str, Now]) -> None:
        c, trades = await self._load(user_id)
        news: list = []
        for t in (t for t in trades if t.status == "open" and t.symbol in now and now[t.symbol].over[t.side]):
            try:
                pnl = await self._sell(t, "signal")
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                continue
            news.append(("sell", t.symbol, f"Cierra {t.symbol}, {WORDS[t.side]}, porque el movimiento lleva {HOLD} horas acabado. {self._result(pnl)}"))
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, user_id)
        if self._off(c, risk) is None and not c.state.get("reached"):
            for symbol in sorted((s for s, n in now.items() if n.ready), key=lambda s: -now[s].expected):
                try:
                    if text := await self._enter(c, symbol, now[symbol]):
                        news.append(("buy", symbol, text))
                except DartanError as exc:
                    log.warning("enter_failed", bot=self.ID, symbol=symbol, error=exc.message)
        if news:
            self._acted[user_id] = ((), self._market._clock() - PASS)  # ha cambiado algo: lo vuelve a mirar en el siguiente segundo
            state = json.loads(json.dumps(c.state))
            _tell(state, news)
            await self._save(user_id, state)
            await self._send(user_id, news)

    async def _enter(self, c: SimBot, symbol: str, n: Now) -> str:
        """Explicación de lo que abre, o vacío si no puede."""
        trades = await self._all(c)
        opened, m, key = [t for t in trades if t.status == "open"], self._money(c, trades), f"{symbol.replace('/', '-')}-{c.run}-{int(self._market._clock()) // 3600}"
        if len(opened) >= self.SLOTS or any(t.symbol == symbol for t in opened) or any(t.key == key for t in trades) or not m["fresh"]:
            return ""  # como mucho una vez por hora en la misma, igual que en las pruebas
        value = size(m["equity"], m["moved"], c.leverage, self.SLOTS)
        if not value:
            return ""
        side, far = n.side, rules.stop_distance(n.snap.move)
        book = await self._market.order_book(symbol)
        qty = _dec(value / float((book.asks if side > 0 else book.bids)[0][0]))
        fill = simulate_fill(book, "buy" if side > 0 else "sell", qty, FEE_PCT, SLIPPAGE_BPS)
        price = float(fill.price)
        moved, stop = price * float(qty), price * (1 - side * far)
        checks = n.snap.checks(side)
        puts = f", poniendo {_n(moved / c.leverage)} (x{c.leverage})" if c.leverage > 1 else ""
        text = (
            f"Abre {symbol} {WORDS[side]} con {_n(moved)} {self._currency}{puts}: gana si {'sube' if side > 0 else 'baja'}. En ocasiones parecidas, la IA calcula una ganancia media del "
            f"{_pct(n.expected * 100, 1 if n.expected >= 0.001 else 2)} después de costes, y esta ya aguanta {HOLD} horas. Cumple {len(checks)} de {len(rules.CHECKS)} condiciones. "
            f"Cierra si {'baja' if side > 0 else 'sube'} hasta {price_text(stop)}, y entonces perdería unos {_n(moved * (far + 2 * FEE_PCT / 100))} {self._currency}."
        )
        context, clock = await self._context(symbol), self._market._clock()
        async with self._sessions() as db:
            db.add(
                self.Trade(
                    user_id=c.user_id, run=c.run, key=key, symbol=symbol, provider=book.provider, leverage=c.leverage, side=side, qty=qty, entry_price=fill.price,
                    stop_loss=_dec(stop), fees=fill.fee, funding=D(0), funded_at=int(clock), why=text, opened_at=datetime.fromtimestamp(clock, UTC),
                    seen={"how": self.HOW, "checks": checks, "move": n.snap.move, "momentum": n.snap.momentum, "close": n.snap.price, "expected": n.expected, "context": context},
                )
            )  # fmt: skip
            await db.commit()
        if not self._market.cached_quote(symbol, book.provider):
            await self._market.refresh_quotes([symbol])
        return text


class PlainService(AiService):
    Bot, Trade, ID, NAME = PlainBot, PlainTrade, "plain", "Bot sin apalancar"
    SLOTS = 5


class LeverageService(AiService):
    Bot, Trade, ID, NAME = LeverageBot, LeverageTrade, "leverage", "Bot apalancado"
    LEVELS = (2, 3, 5)


class PracticeService(AiService):
    Bot, Trade, ID, NAME = PracticeBot, PracticeTrade, "practice", "Bot de prácticas"


