"""Patrones de velas y lo que pasó después de cada uno, comparado con cualquier otra vela."""

import numpy as np
import pandas as pd

from app.ml.evaluation import mean_interval, spaced


def detect(df: pd.DataFrame) -> dict[str, tuple[str, str, np.ndarray]]:
    """Nombre, sesgo que se le atribuye y velas en las que se completa. Solo miran hacia atrás."""
    o, h, l, c = (df[k] for k in ("open", "high", "low", "close"))  # noqa: E741
    body, span = (c - o).abs(), h - l
    top, bottom = np.maximum(o, c), np.minimum(o, c)
    big = body > df["atr"] * 0.5
    before = c.shift(1) - c.shift(6)
    fell, rose = before < -df["atr"], before > df["atr"]
    up, down = c > o, c < o
    found = {
        "engulf_up": ("Envolvente alcista", "bullish", fell & down.shift(fill_value=False) & up & big & (c > o.shift()) & (o <= c.shift())),
        "engulf_down": ("Envolvente bajista", "bearish", rose & up.shift(fill_value=False) & down & big & (c < o.shift()) & (o >= c.shift())),
        "hammer": ("Martillo", "bullish", fell & (bottom - l > 2 * body) & (h - top < span * 0.15) & (span > df["atr"] * 0.7)),
        "star": ("Estrella fugaz", "bearish", rose & (h - top > 2 * body) & (bottom - l < span * 0.15) & (span > df["atr"] * 0.7)),
        "soldiers": ("Tres velas alcistas", "bullish", _three(up & big)),
        "crows": ("Tres velas bajistas", "bearish", _three(down & big)),
        "inside": ("Vela interior", "neutral", (h < h.shift()) & (l > l.shift()) & (span.shift() > df["atr"])),
        "doji": ("Doji", "neutral", (body < span * 0.1) & (span > df["atr"] * 0.7)),
    }
    return {k: (name, bias, hit.fillna(False).to_numpy(dtype=bool)) for k, (name, bias, hit) in found.items()}


def _three(hit: pd.Series) -> pd.Series:
    return hit & hit.shift(1, fill_value=False) & hit.shift(2, fill_value=False) & ~hit.shift(3, fill_value=False)


def study(df: pd.DataFrame, horizon: int, first: int) -> dict:
    close = df["close"].to_numpy(dtype=float)
    ahead = np.full(len(close), np.nan)
    ahead[:-horizon] = (close[horizon:] / close[:-horizon] - 1) * 100
    usable = np.zeros(len(close), dtype=bool)
    usable[first:] = ~np.isnan(ahead[first:])
    usual = float(ahead[usable].mean())
    patterns = detect(df)
    rows = []
    for key, (name, bias, hit) in patterns.items():
        moves = ahead[spaced(np.flatnonzero(hit & usable), horizon)]
        interval = mean_interval(moves - usual, len(patterns))
        level = "insufficient" if interval is None else "higher" if interval[0] > 0 else "lower" if interval[1] < 0 else "none"
        ago = np.flatnonzero(hit)
        rows.append(
            {
                "key": key, "name": name, "bias": bias, "count": len(moves), "mean": float(moves.mean()) if len(moves) else None,
                "low": interval and interval[0], "high": interval and interval[1], "level": level,
                "up_share": float((moves > 0).mean() * 100) if len(moves) else None, "ago": int(len(close) - 1 - ago[-1]) if len(ago) else None,
            }
        )  # fmt: skip
    return {"rows": rows, "usual": usual, "usual_up": float((ahead[usable] > 0).mean() * 100)}
