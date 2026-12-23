"""Clasificación del estado del mercado con reglas explícitas y auditables."""

import math
from dataclasses import asdict, dataclass, field

import pandas as pd

from app.analysis.indicators import compute, fibonacci, frame
from app.analysis.levels import levels, pivots, split_levels
from app.core.clock import TF_SECONDS
from app.providers.base import Row

MIN_CANDLES = 60  # EMA 50 y ADX ya estables

# Temporalidades superiores con las que se contrasta cada una.
HIGHER = {
    "1m": ["5m", "15m"],
    "5m": ["15m", "1h"],
    "15m": ["1h", "4h"],
    "30m": ["1h", "4h"],
    "1h": ["4h", "1d"],
    "4h": ["1d", "1w"],
    "1d": ["1w"],
    "1w": [],
}


@dataclass
class Condition:
    code: str
    label: str
    bias: str  # bullish | bearish | neutral
    detail: str


@dataclass
class MarketState:
    direction: str  # up | down | range
    label: str
    strength: int  # 0-100: proporción de criterios que coinciden, no una probabilidad
    phase: str
    criteria: list[dict]
    conditions: list[Condition]
    supports: list[dict]
    resistances: list[dict]
    fibonacci: dict | None
    indicators: dict
    candle_time: int
    close: float
    events: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


LABELS = {"up": "Tendencia alcista", "down": "Tendencia bajista", "range": "Mercado lateral"}


def _n(x: float, d: int = 2) -> str:
    """Número con coma decimal, para los textos que lee el usuario."""
    return f"{x:.{d}f}".replace(".", ",")


def price_text(x: float) -> str:
    d = 2 if x >= 100 else 4 if x >= 1 else 6
    return f"{x:,.{d}f}".replace(",", "·").replace(".", ",").replace("·", ".")


def _cross(a: pd.Series, b: pd.Series) -> int:
    """1 si `a` cruza por encima de `b` en la última vela, -1 si cruza por debajo, 0 si no cruza."""
    if len(a) < 2 or pd.isna([a.iloc[-2], b.iloc[-2], a.iloc[-1], b.iloc[-1]]).any():
        return 0
    before, now = a.iloc[-2] - b.iloc[-2], a.iloc[-1] - b.iloc[-1]
    return 1 if before <= 0 < now else -1 if before >= 0 > now else 0


def _direction(df: pd.DataFrame) -> tuple[str, int, list[dict]]:
    x = df.iloc[-1]
    slope = x.ema21 - df["ema21"].iloc[-6]
    checks = [
        ("EMA 9 / EMA 21", x.ema9 - x.ema21, f"EMA 9 en {price_text(x.ema9)} y EMA 21 en {price_text(x.ema21)}"),
        ("EMA 21 / EMA 50", x.ema21 - x.ema50, f"EMA 21 en {price_text(x.ema21)} y EMA 50 en {price_text(x.ema50)}"),
        ("Precio / EMA 50", x.close - x.ema50, f"Cierre en {price_text(x.close)}"),
        ("Pendiente de EMA 21", slope, "Variación en las últimas 5 velas"),
        ("+DI / -DI", x.plus_di - x.minus_di, f"+DI {_n(x.plus_di, 1)} y -DI {_n(x.minus_di, 1)}"),
    ]
    if not math.isnan(x.ema200):
        checks.append(("Precio / EMA 200", x.close - x.ema200, f"EMA 200 en {price_text(x.ema200)}"))
    criteria = [
        {"name": n, "bias": "bullish" if v > 0 else "bearish" if v < 0 else "neutral", "detail": d}
        for n, v, d in checks
    ]
    ups = sum(c["bias"] == "bullish" for c in criteria)
    downs = sum(c["bias"] == "bearish" for c in criteria)
    agree = max(ups, downs) / len(criteria)
    trending = x.adx >= 20
    criteria.append(
        {
            "name": "Fuerza (ADX)",
            "bias": "neutral",
            "detail": f"ADX {_n(x.adx, 1)}: "
            + ("hay tendencia (20 o más)" if trending else "sin tendencia definida (menos de 20)"),
        }
    )
    direction = "range" if not trending or agree < 0.75 else "up" if ups > downs else "down"
    strength = round(100 * agree) if direction != "range" else round(100 * (1 - min(x.adx, 40) / 40))
    return direction, strength, criteria


def _divergence(df: pd.DataFrame) -> Condition | None:
    """Divergencia regular entre precio y RSI en los dos últimos pivotes confirmados."""
    data = df.tail(80).reset_index(drop=True)
    highs, lows = pivots(data, 4)
    recent = len(data) - 12
    if len(lows) >= 2 and lows[-1] >= recent:
        a, b = lows[-2:]
        if data["low"][b] < data["low"][a] and data["rsi"][b] > data["rsi"][a] + 2 and data["rsi"][a] < 45:
            return Condition(
                "rsi_bull_divergence",
                "Divergencia alcista de RSI",
                "bullish",
                f"El precio marcó un mínimo más bajo y el RSI subió de {_n(data['rsi'][a], 1)} a {_n(data['rsi'][b], 1)}",
            )
    if len(highs) >= 2 and highs[-1] >= recent:
        a, b = highs[-2:]
        if data["high"][b] > data["high"][a] and data["rsi"][b] < data["rsi"][a] - 2 and data["rsi"][a] > 55:
            return Condition(
                "rsi_bear_divergence",
                "Divergencia bajista de RSI",
                "bearish",
                f"El precio marcó un máximo más alto y el RSI bajó de {_n(data['rsi'][a], 1)} a {_n(data['rsi'][b], 1)}",
            )
    return None


def analyze(rows: list[Row], timeframe: str) -> MarketState | None:
    """Analiza velas CERRADAS. Devuelve None si no hay historia suficiente."""
    if len(rows) < MIN_CANDLES:
        return None
    return assess(compute(frame(rows), TF_SECONDS[timeframe]))


def assess(df: pd.DataFrame) -> MarketState:
    """Estado del mercado en la última fila de una tabla con los indicadores ya calculados."""
    x, prev = df.iloc[-1], df.iloc[-2]
    direction, strength, criteria = _direction(df)
    conds: list[Condition] = []

    def add(code: str, label: str, bias: str, detail: str) -> None:
        conds.append(Condition(code, label, bias, detail))

    # Osciladores
    if x.rsi >= 70:
        add("overbought", "Sobrecompra", "bearish", f"RSI en {_n(x.rsi, 1)}, por encima de 70")
    elif x.rsi <= 30:
        add("oversold", "Sobreventa", "bullish", f"RSI en {_n(x.rsi, 1)}, por debajo de 30")
    if prev.rsi <= 30 < x.rsi:
        add(
            "rsi_exit_oversold", "Salida de sobreventa", "bullish", f"El RSI pasó de {_n(prev.rsi, 1)} a {_n(x.rsi, 1)}"
        )
    if prev.rsi >= 70 > x.rsi:
        add(
            "rsi_exit_overbought",
            "Salida de sobrecompra",
            "bearish",
            f"El RSI pasó de {_n(prev.rsi, 1)} a {_n(x.rsi, 1)}",
        )
    momentum = x.macd_hist - prev.macd_hist
    if x.macd_hist > 0 and momentum > 0:
        add("momentum_up", "Momentum alcista", "bullish", "Histograma MACD positivo y creciente")
    elif x.macd_hist < 0 and momentum < 0:
        add("momentum_down", "Momentum bajista", "bearish", "Histograma MACD negativo y decreciente")
    if div := _divergence(df):
        conds.append(div)

    # Cruces
    for a, b, code, name in (
        ("ema9", "ema21", "ema_cross", "EMA 9 y EMA 21"),
        ("ema50", "ema200", "golden_cross", "EMA 50 y EMA 200"),
        ("macd", "macd_signal", "macd_cross", "MACD y su señal"),
    ):
        c = _cross(df[a], df[b])
        if c:
            add(
                f"{code}_{'up' if c > 0 else 'down'}",
                f"Cruce {'alcista' if c > 0 else 'bajista'}",
                "bullish" if c > 0 else "bearish",
                f"Cruce de {name} en la última vela cerrada",
            )

    # Volumen: la vela analizada se compara con las 20 anteriores, sin incluirse a sí misma.
    past = df["volume"].iloc[-21:-1]
    vol_ratio = float(x.volume / past.mean()) if past.mean() > 0 else math.nan
    vol_z = float((x.volume - past.mean()) / past.std()) if past.std() > 0 else 0.0
    if vol_z >= 3 and vol_ratio >= 2:
        add(
            "volume_anomaly",
            "Volumen anómalo",
            "neutral",
            f"{_n(vol_ratio, 1)} veces la media de las 20 velas anteriores",
        )

    # Volatilidad relativa a su propia historia
    atr_pct = (df["atr"] / df["close"] * 100).dropna()
    vol_rank = float((atr_pct.tail(200) <= atr_pct.iloc[-1]).mean() * 100)
    if vol_rank >= 90:
        add(
            "high_volatility",
            "Volatilidad alta",
            "neutral",
            f"ATR del {_n(atr_pct.iloc[-1])} %, en el percentil {vol_rank:.0f}",
        )
    elif vol_rank <= 10:
        add(
            "low_volatility",
            "Volatilidad baja",
            "neutral",
            f"ATR del {_n(atr_pct.iloc[-1])} %, en el percentil {vol_rank:.0f}",
        )
    widths = df["bb_width"].dropna().tail(200)
    squeeze = bool((widths <= widths.iloc[-1]).mean() <= 0.15)
    if squeeze:
        add(
            "consolidation",
            "Consolidación",
            "neutral",
            "Bandas de Bollinger entre las más estrechas de las últimas 200 velas",
        )

    # Rupturas: niveles calculados sin la vela que rompe.
    zones = levels(df.iloc[:-1], float(prev.atr))
    broke_up = [z for z in zones if prev.close <= z["price"] < x.close - 0.1 * x.atr]
    broke_down = [z for z in zones if prev.close >= z["price"] > x.close + 0.1 * x.atr]
    if broke_up:
        add(
            "breakout_up",
            "Ruptura de resistencia",
            "bullish",
            f"Cierre por encima de {price_text(broke_up[-1]['price'])} con {_n(vol_ratio, 1)} veces el volumen medio",
        )
    if broke_down:
        add(
            "breakout_down",
            "Ruptura de soporte",
            "bearish",
            f"Cierre por debajo de {price_text(broke_down[0]['price'])} con {_n(vol_ratio, 1)} veces el volumen medio",
        )
    supports, resistances = split_levels(levels(df, float(x.atr)), float(x.close))

    # Cambio de tendencia respecto a la vela anterior
    before = _direction(df.iloc[:-1])[0]
    if before != direction:
        bias = {"up": "bullish", "down": "bearish"}.get(direction, "neutral")
        add("trend_change", "Cambio de tendencia", bias, f"De {LABELS[before].lower()} a {LABELS[direction].lower()}")

    if broke_up or broke_down:
        phase = "Ruptura"
    elif direction == "up" and x.close < x.ema21:
        phase = "Retroceso"
    elif direction == "down" and x.close > x.ema21:
        phase = "Rebote"
    elif direction == "range" and squeeze:
        phase = "Consolidación"
    else:
        phase = "Rango" if direction == "range" else "Continuación"

    names = (
        "rsi",
        "macd",
        "macd_signal",
        "macd_hist",
        "ema9",
        "ema21",
        "ema50",
        "ema200",
        "sma20",
        "bb_upper",
        "bb_mid",
        "bb_lower",
        "bb_width",
        "atr",
        "adx",
        "plus_di",
        "minus_di",
        "obv",
        "vwap",
    )
    values = {k: None if pd.isna(x[k]) else float(x[k]) for k in names}
    values |= {
        "atr_pct": float(atr_pct.iloc[-1]),
        "volume_ratio": None if math.isnan(vol_ratio) else vol_ratio,
        "volatility_percentile": vol_rank,
    }
    return MarketState(
        direction=direction,
        label=LABELS[direction],
        strength=strength,
        phase=phase,
        criteria=criteria,
        conditions=conds,
        supports=supports,
        resistances=resistances,
        fibonacci=fibonacci(df),
        indicators=values,
        candle_time=int(x.time),
        close=float(x.close),
        events=[c.code for c in conds],
    )
