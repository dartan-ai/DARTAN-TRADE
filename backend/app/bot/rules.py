"""Reglas del bot automático. Funciones puras: las usan igual la cuenta simulada y la medición con el histórico.

Trabaja con velas de 1 día, al alza y a la baja. Los valores se fijaron antes de medirlo y no se han optimizado.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from app.strategies.base import Table

BASES = ("BTC", "ETH", "SOL", "XRP", "BNB", "ADA", "DOGE", "LINK", "LTC", "DOT", "AVAX", "TRX")
LEADER = "BTC"
ENTER, LEAVE, LEADER_MIN = 3, 1, 2  # condiciones que hacen falta para comprar, para vender y en Bitcoin
MAX_POSITIONS = 5
ASSET_PCT, TOTAL_PCT = 25.0, 60.0  # del dinero del bot, al comprar
TRIM_PCT = 35.0  # si una crece hasta pesar más que esto, vende lo que sobra y la deja en ASSET_PCT
RISK_PCT, RISK_FLOOR = 2.0, 1.0  # del dinero del bot, por operación: al empezar y cuando ya ha doblado el presupuesto
STOP_WIDTH, STOP_MAX = 2.5, 0.6  # stop a 2,5 veces el movimiento semanal previsto, con un tope
MIN_ORDER = 10.0  # por encima del mínimo de Kraken en estos activos, que ronda los 3 a 5 dólares
HORIZON = 7  # días que abarca la previsión
MOMENTUM = 28  # días para ordenar las candidatas
MIN_HISTORY = 280  # observaciones con las que aprende la previsión

CHECKS = {
    "supertrend": ("Sube con un límite detrás", "La subida reciente se mantiene.", "La subida reciente se ha roto o no existe."),
    "averages": ("Medias en orden", "El precio medio reciente está por encima del de meses atrás.", "El precio medio reciente no supera al de meses atrás."),
    "breakout": ("Ha superado su máximo", "Lo último que hizo fue superar su máximo de 20 días.", "Lo último que hizo fue perder su mínimo de 10 días, o no ha superado ningún máximo."),
    "long_mean": ("Por encima de 100 días", "Está más caro que su media de 100 días.", "Está más barato que su media de 100 días."),
}  # fmt: skip
FALLS = {
    "supertrend": ("Baja con un límite detrás", "La bajada reciente se mantiene.", "La bajada reciente se ha roto o no existe."),
    "averages": ("Medias en orden de bajada", "El precio medio reciente está por debajo del de meses atrás.", "El precio medio reciente no está por debajo del de meses atrás."),
    "breakout": ("Ha perdido su mínimo", "Lo último que hizo fue perder su mínimo de 20 días.", "Lo último que hizo fue superar su máximo de 10 días, o no ha perdido ningún mínimo."),
    "long_mean": ("Por debajo de 100 días", "Está más barato que su media de 100 días.", "Está más caro que su media de 100 días."),
}  # fmt: skip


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


@dataclass(frozen=True)
class Reading:
    close: float
    checks: dict[str, bool]
    move: float  # previsión de la IA, como fracción
    momentum: float
    falls: dict[str, bool]

    @property
    def score(self) -> int:
        return self.count(1)

    def count(self, side: int) -> int:
        """Condiciones que cumple al alza (1) o a la baja (-1)."""
        return sum((self.checks if side > 0 else self.falls).values())

    def side(self, both: bool) -> int:
        """Hacia dónde apunta con más fuerza. Si no se apuesta a la baja, siempre al alza."""
        return -1 if both and self.count(-1) > self.count(1) else 1


def _last(checks: pd.DataFrame) -> dict[str, bool]:
    return {k: bool(v) for k, v in checks.iloc[-1].items()}


def read(df: pd.DataFrame) -> Reading | None:
    """Lectura de la última vela, o None si no hay historia suficiente."""
    if len(df) < 201:
        return None
    t = Table(df)
    move = float(forecast(t.close)[-1])
    if np.isnan(move):
        return None
    c = t.close
    return Reading(float(c.iloc[-1]), _last(conditions(t)), move, float(c.iloc[-1] / c.iloc[-1 - MOMENTUM] - 1), _last(down_conditions(t)))


def read_now(df: pd.DataFrame, closed: Reading) -> Reading:
    """Las condiciones con la vela de hoy a medias. La previsión y el impulso siguen siendo los del último cierre."""
    t = Table(df)
    return Reading(float(t.close.iloc[-1]), _last(conditions(t)), closed.move, closed.momentum, _last(down_conditions(t)))


def stop_distance(move: float) -> float:
    return min(STOP_MAX, STOP_WIDTH * move)


def risk_pct(equity: float, budget: float) -> float:
    """Cuanto más ha ganado, menos parte de su dinero arriesga. Si va perdiendo no arriesga más para recuperarse."""
    return max(RISK_FLOOR, min(RISK_PCT, RISK_PCT * budget / equity)) if equity > 0 else RISK_PCT


def excess(value: float, equity: float) -> float:
    """Parte de una operación que hay que vender, entre 0 y 1, para que no pese demasiado en el conjunto."""
    if equity <= 0 or value <= equity * TRIM_PCT / 100:
        return 0.0
    part = 1 - equity * ASSET_PCT / 100 / value
    return part if value * part >= MIN_ORDER else 0.0


def order_value(equity: float, budget: float, invested: float, distance: float, fee_pct: float) -> tuple[float, str | None]:
    """Importe de una compra y, si es cero, el motivo."""
    fee = fee_pct / 100
    risk = distance + fee + (1 - distance) * fee
    room = min(equity * TOTAL_PCT / 100 - invested, (equity - invested) / (1 + fee))
    value = min(equity * risk_pct(equity, budget) / 100 / risk, equity * ASSET_PCT / 100, room)
    if value >= MIN_ORDER:
        return value, None
    return 0.0, "ya tiene invertido el máximo permitido" if room < MIN_ORDER else "el importe quedaría por debajo del mínimo de compra"
