"""Las condiciones que mira la IA y su previsión de movimiento. Funciones puras: las usan igual los bots y las pruebas."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from app.strategies.base import Table

BASES = ("BTC", "ETH", "SOL", "XRP", "BNB", "ADA", "DOGE", "LINK", "LTC", "DOT", "AVAX", "TRX")
LEADER = "BTC"
LEAVE, LEADER_MIN = 1, 2  # con estas condiciones o menos se ha acabado el movimiento, y las que pedían las reglas de antes a Bitcoin
STOP_WIDTH, STOP_MAX = 2.5, 0.6  # límite de pérdida a 2,5 veces el movimiento semanal previsto, con un tope
HORIZON = 7  # velas que abarca la previsión
MOMENTUM = 28  # velas del impulso
MIN_HISTORY = 280  # observaciones con las que aprende la previsión

# condición: (al alza, a la baja)
CHECKS = {
    "supertrend": ("Sube con un límite detrás.", "Baja con un límite detrás."),
    "averages": ("Su precio medio reciente supera al de antes.", "Su precio medio reciente está por debajo del de antes."),
    "breakout": ("Lo último que hizo fue superar su máximo de las últimas 20 velas.", "Lo último que hizo fue perder su mínimo de las últimas 20 velas."),
    "long_mean": ("Está más cara que su media de 100 velas.", "Está más barata que su media de 100 velas."),
}


def conditions(t: Table) -> pd.DataFrame:
    """Las cuatro condiciones de subida, vela a vela. Durante el calentamiento son falsas."""
    c, base = t.close, t.ema(200)
    crossed = pd.Series(np.nan, index=c.index)
    crossed[c > t.highest(20)] = 1.0
    crossed[c < t.lowest(10)] = 0.0
    out = pd.DataFrame(
        {
            "supertrend": (t.supertrend(3) == 1) & (c > base),
            "averages": (t.ema(21) > t.ema(50)) & (c > base),
            "breakout": crossed.ffill() == 1,
            "long_mean": c > t.sma(100),
        }
    )
    return out & np.repeat(base.notna().to_numpy()[:, None], len(CHECKS), axis=1)


def down_conditions(t: Table) -> pd.DataFrame:
    """Las mismas cuatro, al revés: indican que el precio está cayendo."""
    c, base = t.close, t.ema(200)
    crossed = pd.Series(np.nan, index=c.index)
    crossed[c < t.lowest(20)] = 1.0
    crossed[c > t.highest(10)] = 0.0
    out = pd.DataFrame(
        {
            "supertrend": (t.supertrend(3) == 0) & (c < base),
            "averages": (t.ema(21) < t.ema(50)) & (c < base),
            "breakout": crossed.ffill() == 1,
            "long_mean": c < t.sma(100),
        }
    )
    return out & np.repeat(base.notna().to_numpy()[:, None], len(CHECKS), axis=1)


def _sizes(close: pd.Series) -> np.ndarray:
    """Logaritmo del movimiento de 1, 5 y 20 semanas, llevado a la escala de una semana."""
    r2 = np.log(close).diff() ** 2
    return np.column_stack([np.log(np.maximum(np.sqrt(r2.rolling(k * HORIZON).sum() / k), 1e-6)) for k in (1, 5, 20)])


def forecast(close: pd.Series, every: int | None = None) -> np.ndarray:
    """Movimiento previsto para los próximos 7 días, como fracción del precio.

    Es el modelo HAR de Análisis con IA. Aprende solo de semanas ya terminadas. Sin `every` calcula únicamente la
    última vela; con él, todas, y vuelve a aprender cada `every` velas.
    """
    x = _sizes(close)
    y = np.full(len(x), np.nan)
    y[:-HORIZON] = x[HORIZON:, 0]
    known = np.flatnonzero(~np.isnan(x).any(axis=1))
    out, model = np.full(len(x), np.nan), None
    for i in known if every else known[-1:]:
        if model is None or i % (every or 1) == 0:
            train = known[known <= i - HORIZON]
            if len(train) >= MIN_HISTORY:
                model = LinearRegression().fit(x[train], y[train])
        if model is not None:
            out[i] = np.exp(model.intercept_ + x[i] @ model.coef_)
    return out


def stop_distance(move: float) -> float:
    return min(STOP_MAX, STOP_WIDTH * move)
