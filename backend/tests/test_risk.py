from dataclasses import replace
from decimal import Decimal as D

import pytest

from app.core.errors import DartanError
from app.paper.execution import simulate_fill
from app.providers.base import OrderBook
from app.risk.engine import Held, Limits, Order, State, breaker_for, check_order, loss_per_unit, position_size

LIMITS = Limits(0.5, 5, 60, 25, 40, 0.8, 2, 10)
FLAT = State(D(10000), D(10000), D(10000), D(10000))


def failed(state, order, limits=LIMITS):
    return {c.code for c in check_order(state, limits, order) if not c.ok}


def order(qty="0.1", entry="1000", stop="970", target="1100"):
    return Order("BTC/USD", D(qty), D(entry), D(stop), D(target), 0.8)


def test_size_loses_exactly_the_risk_budget_including_fees():
    qty, by = position_size(FLAT, LIMITS, "BTC/USD", D(1000), D(900), 0.8)
    assert by == "riesgo por operación"
    loss = qty * loss_per_unit(D(1000), D(900), 0.8)
    assert D("49.5") < loss <= D(50)
    # Sin comisiones habría comprado más: el coste cuenta como riesgo.
    assert qty < position_size(FLAT, LIMITS, "BTC/USD", D(1000), D(900), 0)[0]


def test_tight_stop_is_capped_by_exposure():
    qty, by = position_size(FLAT, LIMITS, "BTC/USD", D(1000), D(999), 0)
    assert by == "exposición por activo" and qty * 1000 <= 2500


@pytest.mark.parametrize("stop", [D(1000), D(1200)])
def test_no_size_without_a_valid_stop(stop):
    assert position_size(FLAT, LIMITS, "BTC/USD", D(1000), stop, 0.8)[0] == 0


def test_automatic_size_always_passes_its_own_checks():
    for stop in ("500", "900", "980", "999"):
        qty, _ = position_size(FLAT, LIMITS, "BTC/USD", D(1000), D(stop), 0.8, 5)
        assert failed(FLAT, Order("BTC/USD", qty, D(1000), D(stop), None, 0.8, 5)) == set()


def test_each_limit_blocks():
    assert failed(FLAT, order()) == set()
    assert "risk" in failed(FLAT, order(qty="2"))
    assert {"stop", "risk"} <= failed(FLAT, order(stop="1000"))
    assert "target" in failed(FLAT, order(target="990"))
    assert failed(replace(FLAT, kill_switch=True), order()) == {"kill_switch"}
    assert failed(replace(FLAT, breaker_reason="x"), order()) == {"breaker"}
    assert failed(replace(FLAT, prices_reliable=False), order()) == {"prices"}
    assert failed(replace(FLAT, cash=D(100)), order()) == {"cash"}
    assert failed(replace(FLAT, day_start_equity=D(10300)), order()) == {"daily"}
    assert failed(replace(FLAT, peak_equity=D(12000)), order()) == {"drawdown"}
    assert failed(replace(FLAT, positions=[Held("BTC/USD", D(10), 1.0)]), order()) == {"duplicate"}
    five = [Held(f"A{i}/USD", D(1), 0.0) for i in range(5)]
    assert failed(replace(FLAT, positions=five), order()) == {"positions"}


def test_correlated_exposure_and_unknown_correlation():
    def held(corr):
        return replace(FLAT, positions=[Held("ETH/USD", D(3950), corr)])

    assert failed(held(0.95), order()) == {"correlation"}
    assert failed(held(None), order()) == {"correlation"}  # sin datos se asume correlación
    assert failed(held(0.1), order()) == set()


def test_breaker_kinds():
    assert breaker_for(FLAT, LIMITS) is None
    assert breaker_for(replace(FLAT, day_start_equity=D(10250)), LIMITS)[1] is False
    assert breaker_for(replace(FLAT, peak_equity=D(11200)), LIMITS)[1] is True


def test_fill_walks_the_book():
    book = OrderBook("x", "BTC/USD", [(99, 1), (98, 5)], [(101, 1), (103, 1)])
    buy = simulate_fill(book, "buy", D(2), 1, 0)
    assert (buy.price, buy.reference, buy.fee, buy.levels) == (D(102), D(100), D("2.04"), 2)
    sell = simulate_fill(book, "sell", D(2), 0, 100)
    assert sell.price == D("98.5") * D("0.99")
    with pytest.raises(DartanError, match="liquidez"):
        simulate_fill(book, "buy", D(3), 1, 0)
