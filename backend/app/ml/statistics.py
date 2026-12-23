"""Resumen estadístico de los rendimientos."""

import numpy as np
import pandas as pd
from scipy import stats

from app.ml.features import returns


def study(df: pd.DataFrame, horizon: int, tf: int, first: int) -> dict:
    r = returns(df).to_numpy()[max(first, 1) :]
    close = df["close"].to_numpy(dtype=float)[first:]
    ahead = (close[horizon:] / close[:-horizon] - 1) * 100
    tail = np.quantile(ahead, 0.05)
    return {
        "annual_volatility": float(r.std(ddof=1) * np.sqrt(365 * 86400 / tf) * 100),
        "skew": float(stats.skew(r)),
        "excess_kurtosis": float(stats.kurtosis(r)),
        "autocorrelation": float(np.corrcoef(r[1:], r[:-1])[0, 1]),
        "volatility_memory": float(np.corrcoef(np.abs(r[1:]), np.abs(r[:-1]))[0, 1]),
        "max_drawdown": float((1 - close / np.maximum.accumulate(close)).max() * 100),
        "var_95": float(-tail),
        "shortfall_95": float(-ahead[ahead <= tail].mean()),
        "best": float(ahead.max()),
        "worst": float(ahead.min()),
    }
