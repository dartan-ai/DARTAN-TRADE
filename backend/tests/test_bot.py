import time

import numpy as np
import pytest
from conftest import make_rows, set_price

from app.analysis.indicators import frame
from app.bot import rules
from app.bot.rules import Reading
from app.strategies.base import Table

ON = {"enabled": True, "budget": 200, "daily_loss_pct": 2, "minute": False, "both": True}
DAY = 86400


def walk(n=900, seed=4, drift=0.002):
    rng = np.random.default_rng(seed)
    return make_rows(list(100 * np.exp(np.cumsum(rng.normal(drift, 0.03, n)))), "1d", spread=0.01)


def reading(score, close, move=0.08):
    """Con `score` negativo cumple esas condiciones a la baja."""
    up, down = ({k: i < n for i, k in enumerate(rules.CHECKS)} for n in (score, -score))
    return Reading(close, up, move, 0.1, down)


# ---- reglas -------------------------------------------------------------------------
def test_rules_do_not_change_when_the_future_arrives():
    df, cut = frame(walk()), 700
    full, part = rules.conditions(Table(df)), rules.conditions(Table(df.iloc[:cut]))
    assert (full.iloc[:cut].to_numpy() == part.to_numpy()).all() and full.to_numpy().any()
    close = df["close"]
    np.testing.assert_allclose(rules.forecast(close, 30)[:cut], rules.forecast(close.iloc[:cut], 30))
    assert not full.iloc[:199].to_numpy().any()


def test_live_reading_matches_the_measured_rules():
    df = frame(walk())
    r = rules.read(df)
    assert r.score == int(rules.conditions(Table(df)).iloc[-1].sum()) and 0.01 < r.move < 0.5
    assert rules.read(df.iloc[:300]) is None  # sin historia suficiente no hay lectura


def test_order_never_exceeds_its_limits():
    value, _ = rules.order_value(200, 200, 0, 0.2, 0.8)
    loss = value * (0.2 + 0.008 + 0.8 * 0.008)
    assert loss == pytest.approx(4)  # 2 % de 200
    assert rules.order_value(200, 200, 0, 0.01, 0.8)[0] == 50  # 25 % por activo
    assert rules.order_value(200, 200, 185, 0.05, 0.8)[0] == 0 and rules.order_value(50, 200, 0, 0.5, 0.8)[0] == 0


def test_risk_falls_as_it_wins_and_never_rises():
    assert [rules.risk_pct(e, 200) for e in (100, 200, 300, 400, 5000)] == [2, 2, pytest.approx(4 / 3), 1, 1]
    assert rules.order_value(400, 200, 0, 0.2, 0.8)[0] == pytest.approx(rules.order_value(200, 200, 0, 0.2, 0.8)[0])


def test_excess_only_when_it_weighs_too_much():
    assert rules.excess(70, 200) == 0 and rules.excess(100, 200) == pytest.approx(0.5)  # de 100 a 50: el 25 %
    assert rules.excess(20, 50) == 0  # sobran 7,5: no llega al mínimo de venta


# ---- servicio ---------------------------------------------------------------------------
@pytest.fixture
def market(ctx, provider, monkeypatch):
    now = [(time.time() // DAY - 30) * DAY + 600]  # en el pasado: así los precios de prueba siempre son recientes
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])
    said = {"BTC/USD": 4, "ETH/USD": 4}

    async def readings():
        return {s: reading(n, provider.prices[s]) for s, n in said.items()}, []

    monkeypatch.setattr(ctx.eye, "closed", readings)

    async def day(**scores):
        now[0] += DAY
        said.update({f"{k}/USD": v for k, v in scores.items()})
        for s in said:
            await set_price(ctx, provider, s, provider.prices[s])
        await ctx.bot.step()

    day.now = now
    return day


async def bot(client):
    return (await client.get("/api/bot")).json()


async def test_starts_off_with_200_and_does_nothing(client, ctx, market):
    b = await bot(client)
    assert not b["enabled"] and b["budget"] == b["equity"] == 200 and b["daily_loss_pct"] == 100 and b["levels"] == [1] and b["both"] and b["minute"]
    await market()
    assert (await bot(client))["open"] == []


async def test_bets_both_ways_explains_and_closes_when_the_move_ends(client, ctx, provider, market):
    cash = (await client.get("/api/paper/account")).json()["cash"]
    assert (await client.put("/api/bot", json=ON)).status_code == 200
    await market(BTC=-4, ETH=-3)
    await ctx.bot.step()
    b = await bot(client)
    assert {t["symbol"]: t["side"] for t in b["open"]} == {"BTC/USD": -1, "ETH/USD": -1}
    for t in b["open"]:
        assert 10 <= t["value"] <= 50 and t["stop_loss"] > t["entry_price"] and "a la baja" in t["why"] and "La IA calcula" in t["why"]
    assert b["moved"] == b["margin"] <= 120 and "BTC/USD, ETH/USD" in b["headline"]
    events = (await client.get("/api/alerts/events")).json()["events"]
    assert sum(e["kind"] == "bot" for e in events) == 2
    await set_price(ctx, provider, "ETH/USD", provider.prices["ETH/USD"] * 0.9)
    await market(ETH=-1)
    b = await bot(client)
    assert [t["symbol"] for t in b["open"]] == ["BTC/USD"] and b["closed"][0]["exit_label"] == "La bajada se ha acabado"
    assert b["closed"][0]["pnl"] > 1 and "la bajada se ha acabado" in b["diary"][0]["text"]
    await market(ETH=4, BTC=2)
    assert {t["symbol"]: t["side"] for t in (await bot(client))["open"]} == {"ETH/USD": 1}  # se da la vuelta con el mercado
    assert (await client.get("/api/paper/account")).json()["cash"] == cash


async def test_only_up_if_asked(client, ctx, market):
    await client.put("/api/bot", json={**ON, "both": False})
    await market(BTC=-4, ETH=-4)
    b = await bot(client)
    assert b["open"] == [] and not b["both"] and "al alza" in b["headline"]
    b = (await client.put("/api/bot", json=ON)).json()
    assert "a la baja" in b["diary"][0]["text"]
    await ctx.bot.step()  # no espera al día siguiente
    assert len((await bot(client))["open"]) == 2


async def test_bitcoin_must_go_the_same_way(client, ctx, market):
    await client.put("/api/bot", json=ON)
    for btc, eth, text in ((1, 4, "Bitcoin está cayendo"), (-1, -4, "Bitcoin no está cayendo")):
        await market(BTC=btc, ETH=eth)
        b = await bot(client)
        said = next(r for r in b["readings"] if r["symbol"] == "ETH/USD")
        assert b["open"] == [] and said["action"] == "wait" and text in said["text"]
        assert b["diary"][0]["kind"] == "wait" and [c["ok"] for c in said["checks"]] == [True] * 4


async def test_daily_limit_stops_opening_until_tomorrow(client, ctx, provider, market):
    await client.put("/api/bot", json=ON)
    await market()
    assert len((await bot(client))["open"]) == 2
    await market()
    for symbol, price in (("BTC/USD", 850), ("ETH/USD", 85)):  # por encima del stop, pero más de 4 USD de pérdida en el día
        await set_price(ctx, provider, symbol, price)
    await ctx.bot.step()
    b = await bot(client)
    assert b["paused"] and b["day_pnl"] <= -3.9 and "tope" in b["diary"][0]["text"]
    await client.put("/api/bot", json={**ON, "enabled": False})
    await client.put("/api/bot", json=ON)
    await ctx.bot.step()
    assert (await bot(client))["paused"]  # apagar y encender no se salta el tope
    await market()
    assert not (await bot(client))["paused"]


async def test_price_that_already_moved_is_not_chased(client, ctx, provider, market, monkeypatch):
    async def old():
        return {"BTC/USD": reading(4, 900.0)}, []

    monkeypatch.setattr(ctx.eye, "closed", old)
    await client.put("/api/bot", json=ON)
    await market()
    b = await bot(client)
    assert b["open"] == [] and "ya se ha movido" in b["readings"][0]["text"]


async def test_stop_and_emergency_leave_the_rest_alone(client, ctx, market):
    manual = {"client_order_id": "orden-manual", "symbol": "ETH/USD", "stop_loss": "90"}
    assert (await client.post("/api/paper/orders", json=manual)).status_code == 201
    await client.put("/api/bot", json=ON)
    await market()
    assert len((await bot(client))["open"]) == 2
    b = (await client.post("/api/bot/stop")).json()
    assert not b["enabled"] and b["open"] == [] and len(b["closed"]) == 2
    left = (await client.get("/api/paper/account")).json()["positions"]
    assert [p["symbol"] for p in left] == ["ETH/USD"]
    await client.put("/api/bot", json=ON)
    await market()
    await client.post("/api/risk/emergency-stop", json={})
    b = await bot(client)
    assert b["open"] == [] and not b["enabled"]


async def test_changing_the_budget_is_not_a_profit(client, ctx, market):
    await client.put("/api/bot", json=ON)
    await market(BTC=0, ETH=0)
    b = (await client.put("/api/bot", json={**ON, "budget": 500})).json()
    assert b["equity"] == 500 and b["day_pnl"] == 0
    for bad in ({"budget": 10}, {"budget": 1e9}, {"daily_loss_pct": 0}):
        assert (await client.put("/api/bot", json={**ON, **bad})).status_code in (400, 422)


async def test_real_readings_skip_incomplete_markets(client, ctx, provider):
    provider.candles[("BTC/USD", "1d")] = walk()
    found, failed = await ctx.eye.closed()
    assert found["BTC/USD"] is not None and found["ETH/USD"] is None and failed == []
