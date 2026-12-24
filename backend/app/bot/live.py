"""Lo que ven los bots en cada momento, con la vela a medias y el último precio.

Las velas cerradas se preparan una vez. Después, cada precio nuevo da las mismas condiciones que calcularía la tabla
entera, pero en microsegundos: por eso pueden decidir cada segundo.
"""

import asyncio
import math
import time
from dataclasses import dataclass

import numpy as np

from app.analysis.indicators import atr, frame, supertrend_state
from app.bot import rules
from app.core.clock import TF_SECONDS
from app.core.errors import DartanError
from app.market.service import MarketService
from app.plans.service import broken
from app.strategies.base import Table

RETRY = 60  # segundos entre intentos si faltan las velas
FAST, SLOW, LONG, MEAN, ATR = 21, 50, 200, 100, 10


def is_token(symbol: str) -> bool:
    """Acción, fondo o metal de Kraken: tiene horario de bolsa y otra comisión."""
    return symbol.split("/")[0].endswith("x")


def weekday(t: int) -> bool:
    return time.gmtime(t).tm_wday < 5


def sessions(rows: list) -> list:
    """Solo días laborables, como en las pruebas: el fin de semana casi no se negocia."""
    return [r for r in rows if weekday(int(r[0]))]


@dataclass(frozen=True)
class Base:
    """Todo lo que hace falta de las velas cerradas para juzgar la siguiente."""

    close: float
    move: float
    past: float  # cierre con el que se compara el impulso
    emas: tuple[float, float, float]
    total: float  # suma de los últimos cierres, para la media larga
    high20: float
    low20: float
    high10: float
    low10: float
    risen: bool
    fallen: bool
    atr: float
    band_low: float
    band_high: float
    above: bool

    def at(self, price: float, high: float, low: float) -> tuple[list[str], list[str]]:
        """Condiciones que se cumplen al alza y a la baja con la vela tal como va."""
        fast, slow, long = (e + 2 / (n + 1) * (price - e) for e, n in zip(self.emas, (FAST, SLOW, LONG), strict=True))
        mean = (self.total + price) / MEAN
        size = max(high - low, abs(high - self.close), abs(low - self.close))
        width, mid = 3 * (self.atr + (size - self.atr) / ATR), (high + low) / 2
        a, b = mid - width, mid + width
        a = max(a, self.band_low) if self.close >= self.band_low else a
        b = min(b, self.band_high) if self.close <= self.band_high else b
        above = price >= a if self.above else price > b
        risen = False if price < self.low10 else True if price > self.high20 else self.risen
        fallen = False if price > self.high10 else True if price < self.low20 else self.fallen
        up = (above and price > long, fast > slow and price > long, risen, price > mean)
        down = (not above and price < long, fast < slow and price < long, fallen, price < mean)
        return [k for k, ok in zip(rules.CHECKS, up, strict=True) if ok], [k for k, ok in zip(rules.CHECKS, down, strict=True) if ok]


def prepare(rows: list) -> Base | None:
    """None si no hay historia suficiente para las condiciones o para la previsión."""
    if len(rows) < LONG + 1:
        return None
    t = Table(frame(rows))
    move = float(rules.forecast(t.close)[-1])
    if math.isnan(move):
        return None
    c, high, low = (t.df[k].to_numpy(float) for k in ("close", "high", "low"))

    def crossed(up: bool) -> bool:
        """Si lo último que hizo fue salir por ese lado."""
        out = np.flatnonzero((t.close > t.highest(20)) if up else (t.close < t.lowest(20)))
        back = np.flatnonzero((t.close < t.lowest(10)) if up else (t.close > t.highest(10)))
        return len(out) > 0 and (len(back) == 0 or out[-1] > back[-1])

    _, band_low, band_high, above = supertrend_state(t.df, ATR, 3)
    return Base(
        close=c[-1], move=move, past=c[-rules.MOMENTUM - 1], emas=tuple(float(t.ema(n).iloc[-1]) for n in (FAST, SLOW, LONG)), total=float(c[-MEAN + 1 :].sum()),
        high20=high[-20:].max(), low20=low[-20:].min(), high10=high[-10:].max(), low10=low[-10:].min(), risen=crossed(True), fallen=crossed(False),
        atr=float(atr(t.df, ATR).iloc[-1]), band_low=band_low, band_high=band_high, above=above,
    )  # fmt: skip


class Live:
    """Las velas de una temporalidad para todos los activos de un bot."""

    def __init__(self, market: MarketService, timeframe: str) -> None:
        self._market, self.timeframe, self._span = market, timeframe, TF_SECONDS[timeframe]
        self._base: dict[str, tuple[int, Base | None]] = {}  # última vela cerrada que incluye
        self._ends: dict[str, list[float]] = {}  # máximo y mínimo de la vela a medias
        self._tried: dict[str, float] = {}

    async def refresh(self, symbols: list[str]) -> None:
        """Prepara lo que falte. Mientras llega la vela recién cerrada se sigue con lo anterior."""
        for symbol in symbols:
            clock = self._market._clock()
            last = (int(clock) // self._span - 1) * self._span
            if self._base.get(symbol, (0, None))[0] == last or clock % self._span < 5 or clock - self._tried.get(symbol, 0) < RETRY:
                continue
            self._tried[symbol] = clock
            try:
                cs = await self._market.candles(symbol, self.timeframe, closed_only=True)
            except DartanError:
                continue
            rows, forming = cs.closed(clock), cs.rows[-1]
            if not cs.quality.usable or not rows or int(rows[-1][0]) != last:
                continue
            if is_token(symbol):
                rows = sessions(rows)
            base = None if is_token(symbol) and broken(rows) else await asyncio.to_thread(prepare, rows)
            self._base[symbol] = (last, base)
            self._ends[symbol] = [forming[2], forming[3]] if int(forming[0]) == last + self._span else [-math.inf, math.inf]

    def known(self, symbol: str) -> bool:
        return self._base.get(symbol, (0, None))[1] is not None

    def read(self, symbol: str) -> dict | None:
        """Lectura con el precio de ahora, o None si falta historia o el precio es viejo."""
        last, base = self._base.get(symbol, (0, None))
        q = self._market.cached_quote(symbol)
        if base is None or not self._market.fresh(q) or self._market._clock() >= last + 3 * self._span:
            return None
        ends = self._ends[symbol]
        ends[0], ends[1] = max(ends[0], q.last), min(ends[1], q.last)
        up, down = base.at(q.last, *ends)
        return {"close": q.last, "move": base.move, "momentum": base.close / base.past - 1, "up": up, "down": down}
