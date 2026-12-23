"""Soportes y resistencias a partir de pivotes confirmados."""

import numpy as np
import pandas as pd


def pivots(df: pd.DataFrame, span: int = 5) -> tuple[list[int], list[int]]:
    """Índices de máximos y mínimos locales.

    Un pivote necesita `span` velas posteriores para confirmarse, así que las últimas
    `span` velas nunca lo son. Eso evita usar información que aún no existía.
    """
    h, low = df["high"].to_numpy(), df["low"].to_numpy()
    highs, lows = [], []
    for i in range(span, len(df) - span):
        if h[i] == h[i - span : i + span + 1].max() and h[i] > h[i - 1]:
            highs.append(i)
        if low[i] == low[i - span : i + span + 1].min() and low[i] < low[i - 1]:
            lows.append(i)
    return highs, lows


def levels(df: pd.DataFrame, atr: float, span: int = 5, lookback: int = 300) -> list[dict]:
    """Agrupa pivotes a menos de 0,5 ATR. `touches` cuenta los pivotes de cada zona."""
    if not np.isfinite(atr) or atr <= 0:
        return []
    data = df.tail(lookback).reset_index(drop=True)
    hi, lo = pivots(data, span)
    points = sorted([(float(data["high"][i]), i) for i in hi] + [(float(data["low"][i]), i) for i in lo])
    zones: list[list[tuple[float, int]]] = []
    for p in points:
        if zones and p[0] - np.mean([x[0] for x in zones[-1]]) <= 0.5 * atr:
            zones[-1].append(p)
        else:
            zones.append([p])
    return [
        {
            "price": float(np.mean([x[0] for x in z])),
            "touches": len(z),
            "last_time": int(data["time"][max(x[1] for x in z)]),
        }
        for z in zones
    ]


def split_levels(all_levels: list[dict], price: float, n: int = 3) -> tuple[list[dict], list[dict]]:
    """(soportes, resistencias) más cercanos al precio, de más próximo a más lejano."""
    below = sorted((z for z in all_levels if z["price"] < price), key=lambda z: -z["price"])
    above = sorted((z for z in all_levels if z["price"] >= price), key=lambda z: z["price"])
    return below[:n], above[:n]
