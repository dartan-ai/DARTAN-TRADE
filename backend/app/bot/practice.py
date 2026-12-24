"""Bot de prácticas: opera cada hora, al alza y a la baja, para coger experiencia con dinero ficticio.

Guarda lo que vio en cada operación y cómo acabó, y con eso ajusta cuánto apuesta en la siguiente. No está pensado
para ganar: en las pruebas, operar así perdió.
Comparte las cuentas simuladas del bot apalancado, sin apalancar. No existe ninguna vía hacia dinero real.
"""

import asyncio
import json
import math
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.analysis.indicators import frame
from app.analysis.trend import _n, price_text
from app.bot import rules
from app.bot.leverage import EVERY, FEE_PCT, SLIPPAGE_BPS, WORDS, LeverageService, _dec, _tell, log
from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import DartanError
from app.db.models import PracticeBot, PracticeTrade, RiskSettings
from app.paper.execution import simulate_fill
from app.strategies.base import Table

ASSET_PCT = 12.0  # apuestas pequeñas: caben cinco a la vez
MEMORY = 200  # últimas operaciones de las que aprende
DOUBT = 20  # operaciones con nota cero que se añaden a cada grupo, para que unas pocas no pesen de más
LEAST, MOST = 0.5, 1.5  # veces la apuesta normal
TEXTS = {
    "supertrend": ("Sube con un límite detrás.", "Baja con un límite detrás."),
    "averages": ("Su precio medio reciente supera al de antes.", "Su precio medio reciente está por debajo del de antes."),
    "breakout": ("Lo último que hizo fue superar su máximo de 20 horas.", "Lo último que hizo fue perder su mínimo de 20 horas."),
    "long_mean": ("Está más cara que su media de 100 horas.", "Está más barata que su media de 100 horas."),
}


def look(rows: list) -> dict | None:
    """Lectura de la última vela en las dos direcciones, o None si no hay historia suficiente."""
    if len(rows) < 201:
        return None
    t = Table(frame(rows))
    move = float(rules.forecast(t.close)[-1])
    if math.isnan(move):
        return None
    up, down = rules.conditions(t).iloc[-1], rules.down_conditions(t).iloc[-1]
    c = t.close
    return {
        "close": float(c.iloc[-1]), "move": move, "momentum": float(c.iloc[-1] / c.iloc[-1 - rules.MOMENTUM] - 1),
        "up": [k for k in rules.CHECKS if up[k]], "down": [k for k in rules.CHECKS if down[k]],
    }  # fmt: skip


def order_value(equity: float, budget: float, margin: float, distance: float) -> float:
    risk = equity * rules.risk_pct(equity, budget) / 100 / (distance + 2 * FEE_PCT / 100)
    value = min(risk, equity * ASSET_PCT / 100, equity * rules.TOTAL_PCT / 100 - margin)
    return value if value >= rules.MIN_ORDER else 0.0


def notes(trades: list[PracticeTrade]) -> list[tuple[int, float]]:
    """(condiciones que cumplía, lo ganado entre lo que arriesgaba) de cada operación cerrada, de más antigua a más nueva."""
    out = []
    for t in sorted((t for t in trades if t.exit_reason != "manual"), key=lambda t: t.closed_at):
        far = abs(float(t.stop_loss) / float(t.entry_price) - 1)
        out.append((len(t.seen["checks"]), float(t.pnl) / (float(t.qty) * float(t.entry_price) * (far + 2 * FEE_PCT / 100))))
    return out


def bet_size(checks: int, seen: list[tuple[int, float]]) -> float:
    """Cuántas veces la apuesta normal, según cómo acabaron las últimas operaciones que veía igual de claras."""
    marks = [mark for n, mark in seen[-MEMORY:] if n == checks]
    return min(MOST, max(LEAST, 1 + 2 * sum(marks) / (len(marks) + DOUBT)))


class PracticeService(LeverageService):
    Bot, Trade = PracticeBot, PracticeTrade
    TF = "1h"
    DAILY_LOSS = 5.0
    LEVELS, NAME, AUDIT = (1,), "Bot de prácticas", "practice"
    EVIDENCE = json.loads((Path(__file__).parent / "practice.json").read_text(encoding="utf-8"))

    async def view(self, user_id: int) -> dict:
        out = await super().view(user_id)
<<<<<<< HEAD
        every = await self._ended(user_id)
        out["next_check"] = self._next()
=======
        clock = self._market._clock()
        every = await self._ended(user_id)
        out["next_check"] = (int(clock) // HOUR + 1) * HOUR
>>>>>>> origin/main
        out["risk_pct"] = rules.risk_pct(out["equity"], out["budget"])
        memory = self._memory(every)
        out["lessons"] = lessons(every) | {
            "size": [{"checks": n, "size": bet_size(n, memory)} for n in range(rules.ENTER, len(rules.CHECKS) + 1)],
            "memory": {"own": min(MEMORY, len(notes(every))), "total": len(memory[-MEMORY:])},
            "saved": sum(float(t.pnl) * (1 - 1 / t.seen.get("size", 1)) for t in every),  # frente a apostar siempre lo normal
        }
        out["evidence"] = {k: v for k, v in self.EVIDENCE.items() if k != "school"}
        for k in ("now", "minute", "both", "levels", "liquidation_drop_pct"):
            out.pop(k)
        return out

<<<<<<< HEAD
    def _next(self) -> int:
        span = TF_SECONDS[self.TF]
        return (int(self._market._clock()) // span + 1) * span

    async def _ended(self, user_id: int) -> list[PracticeTrade]:
        async with self._sessions() as db:
            return list((await db.scalars(select(self.Trade).where(self.Trade.user_id == user_id, self.Trade.status != "open"))).all())
=======
    async def _ended(self, user_id: int) -> list[PracticeTrade]:
        async with self._sessions() as db:
            return list((await db.scalars(select(PracticeTrade).where(PracticeTrade.user_id == user_id, PracticeTrade.status != "open"))).all())
>>>>>>> origin/main

    def _memory(self, ended: list[PracticeTrade]) -> list[tuple[int, float]]:
        """Empieza con las operaciones que habría hecho en el pasado y las va cambiando por las suyas."""
        return [(n, mark) for n, mark in self.EVIDENCE["school"]] + notes(ended)

    async def _send(self, user_id: int, news: list[tuple[str, str | None, str]]) -> None:
        """Opera varias veces al día: sus operaciones van al diario y solo avisa si lo pierde todo."""
        await super()._send(user_id, [n for n in news if n[0] == "liquidated"])

    async def step(self) -> None:
        async with self._sessions() as db:
            users = list((await db.scalars(select(self.Bot.user_id))).all())
        for user_id in users:
            c, trades = await self._load(user_id)
            if not c.enabled and not any(t.status == "open" for t in trades):
                continue
            clock, span = self._market._clock(), TF_SECONDS[self.TF]
            candle, found, failed = (int(clock) // span - 1) * span, None, []
            if c.state.get("seen") != candle and clock - self._tried.get(user_id, 0) >= EVERY and clock % span >= 5:
                self._tried[user_id] = clock
                found, failed = await self._hourly(candle)  # puede tardar: fuera del candado
            async with self._locks[user_id]:
                await self._practice(user_id, candle, found, failed)

    async def _hourly(self, candle: int) -> tuple[dict[str, dict], list[str]]:
        out, failed = {}, []
        for symbol in await self._eye._symbols():
            try:
                cs = await self._market.candles(symbol, self.TF, closed_only=True)
            except DartanError:
                failed.append(symbol)
                continue
            rows = cs.closed(self._market._clock())
            if not cs.quality.usable or not rows or int(rows[-1][0]) != candle:
                failed.append(symbol)
            elif r := await asyncio.to_thread(look, rows):
                out[symbol] = r
        return out, failed

    async def _practice(self, user_id: int, candle: int, found: dict[str, dict] | None, failed: list[str]) -> None:
        c, trades = await self._load(user_id)
        before = c.state
        state, news = json.loads(json.dumps(before)), []
        self._new_day(c, trades, state, news)
        if found:
            said = await self._close_ended(trades, found, news)
            said |= await self._open_new(c, state, candle, {s: r for s, r in found.items() if s not in said}, news)
            state["readings"] = {s: self._reading(s, r, *said[s]) for s, r in found.items()}
            state["checked_at"] = utcnow().isoformat()
            moved = [t for k, _, t in news if k in ("buy", "sell")]
            waiting = "Hoy ha llegado a tu tope de pérdida y no abre más hasta mañana." if state.get("paused") else "No ha visto nada nuevo que abrir."
            state["headline"] = f"En la última hora ha hecho {len(moved)} {'cambio' if len(moved) == 1 else 'cambios'}." if moved else waiting
            if not failed:
                state["seen"] = candle
        _tell(state, news)
        if state != before:
            await self._save(user_id, state)

    async def _close_ended(self, trades: list[PracticeTrade], found: dict[str, dict], news: list) -> dict[str, tuple[str, str]]:
        said = {}
        for t in (t for t in trades if t.status == "open" and t.symbol in found):
            left = len(found[t.symbol]["up" if t.side > 0 else "down"])
            if left > rules.LEAVE:
                said[t.symbol] = ("hold", f"Mantiene su operación {WORDS[t.side]}: cumple {left} de 4 condiciones.")
                continue
            try:
                pnl = await self._sell(t, "signal")
            except DartanError as exc:
                log.error("exit_failed", trade_id=t.id, error=exc.message)
                said[t.symbol] = ("hold", "Quería cerrarla y no ha podido. Lo vuelve a intentar en la próxima revisión.")
                continue
            text = f"Cierra {t.symbol}, {WORDS[t.side]}, porque el movimiento se ha acabado: solo cumple {left} de 4 condiciones. {self._result(pnl)}"
            said[t.symbol] = ("sell", text)
            news.append(("sell", t.symbol, text))
        return said

    async def _open_new(self, c: PracticeBot, state: dict, candle: int, found: dict[str, dict], news: list) -> dict[str, tuple[str, str]]:
        async with self._sessions() as db:
            risk = await db.get(RiskSettings, c.user_id)
        said, best = {}, lambda r: max(len(r["up"]), len(r["down"]))
        for symbol in sorted(found, key=lambda s: (-best(found[s]), -abs(found[s]["momentum"]))):
            r = found[symbol]
            trades = (await self._load(c.user_id))[1]
            opened = sum(t.status == "open" for t in trades)
            side = 1 if len(r["up"]) >= len(r["down"]) else -1
            if best(r) < rules.ENTER:
                why = f"no hay un movimiento claro. Cumple {len(r['up'])} de 4 al alza y {len(r['down'])} de 4 a la baja"
            elif off := self._off(c, risk):
                why = off
            elif state.get("paused"):
                why = "hoy ya ha llegado a tu tope de pérdida"
            elif opened >= rules.MAX_POSITIONS:
                why = f"ya tiene {rules.MAX_POSITIONS} operaciones abiertas, su máximo"
            elif any(t.key == self._key(c, symbol, candle) for t in trades):
                why = "ya operó con ella en esta hora"
            else:
                try:
                    why, text = await self._enter(c, trades, symbol, r, side, candle)
                except DartanError as exc:
                    why, text = exc.message[:1].lower() + exc.message[1:], ""
                if text:
                    said[symbol] = ("buy", text)
                    news.append(("buy", symbol, text))
                    continue
            said[symbol] = ("wait", f"No abre: {why}.")
        return said

    @staticmethod
    def _off(c: PracticeBot, risk: RiskSettings | None) -> str | None:
        if not c.enabled:
            return "el bot está apagado"
        if risk and risk.kill_switch:
            return "la parada de emergencia está activada"
        return "la aplicación está en «Solo análisis»" if risk and risk.mode == "analysis" else None

    async def _enter(self, c: PracticeBot, trades: list[PracticeTrade], symbol: str, r: dict, side: int, candle: int) -> tuple[str, str]:
        m, far = self._money(c, trades), rules.stop_distance(r["move"])
        if not m["fresh"]:
            return "falta un precio reciente de lo que ya tiene", ""
        value = order_value(m["equity"], m["budget"], m["margin"], far)
        if not value:
            return "no le queda dinero libre suficiente", ""
        checks = r["up" if side > 0 else "down"]
        size = bet_size(len(checks), self._memory(await self._ended(c.user_id)))
        value = min(max(rules.MIN_ORDER, value * size), m["equity"] * rules.TOTAL_PCT / 100 - m["margin"])
        book = await self._market.order_book(symbol)
        best = float((book.asks if side > 0 else book.bids)[0][0])
        qty = _dec(value / best)
        fill = simulate_fill(book, "buy" if side > 0 else "sell", qty, FEE_PCT, SLIPPAGE_BPS)
        price = float(fill.price)
        moved, stop = price * float(qty), price * (1 - side * far)
        text = (
            f"Abre {symbol} {WORDS[side]} con {_n(moved)} {self._currency}: ganará si {'sube' if side > 0 else 'baja'}. Cumple {len(checks)} de 4 condiciones. "
            f"Cerrará si {'baja' if side > 0 else 'sube'} hasta {price_text(stop)}, y entonces perdería unos {_n(moved * (far + 2 * FEE_PCT / 100))} {self._currency}. "
            f"Por cómo le han salido las que veía igual de claras, apuesta {_n(size)} veces lo normal."
        )
        async with self._sessions() as db:
            db.add(
                PracticeTrade(
                    user_id=c.user_id, run=c.run, key=self._key(c, symbol, candle), symbol=symbol, provider=book.provider, leverage=1, qty=qty, side=side,
                    seen={"checks": checks, "move": r["move"], "momentum": r["momentum"], "close": r["close"], "size": size},
                    entry_price=fill.price, stop_loss=_dec(stop), fees=fill.fee, funding=Decimal(0), funded_at=int(self._market._clock()), why=text,
                    opened_at=datetime.fromtimestamp(self._market._clock(), UTC),
                )
            )  # fmt: skip
            await db.commit()
        if not self._market.cached_quote(symbol, book.provider):
            await self._market.refresh_quotes([symbol])
        return "", text

    @staticmethod
    def _reading(symbol: str, r: dict, action: str, text: str) -> dict:
        side = "up" if len(r["up"]) >= len(r["down"]) else "down"
        return {
            "symbol": symbol, "up": len(r["up"]), "down": len(r["down"]), "action": action, "text": text, "price": r["close"],
            "checks": [TEXTS[k][0 if side == "up" else 1] for k in r[side]],
        }  # fmt: skip


def lessons(trades: list[PracticeTrade]) -> dict:
    """Su cuaderno: cómo le ha ido según la dirección, la moneda y lo claro que lo veía. Incluye los intentos anteriores."""

    def group(items: list[PracticeTrade]) -> dict:
        pnl = [float(t.pnl) for t in items]
        return {"trades": len(items), "wins": sum(p > 0 for p in pnl), "pnl": sum(pnl), "fees": sum(float(t.fees) for t in items)}

    def split(name) -> list[dict]:
        keys = sorted({name(t) for t in trades})
        return sorted(({"name": k, **group([t for t in trades if name(t) == k])} for k in keys), key=lambda g: -g["pnl"])

    return {
        "total": group(trades), "side": split(lambda t: "Al alza" if t.side > 0 else "A la baja"),
        "clear": split(lambda t: f"{len(t.seen['checks'])} de 4 condiciones"), "coin": split(lambda t: t.symbol),
    }  # fmt: skip


