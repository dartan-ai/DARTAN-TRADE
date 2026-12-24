import numpy as np
import pytest
from conftest import make_rows, set_price

from app.analysis.indicators import frame
from app.bot import live, model, rules
from app.strategies.base import Table

HOUR = 3600
END = 1_800_000_000 // HOUR * HOUR
HAR = model.QUICK["1h"]["har"]


@pytest.mark.parametrize("seed", range(4))
def test_each_price_gives_the_same_as_the_whole_table(seed):
    rng = np.random.default_rng(seed)
    rows = make_rows(list(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 720)))), "1h", spread=0.01)
    for n in range(520, 720, 7):
        closed, now = rows[:n], list(rows[n])
        now[4] = float(rng.uniform(now[3], now[2]))
        t = Table(frame([*closed, now]))
        up, down = rules.conditions(t).iloc[-1], rules.down_conditions(t).iloc[-1]
        base = live.prepare(closed, HAR)
        assert base.at(now[4], now[2], now[3]) == ([k for k in rules.CHECKS if up[k]], [k for k in rules.CHECKS if down[k]])
    assert live.prepare(rows[:150], HAR) is None


def test_the_expected_move_follows_the_last_ones():
    calm, wild = (make_rows(list(100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, s, 400)))), "1h") for s in (0.002, 0.01))
    a, b = (live.prepare(r, HAR).move for r in (calm, wild))
    assert 0.002 < a < b / 2 < 0.2


@pytest.fixture
def market(ctx, provider, monkeypatch):
    now = [END + 10.0]
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])
    data = {s: make_rows(list(100 * np.exp(np.cumsum(np.random.default_rng(i).normal(0.0005, 0.006, 700)))), "1h", end=END, spread=0.001) for i, s in enumerate(("BTC/USD", "ETH/USD"))}

    async def at(t: float) -> live.Sight:
        now[0] = t
        for s, rows in data.items():
            provider.candles[(s, "1h")] = [r for r in rows if r[0] <= t]
            await set_price(ctx, provider, s, next(r for r in reversed(rows) if r[0] + HOUR <= t)[4])
        ctx.market._candles.clear()
        sight = ctx.sights["1h"]
        sight._tried.clear()
        await sight.refresh()
        sight.look()
        return sight

    at.data, at.now = data, now
    return at


async def test_it_sees_the_same_as_the_study(market):
    sight = await market(END + 10.0)
    c = [r[4] for r in market.data["ETH/USD"]]
    s = sight.now["ETH/USD"].snap
    assert (s.price, s.short, s.long) == pytest.approx((c[-1], c[-1] / c[-7] - 1, c[-1] / c[-43] - 1)) and s.momentum == pytest.approx(c[-1] / c[-29] - 1)
    for side, x in sight.now["ETH/USD"].expected.items():
        assert (x is None) == (len(s.checks(side)) < 2) and (x is None or -0.1 < x < 0.1)


async def test_it_does_not_look_at_what_has_not_happened(market):
    at = END - 5 * HOUR
    before = (await market(at + 10.0)).now["ETH/USD"]
    market.data["ETH/USD"] = [r if r[0] + HOUR <= at else [r[0], *(9.0,) * 5] for r in market.data["ETH/USD"]]
    sight = await market(at + 10.0)
    sight._coins.clear()
    assert (await market(at + 10.0)).now["ETH/USD"].expected == before.expected


async def test_it_forgets_old_prices(market):
    sight = await market(END + 10.0)
    assert set(sight.current()) == {"BTC/USD", "ETH/USD"}
    market.now[0] += 60
    sight.look()
    assert sight.current() == {}
