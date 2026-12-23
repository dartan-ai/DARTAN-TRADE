import time
from datetime import UTC, datetime

import numpy as np
import pytest
from conftest import make_rows, set_price

from app.analysis.indicators import frame
from app.db.models import NewsItem
from app.moves import rules
from app.moves.service import EVIDENCE, read

HOUR = 3600


def walk(n=719, seed=3, size=0.004, jump=0.0, at=1, base=100.0, end=None):
    """Precio tranquilo con un salto en la vela que está `at` posiciones antes del final."""
    r = np.random.default_rng(seed).normal(0, size, n)
    r[-at] += np.log1p(jump)
    return make_rows(list(base * np.exp(np.cumsum(r))), "1h", end)


# ---- reglas -------------------------------------------------------------------------
def test_reading_does_not_change_when_the_future_arrives():
    df = rules.hours(frame(walk(1500, size=0.01)))
    full, part = rules.table(df), rules.table(df.iloc[:1000])
    np.testing.assert_allclose(full.iloc[:1000].to_numpy(dtype=float), part.to_numpy(dtype=float))
    assert (rules.starts(full)[:1000] == rules.starts(part)).all() and rules.starts(full).any()


def test_a_move_is_told_once_and_only_if_strong():
    t = rules.table(rules.hours(frame(walk(jump=0.2, at=30))))
    assert list(np.flatnonzero(rules.starts(t))) == [len(t) - 30]
    calm = rules.table(rules.hours(frame(walk(size=0.0005, jump=0.03, at=30))))
    assert calm["times"].max() > rules.HUGE and not rules.starts(calm).any()  # muchas veces lo normal, pero menos del 5 %


def test_hours_without_trades_keep_the_price():
    rows = walk(jump=-0.2, at=5)
    r = read("BTC/USD", [x for i, x in enumerate(rows) if i % 60])
    whole = read("BTC/USD", rows)
    assert r.moves[0].time == whole.moves[0].time and r.change == pytest.approx(whole.change, abs=0.02)
    assert read("BTC/USD", rows[-rules.NEED + 1 :]) is None and read("BTC/USD", []) is None


def test_evidence_says_what_the_screen_claims():
    after = EVIDENCE["after"]
    assert set(after) == {"up_strong", "up_huge", "down_strong", "down_huge", "usual"} and all([r["h"] for r in g] == [24, 168] for g in after.values())
    assert after["up_huge"][0]["up"] < 40 and after["up_huge"][0]["mid"] < 0  # textos: «lo más habitual fue que bajara»
    assert abs(after["up_strong"][0]["up"] - after["usual"][0]["up"]) < 6 and abs(after["down_strong"][0]["up"] - 50) < 5
    assert len(EVIDENCE["rules"]) == 10 and all(r["final"] < EVIDENCE["budget"] and r["mean_pct"] < 0 for r in EVIDENCE["rules"])


# ---- servicio ---------------------------------------------------------------------------
@pytest.fixture
def clock(ctx, provider, monkeypatch):
    now = [time.time() // HOUR * HOUR + 60]
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])

    def put(**jumps):
        for i, (b, j) in enumerate(jumps.items()):
            provider.candles[(f"{b}/USD", "1h")] = walk(seed=i + 3, size=0.006, jump=j, end=now[0])
        ctx.market._candles.clear()

    put.now = now
    return put


async def moves(client):
    return (await client.get("/api/moves")).json()


async def told(client):
    return [e for e in (await client.get("/api/alerts/events")).json()["events"] if e["kind"] == "strong_move"]


async def test_warns_once_explains_and_never_trades(client, ctx, provider, clock):
    assert (await moves(client))["checked_at"] is None
    clock(BTC=0.2, ETH=0)
    await ctx.moves.step()
    await ctx.moves.step()
    (e,) = await told(client)
    assert "BTC/USD sube un" in e["message"] and "veces lo normal" in e["message"] and "de cada 100" in e["detail"] and "No es una oportunidad segura" in e["detail"]
    await set_price(ctx, provider, "BTC/USD", 1000)
    v = await moves(client)
    (m,) = v["moves"]
    assert m["group"] == "up_huge" and m["side"] == "up" and 15 < m["change_pct"] < 25 and m["news"] == []
    assert v["watched"] == 2 and [r["symbol"] for r in v["now"]] == ["BTC/USD", "ETH/USD"]
    assert (await client.get("/api/paper/account")).json()["positions"] == []


async def test_several_at_once_are_one_alert_and_the_next_waits(client, ctx, clock):
    clock(BTC=-0.08, ETH=-0.08)
    await ctx.moves.step()
    (e,) = await told(client)
    assert e["message"].startswith("Bajada fuerte en 2") and e["symbol"] is None and "ETH/USD (−" in e["detail"]
    for hours, jump, total in ((1, -0.08, 1), (1, -0.3, 2), (13, -0.08, 3)):  # espera, muy fuerte, ya ha pasado el rato
        clock.now[0] += hours * HOUR
        clock(BTC=jump, ETH=0)
        await ctx.moves.step()
        assert len(await told(client)) == total


async def test_old_moves_are_shown_without_alert(client, ctx, provider, clock):
    provider.candles[("BTC/USD", "1h")] = walk(jump=-0.2, at=10, end=clock.now[0])
    provider.candles[("ETH/USD", "1h")] = walk(300, end=clock.now[0])
    await ctx.moves.step()
    v = await moves(client)
    assert await told(client) == [] and [m["group"] for m in v["moves"]] == ["down_huge"] and v["without_history"] == ["ETH/USD"]


async def test_late_candle_is_retried(client, ctx, provider, clock):
    provider.candles[("BTC/USD", "1h")] = walk(jump=0.2, end=clock.now[0] - HOUR)
    await ctx.moves.step()
    assert await told(client) == []
    clock.now[0] += 61
    clock(BTC=0.2)
    await ctx.moves.step()
    assert len(await told(client)) == 1


async def test_news_of_that_asset_and_hours_only(client, ctx, clock):
    clock(BTC=0.2)
    at = lambda hours: datetime.fromtimestamp(clock.now[0] - hours * HOUR, UTC)  # noqa: E731
    async with ctx.sessions() as db:
        for title, asset, hours in (("cerca", "BTC", 3), ("otra", "ETH", 3), ("vieja", "BTC", 40)):
            db.add(NewsItem(source="coindesk", title=title, url=f"https://x.test/{title}", published_at=at(hours), topic="crypto", assets=[asset], words=[]))
        await db.commit()
    await ctx.moves.step()
    assert [n["title"] for n in (await moves(client))["moves"][0]["news"]] == ["cerca"]


async def test_new_accounts_get_the_alert_and_it_watches_everything(client):
    assert "strong_move" in [r["kind"] for r in (await client.get("/api/alerts/rules")).json()]
    r = await client.post("/api/alerts/rules", json={"kind": "strong_move", "symbol": "BTC/USD"})
    assert r.status_code == 201 and r.json()["symbol"] is None


async def test_needs_a_session(anon):
    assert (await anon.get("/api/moves")).status_code == 401
