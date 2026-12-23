"""Contrato de una estrategia: parámetros con límites y reglas calculadas sobre velas cerradas."""

from collections.abc import Callable
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from app.analysis import indicators as ta
from app.core.errors import DartanError

Params = dict[str, float]


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    default: float
    min: float
    max: float
    step: float = 1
    grid: tuple[float, ...] = ()  # valores que prueba la optimización
    hint: str = ""

    @property
    def integer(self) -> bool:
        return float(self.step).is_integer()


class Table:
    """Velas e indicadores con memoria: la optimización pide muchas veces la misma media."""

    def __init__(self, df: pd.DataFrame) -> None:
        self.df = df
        self._memo: dict[tuple, pd.Series] = {}

    def _get(self, key: tuple, fn: Callable[[], pd.Series]) -> pd.Series:
        if key not in self._memo:
            self._memo[key] = fn()
        return self._memo[key]

    @property
    def close(self) -> pd.Series:
        return self.df["close"]

    def ema(self, n: float) -> pd.Series:
        return self._get(("ema", n), lambda: ta.ema(self.close, int(n)))

    def rsi(self) -> pd.Series:
        return self._get(("rsi",), lambda: ta.rsi(self.close))

    def atr(self) -> pd.Series:
        return self._get(("atr",), lambda: ta.atr(self.df))

    def adx(self) -> pd.Series:
        return self._get(("adx",), lambda: ta.adx(self.df)["adx"])

    def macd_hist(self) -> pd.Series:
        return self._get(("macd",), lambda: ta.macd(self.close)["hist"])

    def highest(self, n: float) -> pd.Series:
        """Máximo de las n velas ANTERIORES, sin la actual."""
        return self._get(("high", n), lambda: self.df["high"].rolling(int(n)).max().shift())

    def lowest(self, n: float) -> pd.Series:
        return self._get(("low", n), lambda: self.df["low"].rolling(int(n)).min().shift())

    def volume_mean(self, n: int = 20) -> pd.Series:
        return self._get(("vol", n), lambda: self.df["volume"].rolling(n).mean().shift())

    def band(self, k: float, n: int = 20) -> pd.Series:
        return self._get(("bb", k, n), lambda: ta.bollinger(self.close, n, k)["lower"])

    def sma(self, n: float) -> pd.Series:
        return self._get(("sma", n), lambda: ta.sma(self.close, int(n)))

    def fast_rsi(self, n: float) -> pd.Series:
        return self._get(("rsi", n), lambda: ta.rsi(self.close, int(n)))

    def supertrend(self, k: float) -> pd.Series:
        return self._get(("super", k), lambda: ta.supertrend(self.df, 10, k))

    def band_width(self, n: int = 20) -> pd.Series:
        return self._get(("width", n), lambda: ta.bollinger(self.close, n)["width"])

    def quietest(self, n: float) -> pd.Series:
        """Anchura mínima de las bandas en las n velas anteriores, sin la actual."""
        return self._get(("quiet", n), lambda: self.band_width().rolling(int(n)).min().shift())

    def vwap(self) -> pd.Series:
        tf = int(self.df["time"].diff().min())
        return self._get(("vwap",), lambda: ta.vwap(self.df, tf))


Rules = Callable[[Table, Params], tuple[pd.Series, pd.Series]]


@dataclass(frozen=True)
class Strategy:
    key: str
    name: str
    summary: str
    entry: str
    exit: str
    fits: str  # en qué mercado tiene sentido
    params: tuple[Param, ...]
    rules: Rules | None  # None: la confluencia, que necesita varias temporalidades
    timeframes: tuple[str, ...] = ("15m", "30m", "1h", "4h", "1d")
    ordered: tuple[tuple[str, str], ...] = field(default=())  # pares (menor, mayor)

    def defaults(self) -> Params:
        return {p.key: p.default for p in self.params}

    def validate(self, given: dict[str, float] | None) -> Params:
        given = given or {}
        known = {p.key: p for p in self.params}
        if extra := given.keys() - known.keys():
            raise DartanError(f"{self.name} no tiene el parámetro {', '.join(sorted(extra))}")
        out = self.defaults()
        for key, value in given.items():
            p = known[key]
            if not p.min <= value <= p.max:
                raise DartanError(f"{self.name}: «{p.label}» debe estar entre {p.min:g} y {p.max:g}")
            if p.integer and not float(value).is_integer():
                raise DartanError(f"{self.name}: «{p.label}» debe ser un número entero")
            out[key] = int(value) if p.integer else float(value)
        if not self.coherent(out):
            low, high = next((a, b) for a, b in self.ordered if out[a] >= out[b])
            raise DartanError(f"{self.name}: «{known[low].label}» debe ser menor que «{known[high].label}»")
        return out

    def coherent(self, p: Params) -> bool:
        return all(p[a] < p[b] for a, b in self.ordered)

    def variants(self, fixed: Params) -> list[Params]:
        """Combinaciones de la rejilla. Los parámetros sin rejilla conservan el valor elegido."""
        combos = [dict(fixed)]
        for p in self.params:
            if p.grid:
                combos = [{**c, p.key: v} for c in combos for v in p.grid]
        return [c for c in combos if self.coherent(c)]

    def signals(self, table: Table, params: Params) -> tuple[np.ndarray, np.ndarray]:
        """Entradas y salidas por vela. Solo cuentan a partir del cierre de esa vela."""
        if self.rules is None:
            raise DartanError(f"{self.name} no se calcula con una sola tabla")
        entry, leave = self.rules(table, params)
        return entry.to_numpy(dtype=bool), leave.to_numpy(dtype=bool)

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "summary": self.summary,
            "entry": self.entry,
            "exit": self.exit,
            "fits": self.fits,
            "timeframes": self.timeframes,
            "variants": len(self.variants(self.defaults())),
            "params": [{**asdict(p), "integer": p.integer} for p in self.params],
        }


def turns_true(cond: pd.Series, known: pd.Series) -> pd.Series:
    """La condición se cumple en esta vela y no en la anterior, con ambas ya calculables."""
    return cond & ~cond.shift(fill_value=True) & known.shift().notna()
