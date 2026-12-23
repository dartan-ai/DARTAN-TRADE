"""Tres formas de probar una estrategia: parámetros fijos, fuera de muestra y walk-forward."""

import itertools
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from app.backtest.engine import Bars, Costs, Simulation, Trade, simulate
from app.backtest.metrics import histogram, metrics, verdict
from app.risk.engine import Limits
from app.strategies.base import Params

METHODS = ("fixed", "oos", "walk_forward")
TRAIN_SHARE = 0.7
FOLDS = 6
MIN_TRAIN_TRADES = 10
Signals = Callable[[Params], tuple[np.ndarray, np.ndarray]]


class Cancelled(Exception):
    pass


@dataclass
class Setup:
    bars: Bars
    first: int  # las velas anteriores solo sirven para calentar los indicadores
    signals: Signals
    params: Params
    variants: list[Params]
    costs: Costs
    limits: Limits
    capital: float
    tf: int
    exposure_pct: float
    tick: Callable[[], None] = field(default=lambda: None)  # avanza el progreso o lanza Cancelled

    def run(self, params: Params, a: int, b: int, capital: float | None = None) -> Simulation:
        entries, exits = self.signals(params)
        return simulate(self.bars, entries, exits, params, self.costs, self.limits, capital or self.capital, a, b)

    def stats(self, sim: Simulation, a: int, b: int, capital: float | None = None) -> dict:
        return metrics(
            self.bars.time[a:b], sim.equity, capital or self.capital, sim.trades, sim.bars_in_market, self.tf
        )


def _score(m: dict) -> float:
    """Criterio de selección: Sharpe, y solo entre variantes con un mínimo de operaciones."""
    if m["trades"] < MIN_TRAIN_TRADES or m["sharpe"] is None:
        return -np.inf
    return m["sharpe"]


def optimise(s: Setup, a: int, b: int) -> tuple[Params, dict, bool]:
    """Mejor variante en [a, b), sus métricas y si hubo una elección real."""
    best, best_m, best_score = s.params, None, -np.inf
    for p in s.variants:
        s.tick()
        m = s.stats(s.run(p, a, b), a, b)
        if (score := _score(m)) > best_score:
            best, best_m, best_score = p, m, score
    if best_m is None:  # ninguna variante operó lo suficiente: se conservan los parámetros elegidos
        return s.params, s.stats(s.run(s.params, a, b), a, b), False
    return best, best_m, True


def benchmark(s: Setup, a: int, b: int) -> np.ndarray:
    """Comprar al principio y mantener, con la exposición máxima permitida a la estrategia y los mismos costes."""
    slip, fee = s.costs.side_bps / 10_000, s.costs.fee_pct / 100
    invested = s.capital * s.exposure_pct / 100 * 0.999 / (1 + fee)
    qty = invested / (s.bars.open[a] * (1 + slip))
    curve = s.capital - invested * (1 + fee) + qty * s.bars.close[a:b]
    curve[-1] -= qty * s.bars.close[b - 1] * (1 - (1 - slip) * (1 - fee))
    return curve


def evaluate(s: Setup, method: str, trials: int) -> dict:
    a, b = s.first, len(s.bars)
    split = a + int((b - a) * TRAIN_SHARE)
    folds: list[dict] = []
    in_sample = None
    if method == "fixed":
        s.tick()
        start, params, sim = a, s.params, s.run(s.params, a, b)
    elif method == "oos":
        start = split
        params, in_sample, _ = optimise(s, a, split)
        sim = s.run(params, split, b)
    else:
        start = split = a + (b - a) // 2  # la primera mitad es el primer entrenamiento
        train = split - a
        edges = np.linspace(split, b, FOLDS + 1).astype(int).tolist()
        capital, curves, trades, held, params = s.capital, [], [], 0, s.params
        for x, y in itertools.pairwise(edges):
            params, trained, chosen = optimise(s, x - train, x)
            part = s.run(params, x, y, capital)
            m = s.stats(part, x, y, capital)
            folds.append(
                {
                    "train_from": int(s.bars.time[x - train]), "from": int(s.bars.time[x]), "to": int(s.bars.time[y - 1]) + s.tf,
                    "params": params, "chosen": chosen, "train_sharpe": trained["sharpe"], "train_return": trained["total_return"],
                    "sharpe": m["sharpe"], "return": m["total_return"], "trades": m["trades"],
                }
            )  # fmt: skip
            curves.append(part.equity)
            trades += part.trades
            held += part.bars_in_market
            capital = float(part.equity[-1])
        sim = Simulation(trades, np.concatenate(curves), held)
        in_sample = {
            k: float(np.mean(v)) if (v := [f[f"train_{k}"] for f in folds if f[f"train_{k}"] is not None]) else None
            for k in ("sharpe", "return")
        }
        in_sample["total_return"] = in_sample.pop("return")

    hold = benchmark(s, start, b)
    return {
        "params": params,
        "from": int(s.bars.time[start]),
        "to": int(s.bars.time[b - 1]) + s.tf,
        "metrics": s.stats(sim, start, b),
        "benchmark": metrics(s.bars.time[start:b], hold, s.capital, [], b - start, s.tf),
        "in_sample": in_sample,
        "folds": folds,
        "variants": len(s.variants) if method != "fixed" else 1,
        "verdict": verdict(sim.trades, trials, method != "fixed"),
        "histogram": histogram(sim.trades),
        "curve": _curve(s.bars.time[start:b] + s.tf, sim.equity, hold),
        "trades": [_trade(t, s.tf) for t in sim.trades],
    }


def _curve(time: np.ndarray, equity: np.ndarray, hold: np.ndarray, points: int = 500) -> list[list[float]]:
    """Reduce la curva a unos cientos de puntos y conserva el peor momento de cada tramo."""
    n = len(time)
    if n <= points:
        keep = np.arange(n)
    else:
        blocks = np.array_split(np.arange(n), points // 2)
        keep = np.unique([i for bl in blocks for i in (bl[0] + int(np.argmin(equity[bl])), bl[-1])])
    return [[int(time[i]), round(float(equity[i]), 2), round(float(hold[i]), 2)] for i in keep]


def _trade(t: Trade, tf: int) -> dict:
    # Una salida por regla o al final ocurre en un límite de vela; stop y objetivo, dentro de ella.
    return {
        "entry_time": t.entry_time, "exit_time": t.exit_time + (tf if t.reason == "end" else 0), "entry": t.entry_price,
        "exit": t.exit_price, "qty": t.qty, "pnl": round(t.pnl, 4), "fees": round(t.fees, 4), "slippage": round(t.slippage, 4),
        "r": round(t.r, 4), "reason": t.reason,
    }  # fmt: skip
