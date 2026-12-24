"""Lo que ve la IA en cada momento, con la vela a medias y el último precio.

Las velas cerradas se preparan una vez. Después, cada precio nuevo da las mismas condiciones que calcularía la tabla
entera, pero en microsegundos: por eso los bots pueden decidir cada segundo. Lo comparten los bots de la IA.
"""

import asyncio
import bisect
import math
import time
from dataclasses import dataclass

import numpy as np

from app.analysis.indicators import atr, frame, supertrend_state
from app.bot import rules
from app.bot.model import LEAST, QUICK, predict, vector
from app.core.clock import TF_SECONDS
from app.core.errors import DartanError
from app.market.service import MarketService
from app.strategies.base import Table

RETRY = 20  # segundos entre intentos si faltan las velas
HOUR, DAY = 3600, TF_SECONDS["1d"]
SETTLE = 2  # segundos para que Kraken publique la vela recién cerrada
FAST, SLOW, LONG, MEAN, ATR = 21, 50, 200, 100, 10
SPAN = 42  # velas que abarca la previsión de movimiento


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


def move(closes: np.ndarray, har: list[float]) -> float:
    """Cuánto suele moverse en las próximas 42 velas, según lo que se ha movido en las últimas 42 y 210."""
    if len(closes) < 5 * SPAN + 1:
        return math.nan
    r2 = np.diff(np.log(closes[-5 * SPAN - 1 :])) ** 2
    short, long = (max(math.sqrt(r2[-k * SPAN :].sum() / k), 1e-6) for k in (1, 5))
    return math.exp(har[0] + har[1] * math.log(short) + har[2] * math.log(long))


def prepare(rows: list, har: list[float]) -> Base | None:
    """None si no hay historia suficiente."""
    if len(rows) < 5 * SPAN + 1:
        return None
    t = Table(frame(rows))
    c, high, low = (t.df[k].to_numpy(float) for k in ("close", "high", "low"))

    def crossed(up: bool) -> bool:
        """Si lo último que hizo fue salir por ese lado."""
        out = np.flatnonzero((t.close > t.highest(20)) if up else (t.close < t.lowest(20)))
        back = np.flatnonzero((t.close < t.lowest(10)) if up else (t.close > t.highest(10)))
        return len(out) > 0 and (len(back) == 0 or out[-1] > back[-1])

    _, band_low, band_high, above = supertrend_state(t.df, ATR, 3)
    return Base(
        close=c[-1], move=move(c, har), past=c[-rules.MOMENTUM - 1], emas=tuple(float(t.ema(n).iloc[-1]) for n in (FAST, SLOW, LONG)), total=float(c[-MEAN + 1 :].sum()),
        high20=high[-20:].max(), low20=low[-20:].min(), high10=high[-10:].max(), low10=low[-10:].min(), risen=crossed(True), fallen=crossed(False),
        atr=float(atr(t.df, ATR).iloc[-1]), band_low=band_low, band_high=band_high, above=above,
    )  # fmt: skip


@dataclass(frozen=True)
class Snap:
    """Cómo está una criptomoneda en un momento."""

    price: float
    up: list[str]
    down: list[str]
    move: float  # cuánto suele moverse, según la previsión
    momentum: float
    short: float  # cambio en 6 velas
    long: float  # cambio en 42 velas

    def checks(self, side: int) -> list[str]:
        return self.up if side > 0 else self.down


@dataclass(frozen=True)
class Now:
    """Lo que la IA opina ahora de una criptomoneda en cada dirección."""

    snap: Snap
    expected: dict[int, float | None]  # lo que espera ganar de media, en tanto por uno, sin apalancar y con costes

    def over(self, side: int) -> bool:
        return len(self.snap.checks(side)) <= rules.LEAVE


@dataclass
class _Coin:
    start: int  # apertura de la vela en marcha
    base: Base
    high: float
    low: float
    times: list[int]  # cierre de cada vela
    closes: list[float]

    def change(self, price: float, at: float, back: int) -> float:
        i = bisect.bisect_right(self.times, at - back) - 1
        return price / self.closes[i] - 1 if i >= 0 else math.nan


def expected(own: Snap, lead: Snap, side: int, model: dict) -> float | None:
    """Lo que espera ganar, o None si no hay ocasión o falta un dato."""
    if len(own.checks(side)) < LEAST:
        return None
    x = vector(
        side, len(own.checks(side)), len(own.checks(-side)), own.momentum, own.move, len(lead.checks(side)), len(lead.checks(-side)), lead.momentum, lead.move,
        own.short, own.long, lead.short,
    )  # fmt: skip
    return predict(x, model) if all(map(math.isfinite, x)) else None


class Sight:
    """Mira las 12 criptomonedas en velas de un tamaño, con la que está a medias incluida."""

    def __init__(self, market: MarketService, currency: str, timeframe: str) -> None:
        self._market, self._currency, self.timeframe, self._size = market, currency, timeframe, TF_SECONDS[timeframe]
        self.model = QUICK[timeframe]
        self._coins: dict[str, _Coin] = {}
        self._tried: dict[str, float] = {}
        self.at = 0.0  # última mirada con datos
        self.now: dict[str, Now] = {}

    @property
    def leader(self) -> str:
        return f"{rules.LEADER}/{self._currency}"

    async def symbols(self) -> list[str]:
        offered = await self._market.symbols()
        return [s for s in (f"{b}/{self._currency}" for b in rules.BASES) if s in offered]

    async def refresh(self) -> None:
        """Incorpora cada vela que cierra. Mientras llega se sigue con lo anterior."""
        for symbol in await self.symbols():
            clock, size = self._market._clock(), self._size
            start, known = int(clock) // size * size, self._coins.get(symbol)
            if (known and known.start == start) or clock - start < SETTLE or clock - self._tried.get(symbol, 0) < RETRY:
                continue
            self._tried[symbol] = clock
            try:
                cs = await self._market.candles(symbol, self.timeframe, closed_only=True)
            except DartanError:
                continue
            rows = cs.closed(clock)
            if not cs.quality.usable or not rows or int(rows[-1][0]) != start - size:
                continue
            if base := await asyncio.to_thread(prepare, rows, self.model["har"]):
                half = [r for r in cs.rows if int(r[0]) == start]
                self._coins[symbol] = _Coin(start, base, half[0][2] if half else -math.inf, half[0][3] if half else math.inf, [int(r[0]) + size for r in rows], [float(r[4]) for r in rows])

    def _snap(self, symbol: str) -> Snap | None:
        """Con el precio de ahora mismo, o None si es viejo o faltan velas."""
        coin, q, clock = self._coins.get(symbol), self._market.cached_quote(symbol), self._market._clock()
        if coin is None or not self._market.fresh(q) or clock >= coin.start + 2 * self._size:
            return None
        coin.high, coin.low = max(coin.high, q.last), min(coin.low, q.last)
        up, down = coin.base.at(q.last, coin.high, coin.low)
        return Snap(q.last, up, down, coin.base.move, coin.base.close / coin.base.past - 1, coin.change(q.last, clock, 6 * self._size), coin.change(q.last, clock, SPAN * self._size))

    def look(self) -> None:
        """Cada segundo: qué espera de cada una."""
        if (lead := self._snap(self.leader)) is None:
            return
        snaps = {s: snap for s in self._coins if (snap := self._snap(s)) is not None}
        self.now = {s: Now(snap, {side: expected(snap, lead, side, self.model) for side in (1, -1)}) for s, snap in snaps.items()}
        self.at = self._market._clock()

    def current(self) -> dict[str, Now]:
        """Nada si se ha quedado viejo."""
        return self.now if self._market._clock() - self.at < 30 else {}
