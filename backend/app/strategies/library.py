"""Estrategias disponibles. Todas son solo de compra, como la cuenta simulada al contado.

Los valores por defecto son los habituales de cada técnica, no el resultado de una optimización.
"""

import pandas as pd

from app.strategies.base import Param, Params, Strategy, Table, turns_true


def _exits(stop: float, target: float, trail: float, grid: tuple[float, ...] = ()) -> tuple[Param, ...]:
    return (
        Param("stop_atr", "Stop-loss (ATR)", stop, 0.5, 10, 0.1, grid, "Distancia a la entrada en múltiplos de ATR 14"),
        Param("target_atr", "Take-profit (ATR)", target, 0, 30, 0.1, (), "0 para no usarlo"),
        Param(
            "trail_atr",
            "Trailing stop (ATR)",
            trail,
            0,
            20,
            0.1,
            (),
            "0 para no usarlo. Empieza con la operación en beneficio",
        ),
    )


def _trend(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    fast, slow, base = t.ema(p["fast"]), t.ema(p["slow"]), t.ema(200)
    up = (fast > slow) & (t.close > base) & (t.adx() >= p["adx"])
    return turns_true(up, base), fast < slow


def _ema_cross(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    fast, slow = t.ema(p["fast"]), t.ema(p["slow"])
    volume = t.df["volume"] > p["volume"] * t.volume_mean()
    return turns_true(fast > slow, slow) & volume, fast < slow


def _rsi_reversal(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    rsi, hist = t.rsi(), t.macd_hist()
    return turns_true(rsi > p["oversold"], rsi) & (hist > hist.shift()), rsi >= p["exit_rsi"]


def _breakout(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    top = t.highest(p["channel"])
    volume = t.df["volume"] > p["volume"] * t.volume_mean()
    return turns_true(t.close > top, top) & volume, t.close < t.lowest(p["exit_channel"])


def _momentum(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    change = t.close - t.close.shift(int(p["lookback"]))
    strong = (change > p["strength"] * t.atr()) & (t.macd_hist() > 0) & (t.rsi() < 75)
    return turns_true(strong, change), change < 0


def _bollinger(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    lower = t.band(p["width"])
    return turns_true(t.close > lower, lower) & (t.adx() < p["max_adx"]), t.close >= t.sma(20)


def _supertrend(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    line, base = t.supertrend(p["width"]), t.ema(200)
    up = line == 1
    return turns_true(up & (t.close > base), base), line == 0


def _pullback(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    rsi, base = t.fast_rsi(3), t.ema(200)
    up = (t.close > base) & (t.ema(50) > base)
    return turns_true((rsi < p["dip"]) & up, base), t.close > t.sma(p["exit_mean"])


def _squeeze(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    top, width = t.highest(20), t.band_width()
    # Hubo calma extrema en alguna de las cinco velas anteriores.
    calm = (width <= t.quietest(p["calm"])).astype(float).shift().rolling(5).max() == 1
    return turns_true(t.close > top, top) & calm & (t.close > t.ema(50)), t.close < t.sma(20)


def _long_trend(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    mean = t.sma(p["mean"])
    margin = p["margin"] * t.atr()
    return turns_true(t.close > mean + margin, mean), t.close < mean - margin


def _macd_trend(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    hist, base = t.macd_hist(), t.ema(p["base"])
    return turns_true(hist > 0, base) & (t.close > base), hist < 0


def _vwap_reversion(t: Table, p: Params) -> tuple[pd.Series, pd.Series]:
    mean = t.vwap()
    low = t.close < mean - p["distance"] * t.atr()
    return turns_true(low, mean) & (t.adx() < p["max_adx"]), t.close >= mean


_LIST = (
    Strategy(
        "trend_following", "Trend Following",
        "Se sube a una tendencia ya establecida y la sigue mientras dure.",
        "EMA rápida sobre la lenta, precio sobre EMA 200 y ADX suficiente, cuando empiezan a cumplirse a la vez.",
        "La EMA rápida cae bajo la lenta, o salta el stop o el trailing.",
        "Tendencias largas. Pierde con entradas falsas en mercados laterales.",
        (Param("fast", "EMA rápida", 21, 5, 100, grid=(13, 21, 34)), Param("slow", "EMA lenta", 50, 10, 300, grid=(50, 89)),
         Param("adx", "ADX mínimo", 20, 0, 60, grid=(20, 25)), *_exits(3, 0, 4)),
        _trend, ordered=(("fast", "slow"),),
    ),
    Strategy(
        "ema_crossover", "EMA Crossover",
        "Compra el cruce alcista de dos medias exponenciales con volumen.",
        "La EMA rápida cruza por encima de la lenta y el volumen supera el mínimo pedido.",
        "Cruce contrario, stop u objetivo.",
        "Giros con continuidad. En un lateral cruza muchas veces y paga muchas comisiones.",
        (Param("fast", "EMA rápida", 9, 3, 100, grid=(9, 12, 21)), Param("slow", "EMA lenta", 21, 5, 300, grid=(21, 34, 55)),
         Param("volume", "Volumen mínimo (veces la media)", 1, 0, 5, 0.1), *_exits(2, 4, 0, (2, 3))),
        _ema_cross, ordered=(("fast", "slow"),),
    ),
    Strategy(
        "rsi_reversal", "RSI Reversal",
        "Busca el rebote cuando el RSI sale de sobreventa.",
        "El RSI 14 cruza hacia arriba el nivel de sobreventa y el histograma MACD mejora.",
        "El RSI alcanza el nivel de salida, o salta el stop o el objetivo.",
        "Mercados laterales. En una caída fuerte compra demasiado pronto.",
        (Param("oversold", "Nivel de sobreventa", 30, 10, 45, grid=(25, 30, 35)), Param("exit_rsi", "RSI de salida", 55, 40, 90, grid=(50, 60, 70)),
         *_exits(2, 0, 0, (2, 3))),
        _rsi_reversal, ordered=(("oversold", "exit_rsi"),),
    ),
    Strategy(
        "breakout", "Breakout Trading",
        "Compra la ruptura del máximo de las últimas velas con volumen alto.",
        "Cierre por encima del máximo del canal anterior y volumen superior al mínimo pedido.",
        "Cierre por debajo del mínimo del canal de salida, o salta el stop o el trailing.",
        "Expansiones de volatilidad. Sufre con las rupturas falsas.",
        (Param("channel", "Canal de entrada (velas)", 20, 5, 300, grid=(20, 40, 80)), Param("exit_channel", "Canal de salida (velas)", 10, 3, 200, grid=(10, 20)),
         Param("volume", "Volumen mínimo (veces la media)", 1.5, 0, 5, 0.1, grid=(1.0, 1.5)), *_exits(2, 0, 4)),
        _breakout,
    ),
    Strategy(
        "momentum", "Momentum Trading",
        "Compra activos que ya suben con fuerza respecto a su volatilidad.",
        "Subida de N velas superior a varios ATR, histograma MACD positivo y RSI por debajo de 75.",
        "La variación de N velas pasa a negativa, o salta el stop o el trailing.",
        "Impulsos sostenidos. Llega tarde si el movimiento se agota.",
        (Param("lookback", "Velas de medida", 24, 5, 200, grid=(12, 24, 48)), Param("strength", "Subida mínima (ATR)", 3, 0.5, 15, 0.1, grid=(2.0, 3.0, 5.0)),
         *_exits(2.5, 0, 4)),
        _momentum,
    ),
    Strategy(
        "bollinger_reversion", "Bollinger Bands Reversion",
        "Compra la vuelta dentro de las bandas tras un exceso a la baja.",
        "El cierre recupera la banda inferior y el ADX indica que no hay tendencia fuerte.",
        "El precio alcanza la media de 20 velas, o salta el stop o el objetivo.",
        "Mercados laterales. El filtro de ADX intenta evitar las caídas con fuerza.",
        (Param("width", "Anchura de las bandas (desviaciones)", 2, 1, 4, 0.1, grid=(1.8, 2.0, 2.5)), Param("max_adx", "ADX máximo", 25, 10, 60, grid=(20, 25, 35)),
         *_exits(2, 0, 0, (2, 3))),
        _bollinger,
    ),
    Strategy(
        "supertrend", "Supertrend",
        "Sigue la subida con un límite que se mueve detrás del precio.",
        "El precio pasa a estar por encima de la línea Supertrend y de la EMA 200.",
        "El precio cierra por debajo de la línea, o salta el stop.",
        "Tendencias largas. En un lateral entra y sale con pequeñas pérdidas.",
        (Param("width", "Distancia de la línea (ATR)", 3, 1, 8, 0.1, grid=(2.0, 3.0, 4.0)), *_exits(3, 0, 0)),
        _supertrend,
    ),
    Strategy(
        "pullback", "Retroceso en tendencia",
        "Compra una bajada breve dentro de una subida que viene de lejos.",
        "Precio y EMA 50 sobre la EMA 200, y el RSI de 3 velas cae por debajo del nivel pedido.",
        "El precio recupera su media corta, o salta el stop.",
        "Subidas con descansos. Pierde cuando la bajada es el principio de una caída.",
        (Param("dip", "RSI 3 máximo", 15, 2, 40, grid=(10, 15, 25)), Param("exit_mean", "Media de salida (velas)", 10, 3, 50, grid=(5, 10, 20)),
         *_exits(3, 0, 0)),
        _pullback,
    ),
    Strategy(
        "squeeze", "Ruptura tras la calma",
        "Compra cuando el precio sale hacia arriba de una fase muy tranquila.",
        "Las bandas de Bollinger estaban en su mínima anchura y el precio supera el máximo de 20 velas.",
        "El precio cae bajo la media de 20 velas, o salta el stop o el trailing.",
        "Comienzos de movimiento. Muchas salidas de la calma son falsas.",
        (Param("calm", "Velas para medir la calma", 100, 20, 300, grid=(50, 100, 150)), *_exits(2, 0, 4, (2, 3))),
        _squeeze,
    ),
    Strategy(
        "long_trend", "Tendencia de fondo",
        "Está dentro mientras el precio siga por encima de su media larga.",
        "El precio supera su media larga con un margen.",
        "El precio cae bajo esa media con el mismo margen, o salta el stop.",
        "Mercados con subidas de meses. Opera poco y paga pocas comisiones.",
        (Param("mean", "Media (velas)", 100, 20, 300, grid=(50, 100, 200)), Param("margin", "Margen (ATR)", 0.5, 0, 3, 0.1, grid=(0.0, 0.5, 1.0)),
         *_exits(4, 0, 0)),
        _long_trend,
    ),
    Strategy(
        "macd_trend", "MACD con filtro de tendencia",
        "Compra cuando el impulso gira hacia arriba dentro de una subida.",
        "El histograma MACD pasa a positivo con el precio sobre su media larga.",
        "El histograma vuelve a negativo, o salta el stop.",
        "Subidas con vaivenes. En plazos cortos da muchas señales y paga muchas comisiones.",
        (Param("base", "EMA de fondo", 200, 50, 300, grid=(100, 200)), *_exits(2.5, 0, 0, (2, 3))),
        _macd_trend,
    ),
    Strategy(
        "vwap_reversion", "Vuelta al VWAP",
        "Compra lejos por debajo del precio medio del día y espera a que vuelva.",
        "El cierre queda varios ATR por debajo del VWAP del día y no hay tendencia fuerte.",
        "El precio recupera el VWAP, o salta el stop.",
        "Días laterales. En una caída fuerte compra demasiado pronto.",
        (Param("distance", "Distancia al VWAP (ATR)", 2.5, 0.5, 8, 0.1, grid=(2.0, 2.5, 3.5)), Param("max_adx", "ADX máximo", 25, 10, 60, grid=(20, 25, 35)),
         *_exits(2, 0, 0)),
        _vwap_reversion, timeframes=("15m", "30m", "1h"),
    ),
    Strategy(
        "confluence", "Señales de DARTAN",
        "Las señales alcistas de la sección Trading Signals, con sus mismas reglas.",
        "Señal alcista: un disparador, tres familias de evidencia, 60 puntos y temporalidades superiores sin oposición.",
        "Stop a 2 ATR u objetivo a 4 ATR, los niveles que propone la señal.",
        "Mide si las señales de la aplicación sirven. No tiene parámetros que optimizar.",
        _exits(2, 4, 0),
        None, timeframes=("15m", "30m", "1h", "4h"),
    ),
)  # fmt: skip
STRATEGIES = {s.key: s for s in _LIST}
