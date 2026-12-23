"""Señales por confluencia vela a vela, tal como las habría visto la aplicación en cada momento."""

from collections.abc import Callable

import numpy as np
import pandas as pd

from app.analysis.indicators import compute, frame
from app.analysis.trend import HIGHER, MIN_CANDLES, MarketState, assess
from app.core.clock import TF_SECONDS
from app.market.history import closed_before
from app.providers.base import Row
from app.signals.engine import evaluate

WINDOW = 720  # las mismas velas que usa el análisis en directo


def _candidates(df: pd.DataFrame) -> np.ndarray:
    """Velas donde puede haber un disparador alcista. Es un filtro amplio: decide `evaluate`."""
    prev = df.shift()
    hit = df["close"] - 0.1 * df["atr"] > prev["close"]  # condición necesaria de una ruptura
    for a, b in (("ema9", "ema21"), ("ema50", "ema200"), ("macd", "macd_signal")):
        hit |= (prev[a] <= prev[b]) & (df[a] > df[b])
    return (hit | ((prev["rsi"] <= 30) & (df["rsi"] > 30))).to_numpy()


def long_signals(
    rows: list[Row],
    timeframe: str,
    higher: dict[str, list[Row]],
    first: int,
    fee_pct: float,
    progress: Callable[[float], None] = lambda _: None,
) -> np.ndarray:
    """True en cada vela con señal alcista, desde la posición `first`."""
    tf = TF_SECONDS[timeframe]
    df = compute(frame(rows), tf)
    above = {
        k: (compute(frame(v), TF_SECONDS[k]), [int(r[0]) for r in v])
        for k, v in higher.items()
        if len(v) >= MIN_CANDLES
    }
    memo: dict[tuple[str, int], MarketState] = {}

    def state(name: str, t: int) -> MarketState | None:
        if name not in above:
            return None
        table, times = above[name]
        n = closed_before(times, TF_SECONDS[name], t)
        if n < MIN_CANDLES:
            return None
        if (name, n) not in memo:
            memo[(name, n)] = assess(table.iloc[max(0, n - WINDOW) : n])
        return memo[(name, n)]

    out = np.zeros(len(df), dtype=bool)
    todo = [i for i in np.flatnonzero(_candidates(df)) if i >= max(first, MIN_CANDLES - 1)]
    for k, i in enumerate(todo):
        if k % 50 == 0:
            progress(k / len(todo))
        t = int(rows[i][0]) + tf
        above_now = {name: state(name, t) for name in HIGHER[timeframe]}
        if any(h and h.direction == "down" for h in above_now.values()):
            continue  # `evaluate` descarta toda compra con una temporalidad superior en contra
        s = assess(df.iloc[max(0, i + 1 - WINDOW) : i + 1])
        out[i] = evaluate(s, above_now, fee_pct).direction == "long"
    return out
