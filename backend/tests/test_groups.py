"""Acciones, fondos, metales y divisas junto a las criptomonedas."""

import re

import pytest
from aiohttp import web
from conftest import FakeProvider, make_rows

from app.market import groups
from app.market.service import MarketService
from app.providers.base import ProviderError
from app.providers.kraken_tokens import KrakenTokens

TICKER = {
    "a": ["342.18", "3", "3.000"], "b": ["342.10", "3", "3.000"], "c": ["342.12", "0.8"], "v": ["121.2", "200.0"],
    "p": ["341.45", "340.00"], "t": [255, 322], "l": ["340.25", "339.00"], "h": ["342.87", "343.00"], "o": "340.00",
}  # fmt: skip

QUIET = {**TICKER, "a": ["102", "1"], "b": ["100", "1"], "c": ["0", "0"], "o": "0", "v": ["0", "0"], "p": ["0", "0"], "h": ["0", "0"], "l": ["0", "0"]}


@pytest.fixture
async def kraken():
    """Respuestas con la forma real de la API pública de Kraken para `tokenized_asset`."""
    state = {"error": [], "asked": []}

    async def answer(request):
        state["asked"].append(request.query)
        rows = [[t, str(o), str(h), str(low), str(c), "0", str(v), 5] for t, o, h, low, c, v in make_rows([340.0] * 60)]
        results = {
            "AssetPairs": {
                "AAPLx/USD": {"status": "online"}, "AAPLSPV/USD": {"status": "online"}, "MEITx/USD": {"status": "post_only"},
                "WBDx/USD": {"status": "cancel_only"},
            },
            "Ticker": {"AAPLxUSD": TICKER, "MEITxUSD": QUIET},
            "OHLC": {"AAPLx/USD": rows, "last": 1},
            "Depth": {"AAPLx/USD": {"bids": [["342.10", "3.0", 1]], "asks": [["342.18", "2.5", 1]]}},
        }  # fmt: skip
        return web.json_response({"error": state["error"], "result": results[request.match_info["path"]]})

    app = web.Application()
    app.router.add_get("/{path}", answer)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    p = KrakenTokens(f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}")
    p.state = state
    yield p
    await p.close()
    await runner.cleanup()


def test_each_asset_falls_in_its_group():
    kinds = {
        "BTC/USD": "crypto", "USDT/USD": "crypto", "AAPLx/USD": "stock", "BRK.Bx/USD": "stock", "SPYx/USD": "fund",
        "GLDx/USD": "metal", "PAXG/USD": "metal", "EUR/USD": "forex", "AVAX/USD": "crypto",
    }  # fmt: skip
    assert {s: groups.group(s) for s in kinds} == kinds
    assert all(re.match(groups.SYMBOL, s) for s in kinds)
    assert not any(re.match(groups.SYMBOL, s) for s in ("'; DROP TABLE users;--", "btc/USD", "BTC", "../USD", "x/USD/"))
    assert groups.name("AAPLx/USD") == "Apple" and groups.name("TERNx/USD") is None
    assert groups.matches("AAPLx/USD", "appl") and groups.matches("AAPLx/USD", "aapl") and not groups.matches("AAPLx/USD", "btc")


def test_companies_are_found_by_what_people_type():
    found = {
        "spacex": "SPCXx", "SpaceX ": "SPCXx", "starlink": "SPCXx", "espacio": "SPCXx", "nvidia": "NVDAx", "petróleo": "XOMx", "petroleo": "XOMx",
        "tecnologia": "AAPLx", "claude": "ANTx",
    }  # fmt: skip
    assert all(groups.matches(f"{b}/USD", text) for text, b in found.items())
    assert not groups.matches("NVDAx/USD", "spacex") and groups.themes("SPCXx/USD") == ["space"]
    known = {b for _, bases in groups.THEMES.values() for b in bases} | set(groups.ALIASES)
    assert known <= set(groups.NAMES)  # ningún sector nombra algo que no esté en el catálogo


async def test_tokenized_stocks_come_from_kraken(kraken):
    assert list(await kraken.symbols()) == ["AAPLx/USD", "MEITx/USD"]  # ni la otra forma de cotizar ni los retirados
    market = MarketService([kraken])
    assert await market.is_open("AAPLx/USD") and not await market.is_open("MEITx/USD")
    quotes = await kraken.fetch_quotes()
    quiet = quotes["MEITx/USD"]  # nadie lo ha negociado hoy: vale el punto medio, sin variación
    assert (quiet.last, quiet.change_pct) == (101.0, None)
    q = quotes["AAPLx/USD"]
    assert (q.last, q.bid, q.ask, q.change_basis) == (342.12, 342.10, 342.18, "utc_day")
    assert q.change_pct == pytest.approx(0.6235, abs=1e-3) and q.quote_volume == pytest.approx(68000)
    cs = await MarketService([kraken]).candles("AAPLx/USD", "1h")
    assert len(cs.rows) == 60 and cs.quality.usable and cs.rows[0][5] == 100
    book = await kraken.fetch_order_book("AAPLx/USD")
    assert book.bids == [(342.10, 3.0)] and book.asks == [(342.18, 2.5)]
    assert kraken.state["asked"][-1]["asset_class"] == "tokenized_asset"
    kraken.state["error"] = ["EGeneral:Too many requests"]
    with pytest.raises(ProviderError, match="Too many"):
        await kraken.fetch_quotes()
    with pytest.raises(ProviderError):
        await kraken.fetch_candles("TSLAx/USD", "1h", 10)


async def test_market_list_keeps_the_groups_apart(client, ctx, provider):
    stocks = FakeProvider("kraken_tokens", {"AAPLx/USD": 340.0, "SPYx/USD": 735.0, "GLDx/USD": 331.0})
    stocks.crypto = False
    provider.prices |= {"EUR/USD": 1.07, "PAXG/USD": 4000.0, "EUR/GBP": 0.85}
    ctx.market.providers.append(stocks)
    ctx.market.health["kraken_tokens"] = type(ctx.market.health["fake"])()

    async def listed(**params):
        r = await client.get("/api/market/list", params=params)
        return {q["symbol"] for q in r.json()["rows"]}

    assert await listed(group="crypto") == {"BTC/USD", "ETH/USD"}
    assert len(await listed()) == 7 and await listed(search="apple") == {"AAPLx/USD"}
    assert await listed(group="stock") == {"AAPLx/USD"} == await listed(group="stock", search="apple")
    assert await listed(theme="tech") == {"AAPLx/USD"} and await listed(theme="space") == set()
    assert await listed(group="fund") == {"SPYx/USD"}
    assert await listed(group="metal") == {"GLDx/USD", "PAXG/USD"}
    assert await listed(group="forex") == {"EUR/USD"}
    top = (await client.get("/api/market/overview")).json()["most_traded"]
    assert "AAPLx/USD" not in {q["symbol"] for q in top}
    # Con el proveedor de criptomonedas caído, las acciones no ocupan su lugar.
    provider.down = True
    ctx.market._all.clear()
    assert (await client.get("/api/market/list", params={"group": "crypto"})).status_code == 503


async def test_practice_buys_a_stock_but_only_in_the_account_currency(client, ctx, provider):
    provider.prices |= {"AAPLx/USD": 340.0, "EUR/GBP": 0.85}
    body = {"client_order_id": "accion-0001", "symbol": "AAPLx/USD", "stop_loss": "330"}
    bought = await client.post("/api/paper/orders", json=body)
    assert bought.status_code == 201 and bought.json()["symbol"] == "AAPLx/USD"
    r = await client.post("/api/paper/orders", json={**body, "client_order_id": "libra-0001", "symbol": "EUR/GBP", "stop_loss": "0.8"})
    assert r.status_code == 400 and "USD" in r.text
    assert (await client.post("/api/watchlist", json={"symbol": "AAPLx/USD"})).status_code == 201


async def test_strong_moves_ignore_stocks(ctx, provider):
    provider.prices["AAPLx/USD"] = 340.0

    async def watched():
        return ["AAPLx/USD", "BTC/USD"]

    ctx.moves._watched = watched
    assert "AAPLx/USD" not in await ctx.moves._symbols()
