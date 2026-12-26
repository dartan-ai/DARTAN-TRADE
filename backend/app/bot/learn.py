"""El cuaderno de cada bot: cada operación que cierra cambia lo que espera de las siguientes parecidas.

Guarda, por grupo (moneda y dirección, o condiciones y dirección), la diferencia entre lo que esperaba y lo que pasó. Lo
reciente pesa más, y con pocas operaciones la corrección es pequeña para no dejarse llevar por la suerte.
"""

SHRINK = 20  # operaciones que hacen falta para creerse la mitad de lo visto
CAP = 0.3  # tope de cada resultado, para que uno solo no decida
LOG = 30


def correction(book: dict, key: str) -> float:
    g = book.get("groups", {}).get(key)
    return g["sum"] / (g["weight"] + SHRINK) if g else 0.0


def total(book: dict, keys: list[str]) -> float:
    return sum(correction(book, k) for k in keys)


def learn(book: dict, keys: dict[str, float], got: float, expected: float, pnl: float, cap: float = CAP) -> tuple[float, float]:
    """`keys`: grupo y cuánto recuerda (0,98: olvida un 2 % con cada operación nueva). Devuelve la corrección antes y después."""
    before = total(book, list(keys))
    miss = max(-cap, min(cap, got)) - expected
    groups = book.setdefault("groups", {})
    for key, memory in keys.items():
        g = groups.setdefault(key, {"sum": 0.0, "weight": 0.0, "trades": 0, "wins": 0, "pnl": 0.0})
        g["sum"], g["weight"] = g["sum"] * memory + miss, g["weight"] * memory + 1
        g["trades"], g["wins"], g["pnl"] = g["trades"] + 1, g["wins"] + (pnl > 0), g["pnl"] + pnl
    book["trades"], book["wins"], book["pnl"] = book.get("trades", 0) + 1, book.get("wins", 0) + (pnl > 0), book.get("pnl", 0.0) + pnl
    return before, total(book, list(keys))


def write(book: dict, at: str, text: str) -> None:
    book["log"] = [{"at": at, "text": text}, *book.get("log", [])][:LOG]
