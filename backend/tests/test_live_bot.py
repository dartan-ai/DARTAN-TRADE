import numpy as np
import pytest
from conftest import make_rows, set_price

from app.analysis.indicators import frame
from app.bot import live, rules
from app.strategies.base import Table


@pytest.mark.parametrize("seed", range(4))
def test_each_price_gives_the_same_as_the_whole_table(seed):
    rng = np.random.default_rng(seed)
    rows = make_rows(list(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 720)))), "1h", spread=0.01)
    for n in range(520, 720, 7):
        closed, now = rows[:n], list(rows[n])
        now[4] = float(rng.uniform(now[3], now[2]))
        t = Table(frame([*closed, now]))
        up, down = rules.conditions(t).iloc[-1], rules.down_conditions(t).iloc[-1]
        base = live.prepare(closed)
        assert base.at(now[4], now[2], now[3]) == ([k for k in rules.CHECKS if up[k]], [k for k in rules.CHECKS if down[k]])
        assert base.move == rules.forecast(frame(closed)["close"])[-1]
    assert live.prepare(rows[:150]) is None


@pytest.fixture
def candles(ctx, provider, monkeypatch):
    friday = 1_797_019_200 // 86400 * 86400
    while live.time.gmtime(friday).tm_wday != 4:
        friday += 86400
    last, span = friday + 12 * 3600, 4 * 3600
    clock = [last + span + 600.0]
    monkeypatch.setattr(ctx.market, "_clock", lambda: clock[0])
    close = 100 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, 720)))
    rows = [[last - (719 - i) * span, c, c * 1.001, c * 0.999, c, 1.0] for i, c in enumerate(close)]
    rows.append([last + span, close[-1], close[-1] * 1.2, close[-1] * 0.9, close[-1], 1.0])
    return clock, rows


async def test_it_reads_with_the_price_of_now_and_keeps_going_between_candles(ctx, provider, candles):
    clock, rows = candles
    provider.candles[("BTC/USD", "4h")] = rows
    eye = live.Live(ctx.market, "4h")
    await eye.refresh(["BTC/USD"])
    assert eye.read("BTC/USD") is None  # todavía no hay precio
    price = rows[-1][1]
    await set_price(ctx, provider, "BTC/USD", price)
    r = eye.read("BTC/USD")
    assert r["close"] == price and (r["up"], r["down"]) == live.prepare(rows[:-1]).at(price, price * 1.2, price * 0.9)
    clock[0] += 4 * 3600  # ha cerrado otra vela y Kraken aún no la da: sigue con lo que tiene
    await eye.refresh(["BTC/USD"])
    await set_price(ctx, provider, "BTC/USD", price)
    assert eye.read("BTC/USD") is not None
    clock[0] += 8 * 3600
    await set_price(ctx, provider, "BTC/USD", price)
    assert eye.read("BTC/USD") is None


async def test_stocks_use_working_days_and_skip_false_jumps(ctx, provider, candles):
    _, rows = candles
    jump = [[r[0], *(x * 10 for x in r[1:5]), 1.0] if i > 700 else r for i, r in enumerate(rows)]
    provider.candles |= {("SPYx/USD", "4h"): rows, ("NVDAx/USD", "4h"): jump, ("ANTx/USD", "4h"): rows[-200:]}
    provider.prices |= {f"{b}/USD": 100.0 for b in ("SPYx", "NVDAx", "ANTx")}
    eye = live.Live(ctx.market, "4h")
    await eye.refresh(["SPYx/USD", "NVDAx/USD", "ANTx/USD"])
    assert [eye.known(f"{b}/USD") for b in ("SPYx", "NVDAx", "ANTx")] == [True, False, False]
    assert eye._base["SPYx/USD"][1] == live.prepare([r for r in rows[:-1] if live.weekday(r[0])])


async def test_what_the_bots_watch_gets_live_prices(client, ctx, provider):
    provider.prices |= {"SPYx/USD": 700.0}
    assert "SPYx/USD" not in await ctx.live._followed()
    await client.put("/api/bot/goal", json={"enabled": True})
    assert {"BTC/USD", "ETH/USD", "SPYx/USD"} <= set(await ctx.live._followed())
