"""Los árboles de la IA: el de la medición, congelado, y los dos con los que operan los bots.

Dice cuánto se ganó de media en ocasiones parecidas, después de costes. Se entrenaron fuera de la aplicación. El método y
las pruebas están en docs/BOT-IA-A-PRUEBA.md y docs/BOT-MAS-ACTIVOS.md.
"""

import json
from pathlib import Path

MODEL = json.loads((Path(__file__).parent / "forecast.json").read_text(encoding="utf-8"))
QUICK = json.loads((Path(__file__).parent / "quick.json").read_text(encoding="utf-8"))  # los de velas de 15 minutos y de una hora, con los que operan los bots
LEAST = 2  # condiciones desde las que hay ocasión


def predict(x: list[float], model: dict = MODEL) -> float:
    """Suma de los árboles de un modelo congelado."""
    total = model["base"]
    for t in model["trees"]:
        i = 0
        while (f := t["f"][i]) >= 0:
            i = t["l"][i] if x[f] <= t["t"][i] else t["r"][i]
        total += t["v"][i]
    return total


def vector(
    side: int, own: float, other: float, momentum: float, move: float, lead_own: float, lead_other: float, lead_momentum: float, lead_move: float,
    day: float, week: float, lead_day: float,
) -> list[float]:  # fmt: skip
    """Lo que mira la IA, en el orden en que aprendió. Los cambios de precio van a favor de la dirección."""
    x = (side, own, other, side * momentum, move, lead_own, lead_other, side * lead_momentum, lead_move, side * day, side * week, side * lead_day)
    return [float(v) for v in x]
