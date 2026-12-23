"""Simulación vela a vela. Función pura: mismas velas y parámetros, mismo resultado.

Reglas contra el sesgo de anticipación:
- Una regla se evalúa al cierre de una vela y se ejecuta en la apertura de la siguiente.
- Si en una misma vela se tocan stop y objetivo, se supone que saltó antes el stop.
- El trailing stop se mueve con velas cerradas y vale desde la siguiente.
- Si el precio abre más allá del stop, se vende a la apertura, no al precio del stop.
"""

from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property

import numpy as np

from app.risk.engine import Limits, State, loss_per_unit, position_size
from app.strategies.base import Params

D = Decimal


@dataclass(frozen=True)
class Costs:
    fee_pct: float  # por lado
    slippage_bps: float  # por lado
    spread_bps: float  # diferencia completa entre compra y venta

    @property
    def side_bps(self) -> float:
        """Lo que se aleja del precio de la vela cada ejecución."""
        return self.slippage_bps + self.spread_bps / 2


@dataclass(frozen=True)
class Bars:
    time: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    atr: np.ndarray

    @cached_property
    def lists(self) -> tuple[list[float], ...]:
        """Las mismas series como listas: recorrerlas vela a vela es mucho más rápido."""
        return tuple(x.tolist() for x in (self.open, self.high, self.low, self.close, self.atr))

    def __len__(self) -> int:
        return len(self.time)


@dataclass(slots=True)
class Trade:
    entry_index: int
    exit_index: int
    entry_time: int
    exit_time: int
    entry_price: float
    exit_price: float
    qty: float
    pnl: float  # neto
    fees: float
    slippage: float
    r: float  # resultado entre riesgo inicial
    reason: str  # stop_loss | trailing_stop | take_profit | rule | end


@dataclass
class Simulation:
    trades: list[Trade]
    equity: np.ndarray  # al cierre de cada vela del tramo
    bars_in_market: int


def simulate(
    bars: Bars,
    entries: np.ndarray,
    exits: np.ndarray,
    params: Params,
    costs: Costs,
    limits: Limits,
    capital: float,
    a: int,
    b: int,
) -> Simulation:
    """Opera dentro de [a, b). La señal de la vela a-1 ya se conocía al empezar. Al final se cierra todo."""
    slip, fee = costs.side_bps / 10_000, costs.fee_pct / 100
    o, h, low, c, atr = bars.lists
    first = max(a - 1, 0)
    signals = first + np.flatnonzero(entries[first : b - 1] & ~exits[first : b - 1] & (bars.atr[first : b - 1] > 0))
    cash, trades, held = capital, [], 0
    equity = np.full(b - a, np.nan)
    flat_from, k = a, first

    while True:
        k = int(np.searchsorted(signals, k))
        if k >= len(signals):
            break
        i = int(signals[k])
        start = i + 1
        ref = o[start]
        entry = ref * (1 + slip)
        stop = entry - params["stop_atr"] * atr[i]
        target = entry + params["target_atr"] * atr[i] if params["target_atr"] else None
        trail = params["trail_atr"] * atr[i] / entry if params["trail_atr"] else 0
        qty = _size(cash, entry, stop, costs, limits) if stop > 0 else 0.0
        if qty <= 0:
            k = i + 1
            continue
        risk = qty * float(loss_per_unit(D(str(entry)), D(str(stop)), costs.fee_pct, costs.side_bps))
        equity[flat_from - a : start - a] = cash
        fee_in = qty * entry * fee
        rest = cash - qty * entry - fee_in
        peak, trailing, j = entry, False, start
        while True:
            if low[j] <= stop:
                # En la vela de entrada la apertura es la propia compra: no cuenta como hueco.
                out, reason = (
                    (min(o[j], stop) if j > start else min(ref, stop)),
                    "trailing_stop" if trailing else "stop_loss",
                )
                break
            if target is not None and h[j] >= target:
                out, reason = max(o[j], target) if j > start else target, "take_profit"
                break
            equity[j - a] = rest + qty * c[j]
            if j == b - 1:
                out, reason = c[j], "end"
                break
            if exits[j]:
                j += 1
                out, reason = o[j], "rule"
                break
            if trail:
                peak = max(peak, h[j])
                level = peak * (1 - min(trail, 0.95))
                if level > stop and c[j] > entry:
                    stop, trailing = level, level >= entry
            j += 1
        price = out * (1 - slip)
        fee_out = qty * price * fee
        before, cash = cash, rest + qty * price - fee_out
        equity[j - a] = cash
        trades.append(
            Trade(
                start, j, int(bars.time[start]), int(bars.time[j]), entry, price, qty, cash - before, fee_in + fee_out,
                qty * ((entry - ref) + (out - price)), (cash - before) / risk, reason,
            )
        )  # fmt: skip
        held += j - start + (reason != "rule")
        flat_from, k = j + 1, j  # al cierre de la vela de salida ya se puede atender otra señal
    equity[flat_from - a :] = cash
    return Simulation(trades, equity, held)


def _size(cash: float, entry: float, stop: float, costs: Costs, limits: Limits) -> float:
    """El mismo cálculo que usa Paper Trading, con una sola posición abierta."""
    eq = D(str(cash))
    if eq <= 0:
        return 0.0
    qty, _ = position_size(
        State(eq, eq, eq, eq), limits, "", D(str(entry)), D(str(stop)), costs.fee_pct, costs.side_bps
    )
    return float(qty)
