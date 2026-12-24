"""La IA a prueba: apunta qué espera de cada ocasión antes de saber cómo acaba, y se compara con la forma de entrar actual.

No abre nada ni cambia cómo opera ningún bot. El modelo está congelado y las reglas de la prueba, con las predicciones
que hacen falta para sacar una conclusión, se escribieron antes de empezar en docs/BOT-IA-A-PRUEBA.md.
"""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import rules, ways
from app.bot.goal import GoalService
from app.core.clock import utcnow
from app.db.models import Forecast, GoalBot
from app.db.session import upsert_ignore
from app.market.service import MarketService

NEEDED = 1800  # primeras predicciones terminadas con las que se decide
CLIP = 0.3  # tope de cada resultado, para que uno solo no decida
LEAST = 2  # condiciones desde las que hay ocasión
WEEK, BARS_DAY = 7 * 86400, 86400 // ways.BAR
RETRY, SETTLE = 600, 5  # segundos entre intentos y margen para que se publique la vela
COSTS = 2 * ways.FEE
MODEL = json.loads((Path(__file__).parent / "forecast.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Chance:
    coin: int
    side: int
    checks: int
    seen: list[float]
    stop: float  # distancia al límite de pérdida
    expected: float


def predict(x: list[float]) -> float:
    """Suma de los árboles del modelo congelado."""
    total = MODEL["base"]
    for t in MODEL["trees"]:
        i = 0
        while (f := t["f"][i]) >= 0:
            i = t["l"][i] if x[f] <= t["t"][i] else t["r"][i]
        total += t["v"][i]
    return total


def chances(b: ways.Bars, k: int) -> list[Chance]:
    """Lo que acaba de pasar a cumplir más condiciones al cerrar la vela `k`. Solo mira hasta esa vela."""
    out, lead = [], b.leader
    for j in range(b.close.shape[1]):
        for side in (1, -1):
            own, other = (b.up, b.down) if side > 0 else (b.down, b.up)
            now, before = own[k, j], own[k - 1, j]
            if not now >= LEAST or (before == before and now <= before):
                continue

            def ret(bars: int, coin: int, side: int = side) -> float:
                return float(side * (b.close[k, coin] / b.close[k - bars, coin] - 1))

            seen = [
                side, now, other[k, j], side * b.momentum[k, j], b.move[k, j], own[k, lead], other[k, lead], side * b.momentum[k, lead], b.move[k, lead],
                ret(BARS_DAY, j), ret(7 * BARS_DAY, j), ret(BARS_DAY, lead),
            ]  # fmt: skip
            seen = [float(v) for v in seen]
            if np.isfinite(seen).all():
                out.append(Chance(j, side, int(now), seen, rules.stop_distance(seen[4]), predict(seen)))
    return out


def outcome(b: ways.Bars, first: int, j: int, side: int, far: float) -> tuple[float, float, int, str] | None:
    """(entrada, salida, vela de salida, motivo) de la operación que empieza en la vela `first`, o None si sigue abierta."""
    own = b.up if side > 0 else b.down
    entry = float(b.open[first, j]) * (1 + side * ways.SLIP)
    stop = entry * (1 - side * far)
    for x in range(first, len(b.open)):
        now = float(b.open[x, j])
        if now != now:
            continue
        if x > first and own[x - 1, j] <= rules.LEAVE:
            return entry, now * (1 - side * ways.SLIP), x, "signal"
        if (b.low[x, j] <= stop) if side > 0 else (b.high[x, j] >= stop):
            price = min(now, stop) if side > 0 else max(now, stop)
            return entry, price * (1 - side * ways.STOP_SLIP), x, "stop_loss"
    return None


def net(entry: float, out: float, side: int, bars: int) -> float:
    """Lo ganado sin apalancar, en tanto por uno, después de comisiones, deslizamiento e intereses."""
    return side * (out / entry - 1) - COSTS - (ways.FUNDING_BAR * bars if side > 0 else 0)


def compare(rows: list[tuple[int, float, bool, bool]]) -> dict:
    """`rows`: (cuándo, resultado, la IA entraría, la forma actual entraría). El error se mide por semanas: las monedas se mueven juntas."""
    week = np.array([r[0] // WEEK for r in rows])
    y = np.clip(np.array([r[1] for r in rows], float), -CLIP, CLIP)
    out, parts = {}, []
    for name, at in (("ai", 2), ("way", 3)):
        took = np.array([r[at] for r in rows], bool)
        n = int(took.sum())
        mean = float(y[took].mean()) if n else 0.0
        out[name] = {"trades": n, "wins": int((y[took] > 0).sum()), "mean_pct": mean * 100}
        parts.append((took, mean, n))
    if not all(n for _, _, n in parts):
        return out | {"diff_pct": None, "error_pct": None}
    spread = sum(sign * took * (y - mean) / n for sign, (took, mean, n) in zip((1, -1), parts, strict=True))
    error = float(np.sqrt(sum(spread[week == w].sum() ** 2 for w in np.unique(week))))
    return out | {"diff_pct": out["ai"]["mean_pct"] - out["way"]["mean_pct"], "error_pct": error * 100}


class ForecastService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], market: MarketService, goal: GoalService) -> None:
        self._sessions, self._market, self._goal = sessions, market, goal
        self._done, self._tried = 0, 0.0

    async def prepare(self) -> None:
        """Al cerrar cada vela de 4 horas apunta lo nuevo y resuelve lo que haya acabado."""
        clock = self._market._clock()
        end = int(clock) // ways.BAR * ways.BAR
        if self._market.simulated or end == self._done or clock - self._tried < RETRY or clock - end < SETTLE:
            return
        self._tried = clock
        if (b := await self._goal._bars(end)) is None:
            return
        if await self.step(b, end):
            self._done = end

    async def step(self, b: ways.Bars, end: int) -> bool:
        size, symbols = len(b.open), b.symbols
        start = end - size * ways.BAR
        if np.isnan(b.close[-1, b.leader]):
            return False  # la última vela todavía no está publicada
        async with self._sessions() as db:
            born, last = (await db.execute(select(func.min(Forecast.bar), func.max(Forecast.bar)))).one()
            way = ways.WAYS[(await db.scalar(select(GoalBot.state).order_by(GoalBot.enabled.desc(), GoalBot.user_id).limit(1)) or {}).get("way", 0)]
            # la primera vez solo mira la vela que acaba de cerrar: la prueba empieza ahora
            # después repasa también el último día, por si a alguna moneda le faltaba una vela
            first = size - 1 if last is None else max(7 * BARS_DAY, (born - start) // ways.BAR, (last - start) // ways.BAR - BARS_DAY)
            found = await asyncio.to_thread(lambda: [(k, c) for k in range(first, size) for c in chances(b, k)])
            rows = []
            for k, c in found:
                own, other = c.seen[1], c.seen[2]
                up, down = (own, other) if c.side > 0 else (other, own)
                top = (b.up[k, b.leader], b.down[k, b.leader])
                before = (b.up if c.side > 0 else b.down)[k - 1, c.coin]
                bar = start + (k + 1) * ways.BAR
                rows.append({
                    "bar": bar, "symbol": symbols[c.coin], "side": c.side, "checks": c.checks, "seen": c.seen, "stop": c.stop, "expected": c.expected,
                    "way": way.side(int(up), int(down), top) == c.side and not before >= way.enter, "late": self._market._clock() - bar > 3600,
                    "status": "open", "created_at": utcnow(),
                })  # fmt: skip
            if rows:
                await db.execute(upsert_ignore(db, Forecast, rows))
            for f in (await db.scalars(select(Forecast).where(Forecast.status == "open"))).all():
                at = (f.bar - start) // ways.BAR
                if at >= size or f.symbol not in symbols:
                    continue
                j = symbols.index(f.symbol)
                if at < 0 or np.isnan(b.open[at, j]):
                    f.status = "lost"  # falta el precio con el que habría entrado
                elif end_ := outcome(b, at, j, f.side, f.stop):
                    f.entry, f.exit, x, f.reason = end_
                    f.result, f.status, f.closed_bar = net(f.entry, f.exit, f.side, x - at), "closed", start + x * ways.BAR
            await db.commit()
        return True

    async def view(self) -> dict:
        async with self._sessions() as db:
            rows = list((await db.scalars(select(Forecast).where(Forecast.status != "lost").order_by(Forecast.bar, Forecast.id))).all())
        test = rows[:NEEDED]
        closed = [f for f in test if f.status == "closed"]
        out = compare([(f.bar, f.result, f.expected > 0, f.way) for f in closed]) if closed else {"ai": None, "way": None, "diff_pct": None, "error_pct": None}
        over = len(closed) == NEEDED
        passed = bool(over and out["diff_pct"] is not None and out["ai"]["mean_pct"] > 0 and out["diff_pct"] > 2 * out["error_pct"])
        return out | {
            "needed": NEEDED, "closed": len(closed), "open": len(rows) - sum(f.status == "closed" for f in rows), "since": rows[0].bar if rows else None,
            "over": over, "passed": passed, "headline": self._headline(len(closed), passed),
            "recent": [
                {
                    "id": f.id, "symbol": f.symbol, "side": f.side, "at": f.bar, "expected_pct": f.expected * 100, "ai": f.expected > 0, "way": f.way, "late": f.late,
                    "result_pct": f.result * 100 if f.status == "closed" else None,
                }
                for f in rows[::-1][:30]
            ],
        }  # fmt: skip

    @staticmethod
    def _headline(closed: int, passed: bool) -> str:
        if passed:
            return "La IA ha pasado la prueba: con precios nuevos ganó dinero y superó claramente a la forma actual."
        if closed == NEEDED:
            return "La IA no ha pasado la prueba: no ha demostrado que sea mejor que la forma actual."
        done, needed = (f"{n:,}".replace(",", ".") for n in (closed, NEEDED))
        return f"Todavía no se puede saber si acierta más. Lleva {done} de las {needed} predicciones terminadas que hacen falta, y eso es alrededor de un año."
