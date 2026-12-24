"""Cómo aprende el bot «objetivo grande» cuándo entrar: repasa el pasado reciente con 18 formas de entrar.

Funciones puras. Cada forma opera sobre las mismas velas de 4 horas y con los mismos costes. Una forma nueva solo
sustituye a la suya si gana en 60 días y vuelve a ganar en los 30 siguientes, que no se usaron para elegirla, y con
operaciones suficientes en los dos.
"""

from dataclasses import dataclass

import numpy as np

from app.analysis.indicators import frame
from app.bot import rules
from app.strategies.base import Table

BAR = 4 * 3600
LEVERAGE, POSITIONS = 5, 3  # mueve 5 veces lo que tiene, repartido en tres operaciones
FIRST, LAST = 360, 180  # velas: 60 días para elegir y 30 para confirmar
LEAST = (10, 5)  # operaciones que necesita una forma en cada tramo para sustituir a la suya
FEE, SLIP, STOP_SLIP = 0.0005, 0.00075, 0.0015  # por lado; el límite de pérdida se ejecuta peor
FUNDING_BAR, MAINTENANCE = 0.0003 / 6, 0.05


@dataclass(frozen=True)
class Way:
    enter: int  # condiciones que pide
    up: bool
    down: bool
    lead: bool  # pide que Bitcoin vaya en la misma dirección

    @property
    def text(self) -> str:
        sides = "al alza y a la baja" if self.up and self.down else "solo al alza" if self.up else "solo a la baja"
        return f"{self.enter} de 4 condiciones, {sides}, {'si Bitcoin acompaña' if self.lead else 'sin mirar a Bitcoin'}"

    def side(self, up: int, down: int, top: tuple[int, int] | list[int] | None) -> int:
        """1 al alza, -1 a la baja y 0 si no entra. `top` son las condiciones de Bitcoin en cada dirección."""
        u = up if self.up and (not self.lead or (top is not None and top[0] >= rules.LEADER_MIN)) else 0
        d = down if self.down and (not self.lead or (top is not None and top[1] >= rules.LEADER_MIN)) else 0
        return 0 if max(u, d) < self.enter else 1 if u >= d else -1


WAYS = [Way(e, u, d, lead) for e in (3, 2, 4) for u, d in ((True, True), (True, False), (False, True)) for lead in (True, False)]


@dataclass(frozen=True)
class Bars:
    """Velas de 4 horas de todas las monedas en la misma rejilla (vela, moneda). NaN donde falta el dato."""

    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    up: np.ndarray
    down: np.ndarray
    move: np.ndarray
    momentum: np.ndarray
    leader: int
    symbols: tuple[str, ...] = ()


def bars(series: dict[str, list], leader: str, end: int) -> Bars:
    """`series`: velas cerradas por moneda. La rejilla acaba en `end` y cubre lo que hace falta para un repaso."""
    size = FIRST + LAST + 1
    start = end - size * BAR
    out = {k: np.full((size, len(series)), np.nan) for k in ("open", "high", "low", "close", "up", "down", "move", "momentum")}
    for j, rows in enumerate(series.values()):
        t = Table(frame(rows))
        at = (np.array([r[0] for r in rows]) - start) // BAR
        ok = (at >= 0) & (at < size)
        found = {
            **{k: np.array([r[i] for r in rows], float) for i, k in enumerate(("open", "high", "low", "close"), 1)},
            "up": rules.conditions(t).sum(axis=1).to_numpy(float), "down": rules.down_conditions(t).sum(axis=1).to_numpy(float),
            "move": rules.forecast(t.close, every=180), "momentum": (t.close / t.close.shift(rules.MOMENTUM) - 1).to_numpy(float),
        }  # fmt: skip
        for k, v in found.items():
            out[k][at[ok].astype(int), j] = v[ok]
    return Bars(**out, leader=list(series).index(leader), symbols=tuple(series))


def replay(b: Bars, way: Way, first: int, last: int) -> tuple[float, int]:
    """Por cuánto habría multiplicado su dinero, y con cuántas operaciones cerradas, desde la vela `first` hasta antes de `last`."""
    o, h, low, c, up, down, move, momentum = (x[first:last].tolist() for x in (b.open, b.high, b.low, b.close, b.up, b.down, b.move, b.momentum))
    money, done, held = 1.0, 0, {}  # moneda: [cantidad, entrada, límite, dirección, último precio]

    def equity() -> float:
        return money + sum(side * qty * (mark - entry) for qty, entry, _, side, mark in held.values())

    def close(j: int, price: float, slip: float) -> float:
        qty, entry, _, side, _ = held.pop(j)
        price *= 1 - side * slip
        return side * qty * (price - entry) - qty * price * FEE

    for i in range(1, last - first):
        now, seen_up, seen_down = o[i], up[i - 1], down[i - 1]
        for j in [j for j in held if now[j] == now[j]]:
            left = (seen_up if held[j][3] > 0 else seen_down)[j]
            if left <= rules.LEAVE:
                money += close(j, now[j], SLIP)
                done += 1
        if len(held) < POSITIONS:
            top = (seen_up[b.leader], seen_down[b.leader])
            ready = []
            for j, price in enumerate(now):
                far, push = move[i - 1][j], momentum[i - 1][j]
                if j in held or price != price or far != far or push != push:
                    continue
                if side := way.side(seen_up[j], seen_down[j], top):
                    ready.append((-(seen_up if side > 0 else seen_down)[j], -side * push, j, side))
            for _, _, j, side in sorted(ready)[: POSITIONS - len(held)]:
                if (total := equity()) <= 0:
                    break
                value, price = total * LEVERAGE / POSITIONS, now[j] * (1 + side * SLIP)
                held[j] = [value / price, price, price * (1 - side * rules.stop_distance(move[i - 1][j])), side, now[j]]
                money -= value * FEE
        if not held:
            continue
        worst, moved = money, 0.0  # lo peor de la vela, con cada límite de pérdida ya aplicado
        for j, (qty, entry, stop, side, mark) in held.items():
            if now[j] == now[j]:
                mark = max(low[i][j], min(stop, now[j])) if side > 0 else min(h[i][j], max(stop, now[j]))
            worst, moved = worst + side * qty * (mark - entry), moved + qty * mark
        if worst <= MAINTENANCE * moved:
            return 0.0, done
        for j in [j for j in held if now[j] == now[j]]:
            qty, _, stop, side, _ = held[j]
            if side > 0:
                money -= qty * now[j] * FUNDING_BAR
            if (low[i][j] <= stop) if side > 0 else (h[i][j] >= stop):
                money += close(j, min(now[j], stop) if side > 0 else max(now[j], stop), STOP_SLIP)
                done += 1
            else:
                held[j][4] = c[i][j]
    return max(0.0, equity()), done


def review(b: Bars, current: int) -> dict:
    """Prueba todas las formas en los dos tramos y dice con cuál seguir."""
    first = [replay(b, w, 0, FIRST) for w in WAYS]
    last = [replay(b, w, FIRST, FIRST + LAST) for w in WAYS]
    enough = [i == current or (a[1] >= LEAST[0] and b[1] >= LEAST[1]) for i, (a, b) in enumerate(zip(first, last, strict=True))]
    best = max((i for i in range(len(WAYS)) if enough[i]), key=lambda i: first[i][0])
    return {"best": best, "way": best if last[best][0] > last[current][0] else current, "first": [x[0] for x in first], "last": [x[0] for x in last]}
