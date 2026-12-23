"""Disparadores y mínimos que exige una señal."""

TRIGGERS = {
    "long": {
        "ema_cross_up": "Cruce alcista de EMA 9 y 21",
        "macd_cross_up": "Cruce alcista de MACD",
        "breakout_up": "Ruptura de resistencia",
        "rsi_exit_oversold": "Salida de sobreventa",
        "golden_cross_up": "Cruce alcista de EMA 50 y 200",
    },
    "short": {
        "ema_cross_down": "Cruce bajista de EMA 9 y 21",
        "macd_cross_down": "Cruce bajista de MACD",
        "breakout_down": "Ruptura de soporte",
        "rsi_exit_overbought": "Salida de sobrecompra",
        "golden_cross_down": "Cruce bajista de EMA 50 y 200",
    },
}
MIN_FAMILIES = 3
MIN_SCORE = 60
