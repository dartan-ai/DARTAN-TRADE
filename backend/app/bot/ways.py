"""Las reglas de entrada que usaba «objetivo grande» y las velas con las que se mide la IA frente a ellas.

Ningún bot opera ya así. Se conservan porque la medición compara a la IA con la forma que estaba puesta al empezarla.
"""

from dataclasses import dataclass

import numpy as np

from app.analysis.indicators import frame
from app.bot import rules
from app.strategies.base import Table

BAR = 4 * 3600
SIZE = 541  # velas que mira la medición: 90 días
FEE, SLIP, STOP_SLIP = 0.0005, 0.00075, 0.0015  # por lado; el límite de pérdida se ejecuta peor
FUNDING_BAR = 0.0003 / 6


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
    """`series`: velas cerradas por moneda. La rejilla acaba en `end`."""
    size = SIZE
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
