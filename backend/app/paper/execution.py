"""Modelo de ejecución: recorre el libro de órdenes real y añade deslizamiento y comisión."""

from dataclasses import dataclass
from decimal import Decimal

from app.core.errors import DartanError
from app.providers.base import OrderBook

D = Decimal


@dataclass(frozen=True)
class Fill:
    price: Decimal  # precio medio con deslizamiento
    reference: Decimal  # punto medio del libro
    fee: Decimal
    levels: int

    def cost_pct(self) -> float:
        """Coste de cruzar el spread, consumir profundidad y deslizamiento, sin comisión."""
        return float(abs(self.price / self.reference - 1) * 100)


def simulate_fill(book: OrderBook, side: str, qty: Decimal, fee_pct: float, slippage_bps: float) -> Fill:
    levels = book.asks if side == "buy" else book.bids
    remaining, spent, used = qty, D(0), 0
    for price, size in levels:
        take = min(remaining, D(str(size)))
        spent += take * D(str(price))
        remaining -= take
        used += 1
        if remaining <= 0:
            break
    if remaining > 0:
        raise DartanError(f"El libro visible de {book.market} no tiene liquidez para {qty.normalize():f} unidades")
    slip = D(str(slippage_bps)) / 10_000
    price = spent / qty * (1 + slip if side == "buy" else 1 - slip)
    mid = (D(str(book.bids[0][0])) + D(str(book.asks[0][0]))) / 2
    return Fill(price, mid, price * qty * D(str(fee_pct)) / 100, used)
