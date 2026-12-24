"""Contrato que debe cumplir cualquier fuente de datos de mercado.

El resto de la aplicación solo conoce estos tipos. Añadir acciones o forex consiste en
escribir otro adaptador, sin tocar análisis, señales ni simulación.
"""

import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass, field

MAX_MARK_SPREAD = 1.0  # % a partir del cual el punto medio deja de ser representativo
Row = list[float]  # [segundos_unix, apertura, máximo, mínimo, cierre, volumen]


@dataclass(slots=True)
class Quote:
    symbol: str  # símbolo interno, p. ej. BTC/USD
    provider: str
    market: str  # mercado real consultado, p. ej. BTC/USDT en Binance
    last: float
    bid: float | None = None
    ask: float | None = None
    change_pct: float | None = None
    change_basis: str = "24h"  # "24h" o "utc_day"
    high: float | None = None
    low: float | None = None
    base_volume: float | None = None
    quote_volume: float | None = None
    simulated: bool = False
    received_at: float = field(default_factory=time.time)
    change_at: float = field(default_factory=time.time)  # cuándo publicó el proveedor la variación

    @property
    def spread_pct(self) -> float | None:
        if not self.bid or not self.ask or self.ask < self.bid:
            return None
        return (self.ask - self.bid) / ((self.ask + self.bid) / 2) * 100

    @property
    def mark(self) -> float:
        """Precio en vivo: punto medio entre compra y venta.

        La última operación puede tener medio minuto en mercados tranquilos, mientras que las ofertas cambian cada
        segundo. Con el libro vacío o muy abierto el punto medio no significa nada y se usa la última operación.
        """
        spread = self.spread_pct
        return self.last if spread is None or spread > MAX_MARK_SPREAD else (self.bid + self.ask) / 2

    def as_dict(self) -> dict:
        return {**asdict(self), "spread_pct": self.spread_pct, "mark": self.mark}


@dataclass(slots=True)
class OrderBook:
    provider: str
    market: str
    bids: list[tuple[float, float]]
    asks: list[tuple[float, float]]
    simulated: bool = False
    received_at: float = field(default_factory=time.time)


class ProviderError(Exception):
    """Fallo de red, límite de peticiones o respuesta inválida del proveedor."""


class MarketDataProvider(ABC):
    name: str
    label: str
    simulated: bool = False
    crypto: bool = True  # False: no cuenta en el resumen ni en la lista de criptomonedas
    closed: frozenset[str] = frozenset()  # símbolos con precio cuyo mercado no admite órdenes ahora mismo
    long_history: bool = False  # admite `fetch_history` a cualquier fecha

    @abstractmethod
    async def start(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    @abstractmethod
    async def symbols(self) -> dict[str, str]:
        """Símbolo interno → mercado del proveedor, solo de mercados activos."""

    def market_name(self, symbol: str) -> str:
        """Nombre con el que se guardan sus velas, sin consultar la red."""
        return symbol

    @abstractmethod
    async def fetch_candles(self, symbol: str, timeframe: str, limit: int) -> list[Row]: ...

    async def fetch_history(self, symbol: str, timeframe: str, start: int, end: int) -> list[Row]:
        """Una página de velas desde `start`. Vacía si no hay más antes de `end`."""
        raise ProviderError(f"{self.label} no ofrece histórico largo")

    @abstractmethod
    async def fetch_quotes(self, symbols: list[str] | None = None) -> dict[str, Quote]: ...

    @abstractmethod
    async def fetch_order_book(self, symbol: str, depth: int = 50) -> OrderBook: ...

    @abstractmethod
    def stream_quotes(self, symbols: list[str]) -> AsyncIterator[list[Quote]]:
        """Precios por WebSocket. Lanza ProviderError al perder la conexión."""
