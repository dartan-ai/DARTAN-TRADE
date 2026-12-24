import json

import numpy as np
import pytest
from conftest import make_rows
from sqlalchemy import select

from app.bot import forecast as fo
from app.bot import model, ways
from app.db.models import Forecast, GoalTrade

NAMES = ("BTC/USD", "ETH/USD", "SOL/USD")
BAR = ways.BAR


def grid(coins=3, size=60, seed=1):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, (size, coins)), axis=0))
    start = np.vstack([np.full(coins, 100.0), close[:-1]])
    n = lambda: rng.integers(0, 5, (size, coins)).astype(float)  # noqa: E731
    return {
        "open": start, "high": np.maximum(start, close) * 1.01, "low": np.minimum(start, close) * 0.99, "close": close,
        "up": n(), "down": n(), "move": np.full((size, coins), 0.05), "momentum": rng.normal(0, 0.1, (size, coins)), "leader": 0,
    }  # fmt: skip


def cut(g: dict, n: int) -> ways.Bars:
    return ways.Bars(**{k: v[:n] if k != "leader" else v for k, v in g.items()}, symbols=NAMES)


async def rows(ctx) -> list[Forecast]:
    async with ctx.sessions() as db:
        return list((await db.scalars(select(Forecast).order_by(Forecast.bar, Forecast.id))).all())


def test_ways_ask_for_direction_and_bitcoin():
    both, alone, up = ways.WAYS[0], ways.WAYS[1], ways.WAYS[2]
    assert len(ways.WAYS) == 18 and both.side(3, 0, (2, 0)) == 1 and both.side(0, 4, (0, 2)) == -1
    assert both.side(3, 0, (1, 0)) == 0 and both.side(3, 0, None) == 0 and alone.side(3, 0, None) == 1
    assert up.side(0, 4, (0, 4)) == 0 and both.side(2, 2, (4, 4)) == 0


def test_bars_line_up_with_the_clock():
    rows = make_rows(list(100 + np.cumsum(np.random.default_rng(2).normal(0, 0.3, 1500))), "4h")
    end = int(rows[-1][0]) + ways.BAR
    b = ways.bars({"ETH/USD": rows[:-3], "BTC/USD": rows}, "BTC/USD", end)
    assert b.leader == 1 and b.close[-1, 1] == rows[-1][4] and np.isnan(b.close[-3:, 0]).all() and b.close[-4, 0] == rows[-4][4]
    assert b.move[-1, 1] > 0 and len(b.close) == ways.SIZE


def test_it_only_looks_at_the_past_and_needs_a_new_condition():
    g = grid(size=80)
    before = fo.chances(cut(g, 80), 60)
    after = {k: v.copy() if k != "leader" else v for k, v in g.items()}
    for k in ("open", "high", "low", "close", "up", "down", "move", "momentum"):
        after[k][61:] = 9.0
    assert before and fo.chances(cut(after, 80), 60) == before
    for c in before:
        own = g["up"] if c.side > 0 else g["down"]
        assert c.checks == own[60, c.coin] >= 2 and own[60, c.coin] > own[59, c.coin]
    after["momentum"][60] = np.nan
    assert fo.chances(cut(after, 80), 60) == []  # si falta un dato no predice


def test_outcome_pays_costs_and_respects_the_stop():
    g = grid(1, 10)
    for k in ("open", "high", "low", "close"):
        g[k][:] = 100.0
    g["up"][:] = 4
    b = ways.Bars(**g)
    assert fo.outcome(b, 2, 0, 1, 0.1) is None
    g["up"][5] = 1
    entry, out, x, why = fo.outcome(b, 2, 0, 1, 0.1)
    assert (x, why) == (6, "signal") and fo.net(entry, out, 1, x - 2) == pytest.approx(-(0.001 + 0.0015 + 4 * 0.0003 / 6), abs=1e-5)
    g["low"][3] = 50
    entry, out, x, why = fo.outcome(b, 2, 0, 1, 0.1)
    assert (x, why) == (3, "stop_loss") and out / entry - 1 == pytest.approx(-0.1, abs=0.003)


def test_compare_measures_the_error_by_weeks():
    same = [(w * fo.WEEK, 0.02 if w % 2 else -0.01, True, False) for w in range(40) for _ in range(5)] + [(w * fo.WEEK, 0.0, False, True) for w in range(40)]
    r = fo.compare(same)
    assert r["ai"]["trades"] == 200 and r["ai"]["wins"] == 100 and r["diff_pct"] == pytest.approx(0.5)
    assert r["error_pct"] == pytest.approx(1.5 / 40**0.5, rel=0.01)  # cuentan 40 semanas, no 200 operaciones
    assert fo.compare([(0, 5.0, True, True)])["ai"]["mean_pct"] == 30 and fo.compare([(0, 0.1, True, False)])["diff_pct"] is None


async def test_it_notes_before_knowing_and_never_trades(client, ctx, monkeypatch):
    g = grid(size=120, seed=3)
    now = 1_800_000_000 // BAR * BAR
    monkeypatch.setattr(ctx.market, "_clock", lambda: now + 10)
    view = (await client.get("/api/bot/forecast")).json()
    assert view["closed"] == view["open"] == 0 and view["ai"] is None and "Todavía no" in view["headline"]
    n = next(n for n in range(60, 100) if fo.chances(cut(g, n), n - 1))
    assert await ctx.forecast.step(cut(g, n), now)
    first = await rows(ctx)
    assert first and all(f.status == "open" and f.result is None and f.bar == now and not f.late for f in first)
    expected = {f.id: f.expected for f in first}
    monkeypatch.setattr(ctx.market, "_clock", lambda: now + 20 * BAR + 10)
    assert await ctx.forecast.step(cut(g, n + 20), now + 20 * BAR)
    again = await rows(ctx)
    assert {f.id: f.expected for f in again if f.id in expected} == expected  # lo apuntado no cambia
    assert min(f.bar for f in again) == now and any(f.late for f in again) and any(f.status == "closed" for f in again)
    assert await ctx.forecast.step(cut(g, n + 20), now + 20 * BAR) and len(await rows(ctx)) == len(again)  # repetir no duplica
    view = (await client.get("/api/bot/forecast")).json()
    assert view["closed"] == sum(f.status == "closed" for f in again) and not view["over"] and not view["passed"] and view["recent"]
    async with ctx.sessions() as db:
        assert (await db.scalars(select(GoalTrade))).all() == []


async def test_it_waits_for_the_last_candle(ctx):
    g = grid(size=70)
    g["close"][69, 0] = np.nan
    assert not await ctx.forecast.step(cut(g, 70), 1_800_000_000 // BAR * BAR) and await rows(ctx) == []


async def test_verdict_needs_every_prediction(client, ctx, monkeypatch):
    monkeypatch.setattr(fo, "NEEDED", 40)
    async with ctx.sessions() as db:
        for i in range(41):
            ai = i % 2 == 0
            db.add(Forecast(
                bar=i * fo.WEEK, symbol="BTC/USD", side=1, checks=3, seen=[], stop=0.1, expected=0.01 if ai else -0.01, way=not ai, late=False,
                status="open" if i == 0 else "closed", result=None if i == 0 else 0.03 if ai else -0.02 + 0.001 * (i % 3),
            ))  # fmt: skip
        await db.commit()
    view = (await client.get("/api/bot/forecast")).json()
    assert view["closed"] == 39 and not view["over"] and not view["passed"]  # la 41 no sustituye a la que falta
    async with ctx.sessions() as db:
        f = await db.scalar(select(Forecast).where(Forecast.bar == 0))
        f.status, f.result = "closed", 0.03
        await db.commit()
    view = (await client.get("/api/bot/forecast")).json()
    assert view["over"] and view["passed"] and "ha pasado" in view["headline"]


def test_frozen_model():
    assert len(model.MODEL["trees"]) == 150 and json.dumps(model.MODEL)
    assert abs(model.predict([1, 3, 0, 0.1, 0.05, 3, 0, 0.05, 0.04, 0.02, 0.05, 0.01])) < 0.3
