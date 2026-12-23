"""El adaptador real de Kraken contra un servidor local que habla su protocolo WebSocket v2."""

import asyncio
import json

import ccxt.pro
import pytest
from websockets.asyncio.server import serve

from app.providers.base import ProviderError
from app.providers.ccxt_provider import SPECS, CcxtProvider

TICKER = {"symbol": "BTC/USD", "bid": 99.0, "bid_qty": 1, "ask": 101.0, "ask_qty": 1, "last": 100.0, "volume": 10.0,
          "vwap": 98.0, "low": 90.0, "high": 110.0, "change": 4.0, "change_pct": 4.17}  # fmt: skip


def kraken(port, *bases):
    client = ccxt.pro.kraken({"enableRateLimit": False})
    client.urls["api"]["ws"]["publicV2"] = f"ws://127.0.0.1:{port}"
    client.set_markets([
        client.safe_market_structure({"id": f"{b}USD", "symbol": f"{b}/USD", "base": b, "quote": "USD", "spot": True,
                                      "active": True, "type": "spot", "info": {"wsname": f"{b}/USD"}})
        for b in bases
    ])  # fmt: skip
    return CcxtProvider(SPECS["kraken"], client)


async def test_kraken_follows_the_order_book_and_loses_no_market():
    """Se pide aviso con cada cambio de compra o venta, y los que llegan juntos se entregan todos."""
    asked = []

    async def handler(ws):
        async for raw in ws:
            asked.append(json.loads(raw)["params"])
            for symbol, bid in (("BTC/USD", 99.0), ("ETH/USD", 98.0), ("SOL/USD", 97.0)):
                data = [{**TICKER, "symbol": symbol, "bid": bid}]
                await ws.send(json.dumps({"channel": "ticker", "type": "update", "data": data}))

    async with serve(handler, "127.0.0.1", 0) as server:
        provider = kraken(server.sockets[0].getsockname()[1], "BTC", "ETH", "SOL")
        seen = {}
        try:
            async with asyncio.timeout(5):
                async for quotes in provider.stream_quotes(["BTC/USD", "ETH/USD", "SOL/USD"]):
                    await asyncio.sleep(0.05)
                    seen |= {q.symbol: q.bid for q in quotes}
                    if len(seen) == 3:
                        break
                    if len(seen) < 3:  # otro mensaje cualquiera basta para recoger lo pendiente
                        ws = next(iter(server.connections))
                        await ws.send(json.dumps({"channel": "ticker", "type": "update", "data": [TICKER]}))
        finally:
            await provider.close()
    assert asked[0]["event_trigger"] == "bbo"
    assert seen == {"BTC/USD": 99.0, "ETH/USD": 98.0, "SOL/USD": 97.0}


async def test_kraken_stream_delivers_quotes_and_reports_the_cut():
    asked = []

    async def handler(ws):
        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("method") != "subscribe":
                continue
            asked.append(msg["params"])
            for last in (100.0, 102.5):
                data = [{**TICKER, "last": last}]
                await ws.send(json.dumps({"channel": "ticker", "type": "update", "data": data}))
            await ws.close()

    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        client = ccxt.pro.kraken({"enableRateLimit": False})
        client.urls["api"]["ws"]["publicV2"] = f"ws://127.0.0.1:{port}"
        client.set_markets(
            [client.safe_market_structure({"id": "XXBTZUSD", "symbol": "BTC/USD", "base": "BTC", "quote": "USD",
                                           "spot": True, "active": True, "type": "spot", "info": {"wsname": "XBT/USD"}})]
        )  # fmt: skip
        provider = CcxtProvider(SPECS["kraken"], client)
        seen = []
        try:
            with pytest.raises(ProviderError):
                async for quotes in provider.stream_quotes(["BTC/USD"]):
                    seen += quotes
        finally:
            await provider.close()
    assert asked[0]["channel"] == "ticker" and asked[0]["symbol"] == ["BTC/USD"]
    assert seen and seen[-1].last in (100.0, 102.5)
    q = seen[0]
    assert (q.symbol, q.bid, q.ask, q.change_basis, q.change_pct) == ("BTC/USD", 99.0, 101.0, "24h", 4.17)
