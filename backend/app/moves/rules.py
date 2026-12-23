"""Qué es una subida o una bajada fuerte. Funciones puras: las usan igual la aplicación y el estudio.

Trabaja con velas de 1 hora ya cerradas. Los valores se fijaron antes de medir y no se han optimizado.
Ver docs/MOVIMIENTOS.md.
"""

import numpy as np
import pandas as pd

SPAN = 24  # horas que dura el movimiento que se mide
USUAL = 25 * 24  # horas anteriores que dicen qué es normal en esa moneda
STRONG, HUGE = 3.0, 6.0  # veces lo normal
MIN_PCT = 5.0  # en monedas muy tranquilas, tres veces lo normal sigue siendo poco
BUSY = 2.0  # veces el volumen normal
NEED = USUAL + 2 * SPAN  # velas para la primera lectura


def hours(df: pd.DataFrame) -> pd.DataFrame:
    """Una fila por hora. Las horas sin operaciones no traen vela: conservan el precio anterior, con volumen cero."""
    grid = np.arange(int(df["time"].iloc[0]), int(df["time"].iloc[-1]) + 1, 3600)
    out = df[["time", "close", "volume"]].set_index("time").reindex(grid).rename_axis("time").reset_index()
    out["close"], out["volume"] = out["close"].ffill(), out["volume"].fillna(0.0)
    return out


def table(df: pd.DataFrame) -> pd.DataFrame:
    """Lectura de cada hora: cambio en 24 horas y cuántas veces supera lo normal. Solo mira hacia atrás."""
    log_c = np.log(df["close"])
    move = log_c.diff(SPAN)
    traded = df["volume"].rolling(SPAN).sum()
    # Lo normal se mide hasta 24 horas antes: el propio movimiento no puede inflarlo.
    usual = move.abs().rolling(USUAL).median().shift(SPAN)
    usual_volume = traded.rolling(USUAL).median().shift(SPAN)
    return pd.DataFrame(
        {
            "time": df["time"],
            "close": df["close"],
            "change": np.exp(move) - 1,
            "usual": np.exp(usual) - 1,
            "times": move.abs() / usual.where(usual > 0),
            "volume": traded / usual_volume.where(usual_volume > 0),
        }
    )


def starts(t: pd.DataFrame) -> np.ndarray:
    """Velas en las que empieza un aviso: se cumple la condición y no se cumplía en las 24 horas anteriores."""
    strong = ((t["times"] >= STRONG) & (t["change"].abs() * 100 >= MIN_PCT)).to_numpy()
    out = np.zeros(len(t), dtype=bool)
    for side in (1, -1):
        hit = strong & (np.sign(t["change"].to_numpy()) == side)
        before = pd.Series(hit).shift(fill_value=False).rolling(SPAN, min_periods=1).max().to_numpy() > 0
        out |= hit & ~before
    return out
