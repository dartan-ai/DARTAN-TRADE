"""Variables que ven los modelos. Cada fila usa solo velas cerradas hasta ese momento."""

import numpy as np
import pandas as pd

from app.analysis.indicators import compute, frame
from app.core.clock import TF_SECONDS
from app.providers.base import Row

# Velas hacia delante sobre las que se pregunta: unas 24 horas, o una semana en 1 día.
HORIZON = {"15m": 96, "1h": 24, "4h": 6, "1d": 7}
WARMUP = 250  # EMA 200 y ventanas largas ya completas

LABELS = {
    "ret_1": "Rendimiento de la última vela",
    "ret_h": "Rendimiento del último horizonte",
    "ret_3h": "Rendimiento de los 3 últimos horizontes",
    "ret_10h": "Rendimiento de los 10 últimos horizontes",
    "vol_ratio": "Volatilidad reciente frente a la habitual",
    "rsi": "RSI",
    "macd": "Histograma MACD",
    "ema_gap": "Distancia entre EMA 21 y EMA 50",
    "price_gap": "Distancia del precio a la EMA 200",
    "band": "Posición en las bandas de Bollinger",
    "adx": "ADX",
    "di": "Diferencia entre +DI y -DI",
    "volume": "Volumen frente a su media",
    "range": "Amplitud de la vela",
    "close_pos": "Cierre dentro de la vela",
}
NAMES = tuple(LABELS)


def table(rows: list[Row], timeframe: str) -> pd.DataFrame:
    return compute(frame(rows), TF_SECONDS[timeframe])


def returns(df: pd.DataFrame) -> pd.Series:
    return np.log(df["close"]).diff()


def realized(df: pd.DataFrame, n: int) -> pd.Series:
    """Volatilidad realizada de las n últimas velas, en la escala de n velas."""
    return np.sqrt((returns(df) ** 2).rolling(n).sum())


def matrix(df: pd.DataFrame, horizon: int) -> pd.DataFrame:
    r, c, atr = returns(df), df["close"], df["atr"]
    usual = r.rolling(200).std()
    log_c = np.log(c)
    span = (df["high"] - df["low"]).replace(0, np.nan)
    out = pd.DataFrame(
        {
            "ret_1": r / usual,
            "ret_h": log_c.diff(horizon) / (usual * np.sqrt(horizon)),
            "ret_3h": log_c.diff(3 * horizon) / (usual * np.sqrt(3 * horizon)),
            "ret_10h": log_c.diff(10 * horizon) / (usual * np.sqrt(10 * horizon)),
            "vol_ratio": np.log(r.rolling(20).std() / usual),
            "rsi": (df["rsi"] - 50) / 25,
            "macd": df["macd_hist"] / atr,
            "ema_gap": (df["ema21"] - df["ema50"]) / atr,
            "price_gap": (c - df["ema200"]) / atr / 5,
            "band": (c - df["bb_mid"]) / (df["bb_upper"] - df["bb_mid"]),
            "adx": df["adx"] / 25 - 1,
            "di": (df["plus_di"] - df["minus_di"]) / 25,
            "volume": np.log(df["volume"] / df["volume"].rolling(50).mean()),
            "range": np.log(span / atr),
            "close_pos": ((c - df["low"]) / span).fillna(0.5) - 0.5,
        }
    )[list(NAMES)]
    # Una vela sin recorrido o sin volumen daría infinitos: se acota a un valor extremo pero finito.
    return out.replace([np.inf, -np.inf], np.nan).clip(-8, 8).fillna(0.0).where(usual.notna() & df["ema200"].notna())
