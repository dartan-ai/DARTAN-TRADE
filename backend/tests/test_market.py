import asyncio
import itertools
import time

import ccxt
import pytest
from conftest import FakeProvider, make_rows

from app.core.errors import MarketDataUnavailable
from app.market.service import BACKGROUND, MarketService
from app.market.validation import clean_candles
from app.providers.base import Quote
from app.providers.ccxt_provider import SPECS, CcxtProvider
from app.providers.simulated import SimulatedProvider

NOW = 1_800_000_000


def test_validation_rejects_impossible_rows_and_reports_gaps():
    rows = make_rows([10.0] * 100, end=NOW)
    del rows[50]
    rows += [rows[3], [rows[5][0], 10, 5, 9, 10, 1], [NOW + 9999, 1, 1, 1, 1, 1], [rows[7][0], None, 1, 1, 1, 1]]
    clean, q = clean_candles(rows[::-1], "1h", NOW)
    assert (len(clean), q.rejected, q.missing, q.stale) == (99, 3, 1, False)
    assert q.usable
    assert [r[0] for r in clean] == sorted(r[0] for r in clean)


def test_validation_flags_stale_series():
    _, q = clean_candles(make_rows([10.0] * 100, end=NOW - 4 * 3600), "1h", NOW)
    assert q.stale and not q.usable


async def test_failover_and_recovery():
    a, b = FakeProvider("a"), FakeProvider("b")
    m = MarketService([a, b])
    a.down = True
    assert (await m.candles("BTC/USD", "1h")).provider == "b"
    assert m.health["a"].ok is False and m.health["b"].ok
    m.health["a"].retry_at = 0
    a.down = False
    assert (await m.candles("BTC/USD", "4h")).provider == "a"
    assert m.health["a"].ok


async def test_all_down_uses_storage_marked_as_stale(ctx, provider):
    fresh = await ctx.market.candles("BTC/USD", "1h")
    provider.down = True
    ctx.market._candles.clear()
    stored = await ctx.market.candles("BTC/USD", "1h")
    assert stored.from_storage and stored.quality.stale and not stored.quality.usable
    assert len(stored.rows) == len(fresh.rows)
    with pytest.raises(MarketDataUnavailable):
        await ctx.market.candles("ETH/USD", "1h")


async def test_candles_are_cached(provider):
    m = MarketService([provider])
    await m.candles("BTC/USD", "1h")
    calls = provider.calls
    await m.candles("BTC/USD", "1h")
    assert provider.calls == calls


async def test_closed_candles_are_not_requested_again_until_the_next_close(provider):
    now = [time.time() // 3600 * 3600 + 60]
    m = MarketService([provider], clock=lambda: now[0])
    provider.candles[("BTC/USD", "1h")] = make_rows([10.0] * 100, end=now[0])
    await m.candles("BTC/USD", "1h", closed_only=True)
    calls = provider.calls
    now[0] += 3000
    await m.candles("BTC/USD", "1h", closed_only=True)
    assert provider.calls == calls and m.cached_candles("BTC/USD", "1h")
    now[0] += 3600
    assert m.cached_candles("BTC/USD", "1h") is None
    await m.candles("BTC/USD", "1h", closed_only=True)
    assert provider.calls > calls


async def test_background_requests_go_one_at_a_time_and_do_not_block_the_user():
    active, peak = 0, 0

    class Slow(FakeProvider):
        async def fetch_candles(self, *a):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.02)
            active -= 1
            return await super().fetch_candles(*a)

    m = MarketService([Slow()])

    async def background():
        BACKGROUND.set(True)
        await asyncio.gather(*(m.candles("BTC/USD", tf) for tf in ("5m", "15m", "30m", "1h", "4h")))

    task = asyncio.create_task(background())
    await asyncio.sleep(0.005)
    await m.candles("ETH/USD", "1h")
    assert not task.done()
    await task
    assert peak == 2


async def test_symbol_only_in_second_provider():
    a, b = FakeProvider("a", {"BTC/USD": 1.0}), FakeProvider("b", {"BNB/USD": 2.0})
    m = MarketService([a, b])
    assert (await m.candles("BNB/USD", "1h")).provider == "b"
    assert (await m.refresh_quotes(["BTC/USD", "BNB/USD"])).keys() == {"BTC/USD", "BNB/USD"}


def test_24h_change_survives_a_rest_quote_with_another_basis():
    m = MarketService([FakeProvider()])
    m.put_quotes([Quote("BTC/USD", "fake", "BTC/USD", 110, change_pct=10)])
    m.put_quotes([Quote("BTC/USD", "fake", "BTC/USD", 121, change_pct=-3, change_basis="utc_day")])
    q = m.quotes[("fake", "BTC/USD")]
    assert q.change_basis == "24h" and q.change_pct == pytest.approx(21)


async def test_24h_change_is_derived_from_candles_without_a_stream(provider):
    m = MarketService([provider])
    provider.candles[("BTC/USD", "15m")] = make_rows([100.0] * 150 + [130.0] * 50, "15m")
    await m.candles("BTC/USD", "15m")
    q = Quote("BTC/USD", "fake", "BTC/USD", 125, change_pct=-3, change_basis="utc_day")
    m.put_quotes([q])
    assert q.change_basis == "24h" and q.change_pct == pytest.approx(25)
    other = Quote("BTC/USD", "otro", "BTC/USDT", 125, change_pct=-3, change_basis="utc_day")
    m.put_quotes([other])
    assert other.change_basis == "utc_day"  # nunca con velas de otro proveedor


class FakeExchange:
    """Respuestas con la forma unificada de CCXT."""

    def __init__(self, quote):
        def market(sym, base, q, **kw):
            return {"symbol": sym, "base": base, "quote": q, "spot": True, "active": True, **kw}

        self.fail = False
        self.markets = {
            f"BTC/{quote}": market(f"BTC/{quote}", "BTC", quote),
            f"OLD/{quote}": market(f"OLD/{quote}", "OLD", quote, active=False),
            f"BTC/{quote}:{quote}": market(f"BTC/{quote}:{quote}", "BTC", quote, spot=False),
        }

    async def load_markets(self, reload=False):
        if self.fail:
            raise ccxt.NetworkError("sin red")
        return self.markets

    async def fetch_ohlcv(self, market, tf, limit):
        self.asked = (market, limit)
        return [[1_700_000_000_000, 1, 2, 0.5, 1.5, 10]]

    async def fetch_tickers(self, markets):
        return {
            m: {"symbol": m, "last": 5.0, "bid": 4.9, "ask": 5.1, "percentage": 2.0, "quoteVolume": 1.0}
            for m in markets
        }


async def test_binance_maps_usd_to_usdt_and_shows_the_real_market():
    ex = FakeExchange("USDT")
    p = CcxtProvider(SPECS["binance"], ex)
    assert await p.symbols() == {"BTC/USD": "BTC/USDT"}
    assert (await p.fetch_candles("BTC/USD", "1h", 5000))[0][0] == 1_700_000_000
    assert ex.asked == ("BTC/USDT", 1000)
    q = (await p.fetch_quotes(["BTC/USD"]))["BTC/USD"]
    assert (q.market, q.change_basis) == ("BTC/USDT", "24h")
    assert q.spread_pct == pytest.approx(4.0)


async def test_kraken_rest_change_is_labelled_as_utc_day():
    p = CcxtProvider(SPECS["kraken"], FakeExchange("USD"))
    assert (await p.fetch_quotes(["BTC/USD"]))["BTC/USD"].change_basis == "utc_day"


async def test_ccxt_errors_become_provider_errors():
    ex = FakeExchange("USD")
    ex.fail = True
    m = MarketService([CcxtProvider(SPECS["kraken"], ex)])
    with pytest.raises(MarketDataUnavailable):
        await m.symbols()


async def test_simulated_market_is_consistent_and_labelled():
    p = SimulatedProvider(clock=lambda: NOW + 100)
    rows = await p.fetch_candles("BTC/USD", "1h", 300)
    clean, q = clean_candles(rows, "1h", NOW + 100)
    assert q.usable and q.rejected == 0 and len(clean) == 300
    assert all(a[4] == pytest.approx(b[1]) for a, b in itertools.pairwise(rows))
    quote = (await p.fetch_quotes(["BTC/USD"]))["BTC/USD"]
    assert quote.simulated and quote.last == pytest.approx(rows[-1][4])
    assert (await p.fetch_order_book("BTC/USD")).simulated
    assert time.time() > 0


def test_live_price_is_the_midpoint_unless_the_book_is_unusable():
    def mark(bid, ask):
        return Quote("A/USD", "x", "A/USD", 100.0, bid, ask).mark

    assert mark(100.2, 100.4) == pytest.approx(100.3)
    assert mark(90.0, 110.0) == mark(None, 101.0) == mark(101.0, 99.0) == 100.0


async def test_all_quotes_are_refreshed_every_few_seconds(provider):
    now = [NOW]
    m = MarketService([provider], clock=lambda: now[0])
    await m.all_quotes()
    provider.prices["BTC/USD"] = 1234.0
    assert (await m.all_quotes())["BTC/USD"].last == 1000.0
    now[0] += 5
    assert (await m.all_quotes())["BTC/USD"].last == 1234.0
