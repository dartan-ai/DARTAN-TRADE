import numpy as np
import pytest
from conftest import make_rows, set_price
from test_bot import DAY, market  # noqa: F401
from test_leverage import balance

from app.analysis.indicators import frame
from app.bot import practice, rules
from app.strategies.base import Table

ON = {"enabled": True, "budget": 200, "daily_loss_pct": 5}
URL = "/api/bot/practice"


def seen(up, down, close, move=0.02):
    keys = list(rules.CHECKS)
    return {"close": close, "move": move, "momentum": 0.03, "up": keys[:up], "down": keys[:down]}


async def view(client):
    return (await client.get(URL)).json()


@pytest.fixture
def hours(ctx, provider, market, monkeypatch):  # noqa: F811
    said = {"BTC/USD": (4, 0), "ETH/USD": (0, 4)}

    async def hourly(candle):
        return {s: seen(*n, provider.prices[s]) for s, n in said.items()}, []

    monkeypatch.setattr(ctx.practice, "_hourly", hourly)

    async def hour(**scores):
        market.now[0] += 3600
        said.update({f"{k}/USD": v for k, v in scores.items()})
        for s in said:
            await set_price(ctx, provider, s, provider.prices[s])
        await ctx.practice.step()

    hour.now = market.now
    return hour


def test_falling_rules_mirror_the_rising_ones_and_do_not_see_the_future():
    rng = np.random.default_rng(3)
    df = frame(make_rows(list(100 * np.exp(np.cumsum(rng.normal(-0.002, 0.03, 900)))), "1h", spread=0.01))
    up, down = rules.conditions(Table(df)), rules.down_conditions(Table(df))
    assert not (up & down).to_numpy().any() and (down.sum() > 0).all()
    assert (down.iloc[:600].to_numpy() == rules.down_conditions(Table(df.iloc[:600])).to_numpy()).all()


async def test_opens_both_ways_and_writes_down_what_it_saw(client, ctx, hours):
    cash = (await client.get("/api/paper/account")).json()["cash"]
    assert (await client.put(URL, json=ON)).status_code == 200
    await hours()
    await ctx.practice.step()
    b = await view(client)
    sides = {t["symbol"]: t["side"] for t in b["open"]}
    assert sides == {"BTC/USD": 1, "ETH/USD": -1} and all(10 <= t["value"] <= 24.1 for t in b["open"])
    eth = next(t for t in b["open"] if t["side"] < 0)
    assert eth["stop_loss"] > eth["entry_price"] and "a la baja" in eth["why"] and "si baja" in eth["why"]
    assert eth["pnl"] < 0  # comisión y diferencia entre compra y venta
    balance(b)
    assert (await client.get("/api/paper/account")).json()["cash"] == cash


async def test_a_fall_makes_the_short_win_and_the_notebook_keeps_it(client, ctx, provider, hours):
    await client.put(URL, json=ON)
    await hours()
    await set_price(ctx, provider, "ETH/USD", 90)
    await hours(ETH=(1, 1), BTC=(1, 0))
    b = await view(client)
    assert b["open"] == [] and {t["exit_label"] for t in b["closed"]} == {"La subida se ha acabado", "La bajada se ha acabado"}
    eth = next(t for t in b["closed"] if t["symbol"] == "ETH/USD")
    assert eth["pnl"] == pytest.approx(eth["qty"] * (eth["entry_price"] - eth["exit_price"]) - eth["fees"]) and eth["pnl"] > 1.5
    side = {g["name"]: g for g in b["lessons"]["side"]}
    assert side["A la baja"]["wins"] == 1 and side["Al alza"]["trades"] == 1 and b["lessons"]["total"]["trades"] == 2
    balance(b)
    await client.post(f"{URL}/restart")
    b = await view(client)
    assert b["equity"] == 200 and b["lessons"]["total"]["trades"] == 2  # la experiencia no se pierde


def test_the_bet_follows_past_results_within_limits():
    assert practice.bet_size(4, []) == 1
    assert practice.bet_size(4, [(4, 1.0)] * 2) == pytest.approx(1 + 4 / 22)  # pocas operaciones cambian poco
    assert practice.bet_size(4, [(4, 3.0)] * 200) == 1.5 and practice.bet_size(4, [(4, -1.0)] * 200) == 0.5
    assert practice.bet_size(4, [(3, -1.0)] * 200) == 1  # cada grupo aprende de lo suyo
    assert practice.bet_size(4, [(4, -1.0)] * 200 + [(4, 1.0)] * 200) == 1.5  # lo antiguo se olvida


async def test_it_bets_less_after_losing(client, ctx, provider, hours, monkeypatch):
    monkeypatch.setitem(practice.PracticeService.EVIDENCE, "school", [])
    await client.put(URL, json=ON)
    await hours(BTC=(0, 0), ETH=(4, 0))
    first = (await view(client))["open"][0]
    assert "1,00 veces lo normal" in first["why"]
    await set_price(ctx, provider, "ETH/USD", 97)
    await hours(ETH=(0, 0))
    b = await view(client)
    four = b["lessons"]["size"][1]
    assert four["checks"] == 4 and 0.9 < four["size"] < 0.97 and b["lessons"]["size"][0]["size"] == 1
    assert b["lessons"]["memory"] == {"own": 1, "total": 1} and b["lessons"]["saved"] == 0
    await hours(ETH=(4, 0))
    second = (await view(client))["open"][0]
    assert second["value"] / first["value"] == pytest.approx(four["size"], rel=0.02)
    await hours(ETH=(0, 0))
    b = await view(client)
    lost = b["closed"][0]["pnl"]
    assert b["lessons"]["saved"] == pytest.approx(lost - lost / four["size"]) and b["lessons"]["saved"] > 0


async def test_the_short_stop_is_above(client, ctx, provider, hours):
    await client.put(URL, json=ON)
    await hours(BTC=(0, 0))
    await set_price(ctx, provider, "ETH/USD", 104)
    await ctx.practice.tick()
    assert len((await view(client))["open"]) == 1
    await set_price(ctx, provider, "ETH/USD", 106)
    await ctx.practice.tick()
    b = await view(client)
    assert b["open"] == [] and b["closed"][0]["exit_label"] == "Límite de pérdida" and -2 < b["closed"][0]["pnl"] < -1
    await ctx.practice.step()
    assert (await view(client))["open"] == []  # no vuelve a entrar en la misma hora
    await hours()
    assert len((await view(client))["open"]) == 1


async def test_off_emergency_and_real_candles(client, ctx, provider, hours, monkeypatch):
    await hours()
    assert (await view(client))["open"] == []
    await client.put(URL, json=ON)
    await hours()
    await client.post("/api/risk/emergency-stop", json={})
    b = await view(client)
    assert b["open"] == [] and not b["enabled"]
    rows = make_rows(list(100 + np.cumsum(np.random.default_rng(1).normal(0, 0.5, 700))), "1h")
    r = practice.look(rows)
    assert r["move"] > 0 and practice.look(rows[:150]) is None
