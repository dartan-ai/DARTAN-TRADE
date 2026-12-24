"""La IA de los bots: árboles entrenados con 91.372 operaciones pasadas de 104 criptomonedas. Está congelada.

Dice cuánto se ganó de media en ocasiones parecidas, después de costes. Se entrenó fuera de la aplicación; el método y
las pruebas están en docs/BOT-IA-A-PRUEBA.md y docs/BOT-CAMBIO-DE-ESTRATEGIA.md.
"""

import json
from pathlib import Path

MODEL = json.loads((Path(__file__).parent / "forecast.json").read_text(encoding="utf-8"))
LEAST = 2  # condiciones desde las que hay ocasión


def predict(x: list[float]) -> float:
    """Suma de los árboles del modelo congelado."""
    total = MODEL["base"]
    for t in MODEL["trees"]:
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
