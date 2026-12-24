"""Indicadores técnicos. Funciones puras: reciben velas cerradas y devuelven series alineadas.

Los primeros valores son NaN hasta completar el periodo de calentamiento; nunca se rellenan.
"""

import numpy as np
import pandas as pd

from app.providers.base import Row


def frame(rows: list[Row]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"])
    df["time"] = df["time"].astype("int64")
    return df


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def _recursive(s: pd.Series, n: int, alpha: float) -> pd.Series:
    """Media exponencial iniciada con la media simple de los n primeros valores válidos."""
    values = s.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    valid = np.flatnonzero(~np.isnan(values))
    if len(valid) >= n:
        start = valid[0]
        prev = values[start : start + n].mean()
        out[start + n - 1] = prev
        for i in range(start + n, len(values)):
            prev += alpha * (values[i] - prev)
            out[i] = prev
    return pd.Series(out, index=s.index)


def ema(s: pd.Series, n: int) -> pd.Series:
    return _recursive(s, n, 2 / (n + 1))


def wilder(s: pd.Series, n: int) -> pd.Series:
    return _recursive(s, n, 1 / n)


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain, loss = wilder(delta.clip(lower=0), n), wilder(-delta.clip(upper=0), n)
    total = gain + loss
    # Sin movimiento alguno no hay sobrecompra ni sobreventa: 50.
    return (100 * gain / total.where(total > 0)).where(total.isna() | (total > 0), 50.0)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid, sd = sma(close, n), close.rolling(n).std(ddof=0)
    return pd.DataFrame({"mid": mid, "upper": mid + k * sd, "lower": mid - k * sd, "width": 2 * k * sd / mid * 100})


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    tr.iloc[:1] = np.nan  # la primera vela no tiene cierre previo
    return tr


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return wilder(true_range(df), n)


def adx(df: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    up, down = df["high"].diff(), -df["low"].diff()
    plus = up.where((up > down) & (up > 0), 0.0).where(up.notna())
    minus = down.where((down > up) & (down > 0), 0.0).where(down.notna())
    tr = wilder(true_range(df), n)
    pdi, mdi = 100 * wilder(plus, n) / tr, 100 * wilder(minus, n) / tr
    total = pdi + mdi
    dx = (100 * (pdi - mdi).abs() / total.where(total > 0)).where(total.isna() | (total > 0), 0.0)
    return pd.DataFrame({"adx": wilder(dx, n), "plus_di": pdi, "minus_di": mdi})


def obv(df: pd.DataFrame) -> pd.Series:
    return (np.sign(df["close"].diff()).fillna(0) * df["volume"]).cumsum()


def vwap(df: pd.DataFrame, tf_seconds: int) -> pd.Series:
    """Intradía: anclado al inicio del día UTC. Desde 1 día: ventana móvil de 20 velas."""
    typical = (df["high"] + df["low"] + df["close"]) / 3
    pv = typical * df["volume"]
    if tf_seconds >= 86400:
        num, den = pv.rolling(20).sum(), df["volume"].rolling(20).sum()
    else:
        day = df["time"] // 86400
        num, den = pv.groupby(day).cumsum(), df["volume"].groupby(day).cumsum()
        if len(df) and df["time"].iloc[0] % 86400 != 0:  # primer día incompleto: no es un VWAP de sesión
            num = num.where(day != day.iloc[0])
    return num / den.where(den > 0)


def supertrend(df: pd.DataFrame, n: int = 10, k: float = 3.0) -> pd.Series:
    """True mientras la línea de Supertrend está por debajo del precio; NaN durante el calentamiento."""
    return supertrend_state(df, n, k)[0]


def supertrend_state(df: pd.DataFrame, n: int, k: float) -> tuple[pd.Series, float, float, bool]:
    """Lo mismo, con las dos bandas y la dirección de la última vela, para poder seguir desde ahí."""
    mid, width = ((df["high"] + df["low"]) / 2).to_numpy(), k * atr(df, n).to_numpy()
    close, out = df["close"].to_numpy(dtype=float), np.full(len(df), np.nan)
    low = high = np.nan
    up = True
    for i in np.flatnonzero(~np.isnan(width)):
        a, b = mid[i] - width[i], mid[i] + width[i]
        if not np.isnan(low):
            # Cada banda solo puede acercarse al precio, salvo que el cierre anterior la haya cruzado.
            a = max(a, low) if close[i - 1] >= low else a
            b = min(b, high) if close[i - 1] <= high else b
            up = close[i] >= a if up else close[i] > b
        low, high, out[i] = a, b, up
    return pd.Series(out, index=df.index), low, high, bool(up)


FIB_RATIOS = (0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0)


def fibonacci(df: pd.DataFrame, lookback: int = 120) -> dict | None:
    """Retrocesos sobre el mayor recorrido de las últimas `lookback` velas."""
    window = df.tail(lookback)
    if len(window) < 20:
        return None
    hi, lo = window["high"].idxmax(), window["low"].idxmin()
    high, low = float(window["high"].loc[hi]), float(window["low"].loc[lo])
    if high <= low or hi == lo:
        return None
    up = lo < hi
    levels = [{"ratio": r, "price": high - (high - low) * r if up else low + (high - low) * r} for r in FIB_RATIOS]
    return {"direction": "up" if up else "down", "high": high, "low": low, "levels": levels}


def compute(df: pd.DataFrame, tf_seconds: int) -> pd.DataFrame:
    """Todos los indicadores del MVP en una sola tabla."""
    c = df["close"]
    m, b, a = macd(c), bollinger(c), adx(df)
    return df.assign(
        ema9=ema(c, 9), ema21=ema(c, 21), ema50=ema(c, 50), ema200=ema(c, 200), sma20=sma(c, 20),
        rsi=rsi(c), macd=m["macd"], macd_signal=m["signal"], macd_hist=m["hist"],
        bb_mid=b["mid"], bb_upper=b["upper"], bb_lower=b["lower"], bb_width=b["width"],
        atr=atr(df), adx=a["adx"], plus_di=a["plus_di"], minus_di=a["minus_di"],
        obv=obv(df), vwap=vwap(df, tf_seconds),
    )  # fmt: skip
