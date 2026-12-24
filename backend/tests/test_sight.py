import numpy as np
import pytest
from conftest import make_rows, set_price

from app.analysis.indicators import frame
from app.bot import forecast, live, rules, ways
from app.strategies.base import Table

BAR = live.BAR


@pytest.mark.parametrize("seed", range(4))
def test_each_price_gives_the_same_as_the_whole_table(seed):
    rng = np.random.default_rng(seed)
    rows = make_rows(list(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 720)))), "4h", spread=0.01)
    for n in range(520, 720, 7):
        closed, now = rows[:n], list(rows[n])
        now[4] = float(rng.uniform(now[3], now[2]))
        t = Table(frame([*closed, now]))
        up, down = rules.conditions(t).iloc[-1], rules.down_conditions(t).iloc[-1]
        base = live.prepare(closed)
        assert base.at(now[4], now[2], now[3]) == ([k for k in rules.CHECKS if up[k]], [k for k in rules.CHECKS if down[k]])
        assert base.move == rules.forecast(frame(closed)["close"])[-1]
    assert live.prepare(rows[:150]) is None


END = 1_800_000_000 // BAR * BAR


def coin(seed: int, drift: float = 0.0) -> tuple[list, list]:
    """Las mismas 600 velas de 4 horas y sus 2.400 de una hora."""
    rng = np.random.default_rng(seed)
    hours = make_rows(list(100 * np.exp(np.cumsum(rng.normal(drift, 0.006, 2400)))), "1h", end=END, spread=0.001)
    bars = [[int(g[0][0]), g[0][1], max(r[2] for r in g), min(r[3] for r in g), g[-1][4], 1.0] for g in (hours[i : i + 4] for i in range(0, 2400, 4))]
    return hours, bars


@pytest.fixture
def market(ctx, provider, monkeypatch):
    now = [END + 10.0]
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])
    data = {"BTC/USD": coin(1, 0.0004), "ETH/USD": coin(2, 0.0006)}

    async def at(t: float) -> None:
        now[0] = t
        for s, (hours, bars) in data.items():
            provider.candles[(s, "1h")] = [r for r in hours if r[0] <= t][-721:]
            provider.candles[(s, "4h")] = [r for r in bars if r[0] + BAR <= t][-720:]
            last = next(r for r in reversed(hours) if r[0] + 3600 <= t)
            await set_price(ctx, provider, s, last[4])
        ctx.market._candles.clear()
        await ctx.sight.refresh()
        ctx.sight.look()

    at.data, at.now = data, now
    return at


async def test_it_looks_at_the_same_as_the_tests_when_a_candle_closes(ctx, market, monkeypatch):
    await market(END + 10.0)
    b = ways.bars({s: d[1] for s, d in market.data.items()}, "BTC/USD", END)
    b.up[-2], b.down[-2] = 0, 0  # así cuenta como ocasión todo lo que cumple bastante, aunque ya lo cumpliera
    monkeypatch.setattr(live, "predict", lambda x: x)
    found = forecast.chances(b, len(b.close) - 1)
    assert found
    for c in found:
        snap, lead = (ctx.sight._coins[s].past[END] for s in (b.symbols[c.coin], "BTC/USD"))
        assert snap.price == b.close[-1, c.coin]
        seen = live.expected(snap, lead, c.side)
        for i, (x, y) in enumerate(zip(seen, c.seen, strict=True)):
            assert x == pytest.approx(y, rel=0.1 if i in (4, 8) else 1e-9), i  # la previsión de movimiento reaprende más a menudo


async def test_it_does_not_look_at_what_has_not_happened(ctx, market):
    at = END - 5 * 3600  # a mitad de una vela de 4 horas
    await market(at + 10.0)
    coin = ctx.sight._coins["ETH/USD"]
    assert coin.hour == at and sorted(coin.past) == [at - k * 3600 for k in (3, 2, 1, 0)] and max(coin.times) == at
    before = dict(coin.past)
    ctx.sight._tried.clear()
    ctx.sight._bases.clear()
    market.data["ETH/USD"] = (market.data["ETH/USD"][0], [r if r[0] + BAR <= at else [r[0], *(9.0,) * 5] for r in market.data["ETH/USD"][1]])
    await market(at + 3600 + 10.0)
    after = ctx.sight._coins["ETH/USD"].past
    assert all(after[t] == before[t] for t in after if t in before) and len(after) == 4


async def test_a_chance_has_to_last_four_hours(ctx, market, monkeypatch):
    good = {}
    monkeypatch.setattr(live, "expected", lambda own, lead, side: good.get(own.price, 0.02) if side > 0 else None)
    await market(END + 10.0)
    past = ctx.sight._coins["ETH/USD"].past
    n = ctx.sight.now["ETH/USD"]
    assert n.ready and n.hours == 4 and n.side == 1 and n.expected == 0.02
    good[past[END - 2 * 3600].price] = -0.01
    ctx.sight._held.clear()
    ctx.sight.look()
    n = ctx.sight.now["ETH/USD"]
    assert n.good and not n.ready and n.hours == 2


async def test_it_forgets_old_prices(ctx, market):
    await market(END + 10.0)
    assert set(ctx.sight.current()) == {"BTC/USD", "ETH/USD"}
    market.now[0] += 60
    ctx.sight.look()
    assert ctx.sight.current() == {}
