import numpy as np
import pytest
from conftest import make_rows, set_price
from test_bot import market  # noqa: F401
from test_leverage import balance
from test_practice import seen

from app.bot import ways
from app.db.models import GoalBot

URL = "/api/bot/goal"


async def view(client):
    return (await client.get(URL)).json()


@pytest.fixture
def bars4(ctx, provider, market, monkeypatch):  # noqa: F811
    said = {"BTC/USD": (4, 0), "ETH/USD": (0, 1)}

    async def hourly(candle):
        return {s: seen(*n, provider.prices[s], move=0.03) for s, n in said.items()}, []

    async def none(end):
        return None

    monkeypatch.setattr(ctx.goal, "_hourly", hourly)
    monkeypatch.setattr(ctx.goal, "_bars", none)

    async def bar(**scores):
        market.now[0] += 4 * 3600
        said.update({f"{k}/USD": v for k, v in scores.items()})
        for s in said:
            await set_price(ctx, provider, s, provider.prices[s])
        await ctx.goal.step()

    return bar


def grid(coins=3, size=60, seed=1):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, (size, coins)), axis=0))
    start = np.vstack([np.full(coins, 100.0), close[:-1]])
    n = lambda: rng.integers(0, 5, (size, coins)).astype(float)  # noqa: E731
    return {
        "open": start, "high": np.maximum(start, close) * 1.01, "low": np.minimum(start, close) * 0.99, "close": close,
        "up": n(), "down": n(), "move": np.full((size, coins), 0.05), "momentum": rng.normal(0, 0.1, (size, coins)), "leader": 0,
    }  # fmt: skip


def test_ways_ask_for_direction_and_bitcoin():
    both, alone, up = ways.WAYS[0], ways.WAYS[1], ways.WAYS[2]
    assert len(ways.WAYS) == 18 and both.side(3, 0, (2, 0)) == 1 and both.side(0, 4, (0, 2)) == -1
    assert both.side(3, 0, (1, 0)) == 0 and both.side(3, 0, None) == 0 and alone.side(3, 0, None) == 1
    assert up.side(0, 4, (0, 4)) == 0 and both.side(2, 2, (4, 4)) == 0


def test_replay_pays_costs_and_does_not_see_the_future():
    g = grid()
    b = ways.Bars(**g)
    short = [ways.replay(b, w, 0, 40) for w in ways.WAYS]
    after = {k: v.copy() if k != "leader" else v for k, v in g.items()}
    for k in ("open", "high", "low", "close"):
        after[k][40:] *= 3
    assert [ways.replay(ways.Bars(**after), w, 0, 40) for w in ways.WAYS] == short
    flat = grid(1, 10)
    for k in ("open", "high", "low", "close"):
        flat[k][:] = 100.0
    flat["up"][:], flat["down"][:] = 4, 0
    lost = 1 - ways.replay(ways.Bars(**flat), ways.WAYS[0], 0, 10)[0]
    assert 5 / 3 * (0.0005 + 0.00075) < lost < 5 / 3 * 0.0025
    flat["low"][5], flat["close"][5] = 30, 30
    assert ways.replay(ways.Bars(**flat), ways.WAYS[0], 0, 10)[0] == pytest.approx(1 - 5 / 3 * 0.125, abs=0.01)  # se cierra en el límite


def test_a_new_way_must_win_twice(monkeypatch):
    runs = {(1, 0): (2.0, 10), (1, ways.FIRST): (0.9, 5), (0, 0): (1.0, 3), (0, ways.FIRST): (1.1, 1)}
    monkeypatch.setattr(ways, "replay", lambda b, w, a, z: runs.get((ways.WAYS.index(w), a), (0.5, 50)))
    assert ways.review(None, 0)["best"] == 1 and ways.review(None, 0)["way"] == 0
    runs[(1, ways.FIRST)] = (1.2, 5)
    assert ways.review(None, 0)["way"] == 1
    runs[(1, ways.FIRST)] = (1.2, 4)
    assert ways.review(None, 0)["way"] == 0  # con tan pocas operaciones podría ser suerte


def test_bars_line_up_with_the_clock():
    rows = make_rows(list(100 + np.cumsum(np.random.default_rng(2).normal(0, 0.3, 1500))), "4h")
    end = int(rows[-1][0]) + ways.BAR
    b = ways.bars({"ETH/USD": rows[:-3], "BTC/USD": rows}, "BTC/USD", end)
    assert b.leader == 1 and b.close[-1, 1] == rows[-1][4] and np.isnan(b.close[-3:, 0]).all() and b.close[-4, 0] == rows[-4][4]
    assert b.move[-1, 1] > 0 and len(b.close) == ways.FIRST + ways.LAST + 1


async def test_it_bets_hard_and_explains_each_result(client, ctx, provider, bars4):
    cash = (await client.get("/api/paper/account")).json()["cash"]
    assert (await client.put(URL, json={"enabled": True})).status_code == 200
    await bars4()
    b = await view(client)
    t = b["open"][0]
    assert b["budget"] == 500 and b["goal"] == 4000 and b["attempt"] == 1 and len(b["open"]) == 1
    assert t["value"] == pytest.approx(500 * 5 / 3, rel=0.01) and t["leverage"] == 5 and "por cada 1 %" in t["why"]
    await set_price(ctx, provider, "BTC/USD", provider.prices["BTC/USD"] * 1.05)
    await bars4(BTC=(0, 4), ETH=(0, 0))
    b = await view(client)
    assert b["closed"][0]["pnl"] > 35 and b["open"][0]["side"] == -1  # cierra y se da la vuelta
    assert "gana" in b["learned"][0]["text"] and "no cambia nada" in b["learned"][0]["text"] and "1 ganada de 1" in b["learned"][0]["text"]
    balance(b)
    assert (await client.get("/api/paper/account")).json()["cash"] == cash


async def test_ruin_starts_another_attempt_and_the_goal_stops_it(client, ctx, provider, bars4):
    await client.put(URL, json={"enabled": True})
    await bars4()
    async with ctx.sessions() as db:
        row = await db.get(GoalBot, 1)
        row.state = row.state | {"way": 1}
        await db.commit()
    btc = provider.prices["BTC/USD"]
    await set_price(ctx, provider, "BTC/USD", btc * 0.45)
    await ctx.goal.tick()
    b = await view(client)
    assert b["attempt"] == 2 and b["equity"] == 500 and b["enabled"] and b["open"] == [] and b["way"] == ways.WAYS[1].text
    assert b["attempts"][0]["result"] == "ruin" and b["attempts"][0]["final"] <= 50 and len(b["learned"]) == 1
    await bars4()
    assert len((await view(client))["open"]) == 1
    await set_price(ctx, provider, "BTC/USD", btc * 0.45 * 6)
    await ctx.goal.tick()
    b = await view(client)
    assert b["reached"] and not b["enabled"] and b["open"] == [] and b["equity"] >= 4000 and b["attempts"][0]["result"] == "goal"
    assert (await client.put(URL, json={"enabled": True})).status_code == 409
    b = (await client.post(f"{URL}/restart")).json()
    assert b["enabled"] and b["attempt"] == 3 and b["equity"] == 500 and b["lessons"]["total"]["trades"] == 2


async def test_the_review_changes_the_way_and_says_it(client, ctx, bars4, monkeypatch):
    async def some(end):
        assert end % ways.BAR == 0
        return "velas"

    last = [1.0] * 18
    last[3] = 1.4
    monkeypatch.setattr(ctx.goal, "_bars", some)
    monkeypatch.setattr(ways, "review", lambda b, way: {"best": 3, "way": 3, "first": last, "last": last})
    await client.put(URL, json={"enabled": True})
    await bars4()
    b = await view(client)
    assert b["way"] == ways.WAYS[3].text and b["changes"][0]["from"] == ways.WAYS[0].text and "700" in b["changes"][0]["text"]
    assert b["review"]["rows"][0]["current"] and len(b["review"]["rows"]) == 18
    await bars4()
    b = await view(client)
    assert len(b["changes"]) == 1 and "No cambia nada" in b["review"]["text"]


async def test_trials_are_smaller_and_go_where_its_way_would_not(client, ctx, bars4):
    await client.put(URL, json={"enabled": True})
    await bars4(BTC=(1, 0), ETH=(0, 3))  # sin Bitcoin a favor su forma no entra
    b = await view(client)
    t = b["open"][0]
    assert t["symbol"] == "ETH/USD" and t["side"] == -1 and t["value"] == pytest.approx(500 * 5 / 6, rel=0.01) and "Apuesta de prueba" in t["why"]
    await bars4(ETH=(0, 0), BTC=(4, 0))
    b = await view(client)
    assert "Era de prueba" in b["learned"][0]["text"] and b["lessons"]["kind"][0]["name"] == "Apuestas de prueba"
    assert b["open"][0]["value"] == pytest.approx(b["equity"] * 5 / 3, rel=0.02)


async def test_emergency_stop_closes_it(client, ctx, bars4):
    await client.put(URL, json={"enabled": True})
    await bars4()
    await client.post("/api/risk/emergency-stop", json={})
    b = await view(client)
    assert b["open"] == [] and not b["enabled"] and len(b["learned"]) == 1
    b = (await client.post(f"{URL}/restart")).json()
    assert b["attempts"][0]["result"] == "manual" and b["attempt"] == 2


async def test_it_says_when_it_has_not_looked_at_the_market(client, ctx, provider, bars4, market):  # noqa: F811
    await client.put(URL, json={"enabled": True})
    await bars4()
    await ctx.goal.step()
    assert (await view(client))["late_since"] is None
    seen_at = market.now[0]
    market.now[0] += 600  # diez minutos sin que nadie llame al bot
    assert (await view(client))["late_since"] == seen_at
    for s in ("BTC/USD", "ETH/USD"):
        await set_price(ctx, provider, s, provider.prices[s])
    await ctx.goal.step()
    assert (await view(client))["late_since"] is None


async def test_one_failing_bot_does_not_stop_the_others(ctx, monkeypatch):
    done = []

    async def bad():
        raise RuntimeError("roto")

    async def good():
        done.append(1)

    monkeypatch.setattr(ctx.bot, "step", bad)
    monkeypatch.setattr(ctx.goal, "step", good)
    await ctx.live._each("step")
    assert done == [1]
