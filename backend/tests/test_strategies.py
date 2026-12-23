import time

import numpy as np
import pytest
from conftest import make_rows

from app.strategies.base import Strategy
from app.strategies.library import STRATEGIES

CONFIG = {"timeframe": "1h", "symbols": ["BTC/USD"], "enabled": True, "params": {}}


@pytest.fixture
def market(ctx, provider, monkeypatch):
    """Reloj y reglas controlados: cada prueba decide qué dice la última vela."""
    now = [time.time() // 3600 * 3600 + 10]
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])
    said = {"entry": False, "exit": False}

    def signals(self, table, params):
        n = len(table.df)
        a, b = np.zeros(n, bool), np.zeros(n, bool)
        a[-1], b[-1] = said["entry"], said["exit"]
        return a, b

    monkeypatch.setattr(Strategy, "signals", signals)

    def candle(entry=False, leave=False, late=0):
        now[0] = now[0] // 3600 * 3600 + 3610 + late
        said.update(entry=entry, exit=leave)
        provider.candles[("BTC/USD", "1h")] = make_rows([1000.0 + i % 5 for i in range(300)], "1h", end=now[0])

    provider.candles[("BTC/USD", "1h")] = make_rows([1000.0 + i % 5 for i in range(300)], "1h", end=now[0])
    return candle


async def _open(client):
    return (await client.get("/api/paper/account")).json()["positions"]


async def _activity(client, key="ema_crossover"):
    found = (await client.get("/api/strategies")).json()
    return next(s for s in found if s["key"] == key)["config"]["activity"]["BTC/USD"]["text"]


async def test_catalog_and_configuration(client):
    found = (await client.get("/api/strategies")).json()
    assert len(found) == 13 and all(s["config"] is None for s in found)
    for bad in ({"symbols": []}, {"symbols": ["NADA/USD"]}, {"params": {"fast": 999}}, {"timeframe": "1m"}):
        assert (await client.put("/api/strategies/ema_crossover", json={**CONFIG, **bad})).status_code in (
            400,
            404,
            422,
        )
    assert (await client.put("/api/strategies/confluence", json={**CONFIG, "timeframe": "1d"})).status_code == 400
    assert (await client.put("/api/strategies/nada", json=CONFIG)).status_code == 404
    r = await client.put("/api/strategies/ema_crossover", json={**CONFIG, "params": {"fast": 12}})
    assert r.json()["enabled"] and r.json()["params"]["fast"] == 12


async def test_strategy_buys_once_and_sells_by_rule(client, ctx, market):
    await client.put("/api/strategies/ema_crossover", json=CONFIG)
    market(entry=True)
    await ctx.strategies.step()
    assert await _open(client) == []  # la primera vela solo sirve de punto de partida
    market(entry=True)
    await ctx.strategies.step()
    await ctx.strategies.step()
    (p,) = await _open(client)
    assert p["strategy"] == "EMA Crossover" and p["stop_loss"] < p["entry_price"] < p["take_profit"]
    market(entry=True)
    await ctx.strategies.step()
    assert len(await _open(client)) == 1
    market(leave=True)
    await ctx.strategies.step()
    assert await _open(client) == [] and await _activity(client) == "Venta por regla de salida"
    trades = (await client.get("/api/paper/trades")).json()
    assert trades["trades"][0]["exit_label"] == "Regla de la estrategia"
    assert trades["stats"]["by_strategy"][0]["key"] == "EMA Crossover"
    assert "ema_crossover" in (await client.get("/api/paper/trades.csv")).text


async def test_disabled_strategy_still_manages_its_open_position(client, ctx, market):
    await client.put("/api/strategies/ema_crossover", json=CONFIG)
    for _ in range(2):
        market(entry=True)
        await ctx.strategies.step()
    assert (await client.get("/api/strategies/positions")).json() == {"ema_crossover": 1}
    await client.put("/api/strategies/ema_crossover", json={**CONFIG, "enabled": False})
    market(leave=True)
    await ctx.strategies.step()
    assert await _open(client) == []
    market(entry=True)
    await ctx.strategies.step()
    assert await _open(client) == []


async def test_risk_engine_has_the_last_word(client, ctx, market):
    await client.put("/api/strategies/ema_crossover", json=CONFIG)
    market()
    await ctx.strategies.step()
    await client.post("/api/risk/emergency-stop", json={})
    market(entry=True)
    await ctx.strategies.step()
    assert await _open(client) == [] and "bloqueada por riesgo" in await _activity(client)


async def test_late_signal_is_ignored(client, ctx, market):
    await client.put("/api/strategies/ema_crossover", json=CONFIG)
    market()
    await ctx.strategies.step()
    market(entry=True, late=1500)
    await ctx.strategies.step()
    assert await _open(client) == [] and "tarde" in await _activity(client)


async def test_manual_position_is_never_touched(client, ctx, market):
    body = {"client_order_id": "orden-manual", "symbol": "BTC/USD", "stop_loss": "900"}
    assert (await client.post("/api/paper/orders", json=body)).status_code == 201
    await client.put("/api/strategies/ema_crossover", json=CONFIG)
    market()
    await ctx.strategies.step()
    market(entry=True)
    await ctx.strategies.step()
    market(leave=True)
    await ctx.strategies.step()
    (p,) = await _open(client)
    assert p["strategy"] is None


def test_every_requested_strategy_exists():
    assert set(STRATEGIES) == {
        "trend_following", "ema_crossover", "rsi_reversal", "breakout", "momentum", "bollinger_reversion",
        "supertrend", "pullback", "squeeze", "long_trend", "macd_trend", "vwap_reversion", "confluence",
    }  # fmt: skip
