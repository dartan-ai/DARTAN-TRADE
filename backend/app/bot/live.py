"""Lo que ve la IA en cada momento, con la vela de 4 horas a medias y el último precio.

Las velas cerradas se preparan una vez. Después, cada precio nuevo da las mismas condiciones que calcularía la tabla
entera, pero en microsegundos: por eso los bots pueden decidir cada segundo. Lo comparten los cuatro bots de la IA.
"""

import asyncio
import bisect
import math
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.analysis.indicators import atr, frame, supertrend_state
from app.bot import rules
from app.bot.model import LEAST, predict, vector
from app.core.clock import TF_SECONDS
from app.core.errors import DartanError
from app.market.history import HistoryService
from app.market.service import MarketService
from app.strategies.base import Table

RETRY = 60  # segundos entre intentos si faltan las velas
HOUR, BAR, DAY = 3600, TF_SECONDS["4h"], TF_SECONDS["1d"]
SINCE = 1_577_836_800  # 1/1/2020: la previsión de movimiento aprende desde aquí, como en las pruebas
HOLD = 4  # horas seguidas que tiene que aguantar una ocasión para entrar, o faltar para salir
SETTLE = 5  # segundos para que Kraken publique la vela recién cerrada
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


def prepare(rows: list, closes: pd.Series | None = None) -> Base | None:
    """`closes`: todos los cierres que se conocen, para la previsión. None si no hay historia suficiente."""
    if len(rows) < LONG + 1:
        return None
    t = Table(frame(rows))
    move = float(rules.forecast(t.close if closes is None else closes)[-1])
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


@dataclass(frozen=True)
class Snap:
    """Cómo está una criptomoneda en un momento."""

    price: float
    up: list[str]
    down: list[str]
    move: float  # cuánto suele moverse en una semana, según la previsión
    momentum: float
    day: float  # cambio en 24 horas
    week: float

    def checks(self, side: int) -> list[str]:
        return self.up if side > 0 else self.down


@dataclass(frozen=True)
class Now:
    """Lo que la IA opina ahora de una criptomoneda en la dirección que mejor ve."""

    snap: Snap
    side: int
    expected: float  # lo que espera ganar de media, en tanto por uno, sin apalancar y con costes
    hours: int  # horas seguidas que lleva valiendo la pena, hasta HOLD
    good: bool  # vale la pena en este segundo
    over: dict[int, bool]  # si el movimiento en cada dirección se ha acabado

    @property
    def ready(self) -> bool:
        return self.good and self.hours >= HOLD


@dataclass
class _Coin:
    hour: int  # última hora cerrada que incluye
    base: Base  # todo lo cerrado antes de la vela de 4 horas en marcha
    start: int
    high: float
    low: float
    times: list[int]  # cierres de cada hora, para medir los cambios de 24 horas y 7 días
    closes: list[float]
    past: dict[int, Snap]  # cómo estaba al cerrar cada una de las últimas HOLD horas

    def change(self, price: float, at: float, back: int) -> float:
        i = bisect.bisect_right(self.times, at - back) - 1
        return price / self.closes[i] - 1 if i >= 0 else math.nan


def expected(own: Snap, lead: Snap, side: int) -> float | None:
    """Lo que espera ganar, o None si no hay ocasión o falta un dato."""
    if len(own.checks(side)) < LEAST:
        return None
    x = vector(
        side, len(own.checks(side)), len(own.checks(-side)), own.momentum, own.move, len(lead.checks(side)), len(lead.checks(-side)), lead.momentum, lead.move,
        own.day, own.week, lead.day,
    )  # fmt: skip
    return predict(x) if all(map(math.isfinite, x)) else None


class Sight:
    def __init__(self, market: MarketService, history: HistoryService, currency: str) -> None:
        self._market, self._history, self._currency = market, history, currency
        self._coins: dict[str, _Coin] = {}
        self._bases: dict[str, dict[int, Base | None]] = {}
        self._tried: dict[str, float] = {}
        self._held: dict[tuple[str, int, int], bool] = {}  # si valía la pena al cerrar cada hora
        self.at = 0.0  # última mirada con datos
        self.now: dict[str, Now] = {}

    @property
    def leader(self) -> str:
        return f"{rules.LEADER}/{self._currency}"

    async def symbols(self) -> list[str]:
        offered = await self._market.symbols()
        return [s for s in (f"{b}/{self._currency}" for b in rules.BASES) if s in offered]

    # ---- velas cerradas ------------------------------------------------------------------
    async def refresh(self) -> None:
        """Cada hora incorpora lo que ha cerrado. Mientras llega se sigue con lo anterior."""
        for symbol in await self.symbols():
            clock = self._market._clock()
            hour = int(clock) // HOUR * HOUR
            known = self._coins.get(symbol)
            if (known and known.hour == hour) or clock - hour < SETTLE or clock - self._tried.get(symbol, 0) < RETRY:
                continue
            self._tried[symbol] = clock
            try:
                hours, bars = [await self._market.candles(symbol, tf, closed_only=True) for tf in ("1h", "4h")]
            except DartanError:
                continue
            h, b = hours.closed(clock), bars.closed(clock)
            start = hour // BAR * BAR
            if not (hours.quality.usable and bars.quality.usable and h and b) or int(h[-1][0]) != hour - HOUR or int(b[-1][0]) != start - BAR:
                continue
            closes = None
            if start not in self._bases.get(symbol, {}):  # solo al cerrar cada vela de 4 horas; la primera vez descarga años de velas
                try:
                    closes = (await self._history.load(symbol, "4h", SINCE, start)).rows
                except DartanError:
                    continue
                if not closes or int(closes[-1][0]) != start - BAR:
                    continue
            forming = hours.rows[-1] if int(hours.rows[-1][0]) == hour else None
            if coin := await asyncio.to_thread(self._build, symbol, hour, start, h, b, forming, closes):
                self._coins[symbol] = coin
                self._held = {k: v for k, v in self._held.items() if k[0] != symbol or k[1] > hour - HOLD * HOUR}

    def _build(self, symbol: str, hour: int, start: int, h: list, b: list, forming: list | None, long: list | None) -> _Coin | None:
        """`long`: las velas de 4 horas de todos estos años. Hacen falta cuando cambia la vela en marcha."""
        old = self._bases.get(symbol, {})
        bases = {s: old[s] if s in old else prepare([r for r in b if r[0] < s], pd.Series([float(r[4]) for r in long if r[0] < s])) for s in (start, start - BAR)}
        self._bases[symbol] = bases
        if bases[start] is None or bases[start - BAR] is None:
            return None
        inside = [r for r in (*h, forming) if r and r[0] >= start]
        coin = _Coin(
            hour, bases[start], start, max((r[2] for r in inside), default=-math.inf), min((r[3] for r in inside), default=math.inf),
            [int(r[0]) + HOUR for r in h], [float(r[4]) for r in h], {},
        )  # fmt: skip
        for t in range(hour - (HOLD - 1) * HOUR, hour + 1, HOUR):
            first = (t - 1) // BAR * BAR
            rows = [r for r in h if first <= r[0] < t]
            if not rows:
                return None
            price = float(rows[-1][4])
            up, down = bases[first].at(price, max(r[2] for r in rows), min(r[3] for r in rows))
            known = bases[start] if t == start else bases[first]  # al cerrar la vela ya cuenta su propio movimiento
            coin.past[t] = Snap(price, up, down, known.move, known.close / known.past - 1, coin.change(price, t, DAY), coin.change(price, t, 7 * DAY))
        return coin

    # ---- ahora ------------------------------------------------------------------------------
    def _snap(self, symbol: str) -> Snap | None:
        """Con el precio de ahora mismo, o None si es viejo o faltan velas."""
        coin, q, clock = self._coins.get(symbol), self._market.cached_quote(symbol), self._market._clock()
        if coin is None or not self._market.fresh(q) or clock >= coin.hour + 3 * HOUR:
            return None
        coin.high, coin.low = max(coin.high, q.last), min(coin.low, q.last)
        up, down = coin.base.at(q.last, coin.high, coin.low)
        return Snap(q.last, up, down, coin.base.move, coin.base.close / coin.base.past - 1, coin.change(q.last, clock, DAY), coin.change(q.last, clock, 7 * DAY))

    def _good(self, symbol: str, t: int, side: int) -> bool:
        """Si al cerrar la hora `t` esperaba ganar."""
        key = (symbol, t, side)
        if key not in self._held:
            lead = self._coins[self.leader].past.get(t)
            if lead is None:
                return False
            self._held[key] = (expected(self._coins[symbol].past[t], lead, side) or -1) > 0
        return self._held[key]

    def look(self) -> None:
        """Cada segundo: qué opina de cada una."""
        if (lead := self._snap(self.leader)) is None:
            return
        out = {}
        for symbol, coin in self._coins.items():
            if (snap := self._snap(symbol)) is None:
                continue
            hours = sorted(coin.past, reverse=True)

            def streak(side: int, symbol: str = symbol, hours: list[int] = hours) -> int:
                return next((n for n, t in enumerate(hours) if not self._good(symbol, t, side)), len(hours))

            value = {side: expected(snap, lead, side) for side in (1, -1)}
            side = max((1, -1), key=lambda s: (value[s] is not None, value[s] or 0.0, len(snap.checks(s))))
            over = {s: all(len(p.checks(s)) <= rules.LEAVE for p in (*coin.past.values(), snap)) for s in (1, -1)}
            out[symbol] = Now(snap, side, value[side] if value[side] is not None else math.nan, streak(side), (value[side] or -1) > 0, over)
        self.now, self.at = out, self._market._clock()

    def current(self) -> dict[str, Now]:
        """Nada si se ha quedado viejo."""
        return self.now if self._market._clock() - self.at < 30 else {}
