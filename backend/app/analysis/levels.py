"""Soportes y resistencias a partir de pivotes confirmados."""

import numpy as np
import pandas as pd


def pivots(df: pd.DataFrame, span: int = 5) -> tuple[list[int], list[int]]:
    """Índices de máximos y mínimos locales.

    Un pivote necesita `span` velas posteriores para confirmarse, así que las últimas
    `span` velas nunca lo son. Eso evita usar información que aún no existía.
    """
    h, low = df["high"].to_numpy(), df["low"].to_numpy()
    if len(df) <= 2 * span:
        return [], []
    top = np.lib.stride_tricks.sliding_window_view(h, 2 * span + 1).max(axis=1)
    bottom = np.lib.stride_tricks.sliding_window_view(low, 2 * span + 1).min(axis=1)
    mid = slice(span, len(df) - span)
    before = slice(span - 1, len(df) - span - 1)
    highs = np.flatnonzero((h[mid] == top) & (h[mid] > h[before])) + span
    lows = np.flatnonzero((low[mid] == bottom) & (low[mid] < low[before])) + span
    return highs.tolist(), lows.tolist()


def levels(df: pd.DataFrame, atr: float, span: int = 5, lookback: int = 300) -> list[dict]:
    """Agrupa pivotes a menos de 0,5 ATR. `touches` cuenta los pivotes de cada zona."""
    if not np.isfinite(atr) or atr <= 0:
        return []
    data = df.tail(lookback).reset_index(drop=True)
    hi, lo = pivots(data, span)
    high, low, time = (data[c].to_numpy() for c in ("high", "low", "time"))
    points = sorted([(float(high[i]), i) for i in hi] + [(float(low[i]), i) for i in lo])
    zones: list[dict] = []  # suma, número y último índice de cada grupo
    for price, i in points:
        z = zones[-1] if zones else None
        if z and price - z["sum"] / z["n"] <= 0.5 * atr:
            z["sum"], z["n"], z["last"] = z["sum"] + price, z["n"] + 1, max(z["last"], i)
        else:
            zones.append({"sum": price, "n": 1, "last": i})
    return [{"price": z["sum"] / z["n"], "touches": z["n"], "last_time": int(time[z["last"]])} for z in zones]


def split_levels(all_levels: list[dict], price: float, n: int = 3) -> tuple[list[dict], list[dict]]:
    """(soportes, resistencias) más cercanos al precio, de más próximo a más lejano."""
    below = sorted((z for z in all_levels if z["price"] < price), key=lambda z: -z["price"])
    above = sorted((z for z in all_levels if z["price"] >= price), key=lambda z: z["price"])
    return below[:n], above[:n]
