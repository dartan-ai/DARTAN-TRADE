"""Señales y avisos contados sin jerga, para quien no sabe de trading.

Todo se deduce de datos que ya se guardan (dirección, disparadores, evidencias y puntos), así que
también explica las señales y los avisos anteriores a este módulo.
"""

import re

from app.signals.rules import MIN_SCORE, TRIGGERS

TF_TEXT = {
    "1m": "1 minuto", "5m": "5 minutos", "15m": "15 minutos", "30m": "30 minutos",
    "1h": "1 hora", "4h": "4 horas", "1d": "1 día", "1w": "1 semana",
}  # fmt: skip

# Suceso del análisis -> qué ha pasado con el precio.
EVENT_TEXT = {
    "ema_cross_up": "El precio medio más reciente ha superado al de un periodo algo más largo.",
    "ema_cross_down": "El precio medio más reciente ha caído por debajo del de un periodo algo más largo.",
    "golden_cross_up": "El precio medio de las últimas 50 velas ha superado al de las últimas 200.",
    "golden_cross_down": "El precio medio de las últimas 50 velas ha caído por debajo del de las últimas 200.",
    "macd_cross_up": "El impulso reciente del precio ha girado hacia arriba.",
    "macd_cross_down": "El impulso reciente del precio ha girado hacia abajo.",
    "breakout_up": "El precio ha superado un nivel en el que antes se frenaba.",
    "breakout_down": "El precio ha caído por debajo de un nivel que antes lo sostenía.",
    "rsi_exit_oversold": "El precio había caído muy rápido y esa caída ha perdido fuerza.",
    "rsi_exit_overbought": "El precio había subido muy rápido y esa subida ha perdido fuerza.",
    "volume_anomaly": "Se está negociando mucho más de lo normal.",
    "trend_change": "El precio ha cambiado de rumbo.",
}

# Familia de evidencia -> nombre y frase según lo que diga de la dirección evaluada.
CLUES = {
    "trend": {
        "name": "Rumbo actual",
        "long": ("El precio viene subiendo.", "El precio viene bajando."),
        "short": ("El precio viene bajando.", "El precio viene subiendo."),
        "neutral": "El precio no tiene un rumbo claro.",
    },
    "higher": {
        "name": "Rumbo a más largo plazo",
        "long": ("En algún gráfico de plazo más largo el precio también sube, y en ninguno baja.", "En algún gráfico de plazo más largo el precio baja."),
        "short": ("En algún gráfico de plazo más largo el precio también baja, y en ninguno sube.", "En algún gráfico de plazo más largo el precio sube."),
        "neutral": "Los gráficos de plazo más largo no tienen un rumbo claro, o faltan datos.",
    },
    "momentum": {
        "name": "Fuerza del movimiento",
        "long": ("El empuje reciente es hacia arriba y no parece exagerado.", "Falta empuje hacia arriba, o la subida ha sido ya muy rápida."),
        "short": ("El empuje reciente es hacia abajo y no parece exagerado.", "Falta empuje hacia abajo, o la caída ha sido ya muy rápida."),
        "neutral": "Los indicadores de fuerza no se ponen de acuerdo.",
    },
    "volume": {
        "name": "Cantidad negociada",
        "both": ("Se negocia más de lo normal: el movimiento tiene participación.", "Se negocia mucho menos de lo normal: poca gente respalda el movimiento."),
        "neutral": "Se negocia una cantidad normal, o faltan datos.",
    },
    "structure": {
        "name": "Posición del precio",
        "long": ("El precio está en una zona que apoya la subida.", "El precio está en una zona que apunta a una caída."),
        "short": ("El precio está en una zona que apoya la bajada.", "El precio está en una zona que apunta a una subida."),
        "neutral": "La zona en la que está el precio no aclara nada.",
    },
}  # fmt: skip

# Solo se han probado los avisos de subida: `long_signals` no simula ventas en corto. Ver docs/FASE-2.md.
SIGNAL_NOTE = (
    "No es una predicción ni un consejo de compra. Al probarlos con datos del pasado, los avisos de subida "
    "perdieron dinero en los seis casos medidos; los de bajada no se han probado."
)


def chart(timeframe: str) -> str:
    return f"gráfico de {TF_TEXT.get(timeframe, timeframe)}"


def clue(e: dict, side: str) -> dict:
    """Añade a una evidencia su nombre y su explicación sin jerga."""
    c = CLUES[e["family"]]
    if e["verdict"] == "neutral":
        text = c["neutral"]
    else:
        text = (c.get("both") or c[side])[0 if e["verdict"] == "for" else 1]
    return {**e, "plain_label": c["name"], "plain": text}


def signal_headline(side: str) -> str:
    return f"varias pistas apuntan a {'una subida' if side == 'long' else 'una bajada'}"


def score_text(agree: int, score: int) -> str:
    return f"Coinciden {agree} de las 5 pistas que mira la aplicación: {score} puntos de 100, y avisa a partir de {MIN_SCORE}."


def trigger_text(label: str) -> str | None:
    return next((EVENT_TEXT[code] for t in TRIGGERS.values() for code, name in t.items() if name == label), None)


def signal_message(symbol: str, timeframe: str, side: str, trigger: str, agree: int, score: int, tag: str = "") -> str:
    """Texto que se guarda: la primera línea es el titular."""
    return "\n".join(
        (
            f"{tag}{symbol}, {chart(timeframe)}: {signal_headline(side)}.",
            f"Qué ha pasado: {trigger_text(trigger) or trigger}",
            score_text(agree, score),
        )
    )


_OLD_SIGNAL = re.compile(
    r"^(?P<tag>\[SIMULADO\] )?(?P<symbol>\S+) (?P<tf>\w+): Señal (?P<side>alcista|bajista) por (?P<trigger>.+?)\. "
    r"A favor: (?P<names>.+?)\. Confluencia (?P<score>\d+) de 100\.$"
)


def modern(message: str) -> str:
    """Reescribe el aviso de señal que guardaban las versiones anteriores. Cualquier otro texto no cambia."""
    m = _OLD_SIGNAL.match(message)
    if not m:
        return message
    trigger = m["trigger"][0].upper() + m["trigger"][1:]
    side = "long" if m["side"] == "alcista" else "short"
    return signal_message(m["symbol"], m["tf"], side, trigger, len(m["names"].split(", ")), int(m["score"]), m["tag"] or "")


def explain(side: str, triggers: list[str], evidence: list[dict], score: int) -> dict:
    agree = sum(e["verdict"] == "for" for e in evidence)
    return {
        "headline": signal_headline(side).capitalize() + ".",
        "happened": [trigger_text(t) or t for t in triggers],
        "score": score_text(agree, score),
        "note": SIGNAL_NOTE,
    }
