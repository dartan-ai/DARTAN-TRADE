"""Índice de miedo y codicia de alternative.me. Sus condiciones piden citar la fuente junto al dato."""

from datetime import UTC, datetime

import httpx

URL = "https://api.alternative.me/fng/"
PAGE = "https://alternative.me/crypto/fear-and-greed-index/"
NAMES = ((25, "Miedo extremo"), (46, "Miedo"), (55, "Neutral"), (76, "Codicia"), (101, "Codicia extrema"))


def name(value: int) -> str:
    return next(n for top, n in NAMES if value < top)


def parse(data: object) -> dict[str, dict]:
    """Valor de cada día. Una fila que no se entiende se ignora."""
    out = {}
    for row in data.get("data") or [] if isinstance(data, dict) else []:
        try:
            value, day = int(row["value"]), datetime.fromtimestamp(int(row["timestamp"]), UTC).date().isoformat()
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
        if 0 <= value <= 100:
            out[day] = {"value": value, "name": name(value), "url": PAGE}
    return out


async def read(client: httpx.AsyncClient) -> dict[str, dict]:
    r = await client.get(URL, params={"limit": 15})
    r.raise_for_status()
    try:
        return parse(r.json())
    except ValueError:
        return {}
