"""Limpieza y control de calidad de velas. Lo que no supera el control no llega al análisis."""

import itertools
import math
from dataclasses import asdict, dataclass

from app.core.clock import TF_SECONDS
from app.providers.base import Row


@dataclass(slots=True)
class Quality:
    received: int
    accepted: int
    rejected: int
    missing: int  # huecos entre la primera y la última vela
    last_closed: int | None
    stale: bool  # falta al menos una vela cerrada que ya debería existir

    @property
    def usable(self) -> bool:
        return self.accepted > 0 and not self.stale and self.missing <= max(2, self.accepted * 0.02)

    def as_dict(self) -> dict:
        return {**asdict(self), "usable": self.usable}


def _valid(row: Row, now: float) -> bool:
    if len(row) < 6 or any(v is None or not math.isfinite(v) for v in row[:6]):
        return False
    t, o, h, low, c, v = row[:6]
    return t <= now + 5 and low > 0 and v >= 0 and h >= max(o, c) and low <= min(o, c)


def clean_candles(rows: list[Row], timeframe: str, now: float) -> tuple[list[Row], Quality]:
    """Ordena, elimina duplicados y filas imposibles, y mide huecos y retraso.

    No rellena huecos: inventar velas alteraría los indicadores.
    """
    tf = TF_SECONDS[timeframe]
    by_time: dict[int, Row] = {}
    rejected = 0
    for row in rows:
        if _valid(row, now):
            by_time[int(row[0])] = [int(row[0]), *map(float, row[1:6])]
        else:
            rejected += 1
    clean = [by_time[t] for t in sorted(by_time)]
    missing = sum(max(0, round((b[0] - a[0]) / tf) - 1) for a, b in itertools.pairwise(clean))
    closed = [r for r in clean if r[0] + tf <= now]
    last_closed = int(closed[-1][0]) if closed else None
    # Margen: el exchange puede tardar en publicar, y un mercado sin operaciones no crea vela.
    grace = max(90, tf * 0.5)
    stale = last_closed is None or now - (last_closed + tf) > tf + grace
    return clean, Quality(len(rows), len(clean), rejected, missing, last_closed, stale)
