import itertools
from datetime import UTC, datetime

import pytest
from bots import WEDNESDAY, balance
from conftest import set_price

from app.bot import turbo
from app.db.models import TurboBot, TurboTrade

URL, BTC, GOLD = "/api/bot/turbo", "BTC/USD", "PAXG/USD"


@pytest.fixture
def play(ctx, provider, monkeypatch):
    """Una hora de precios casi quietos, y después cada segundo el que se pida."""
    monkeypatch.setitem(turbo.SPREADS, "BTC", 0.0)
    monkeypatch.setattr(type(provider), "fetch_quotes", tight(provider))
    now = [float(WEDNESDAY)]
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])
    monkeypatch.setattr(turbo, "SLIP", 0.0)
    wave = itertools.cycle((0.0, 0.0001))
    for s in (BTC, GOLD):
        provider.prices.setdefault(s, 1000.0)
        provider.candles[(s, "1m")] = [[int(now[0]) - 60 * k, *(provider.prices[s] * (1 + next(wave)),) * 4, 1.0] for k in range(121, 0, -1)]
    bot = ctx.bots["turbo"]

    async def second(price: float | None = None, symbol: str = BTC, seconds: int = 1) -> dict:
        for _ in range(seconds):
            now[0] += 1
            await set_price(ctx, provider, symbol, price or provider.prices[symbol])
            await bot.prepare()
            await bot.tick()
            await bot.step()
        return await bot.view(1)

    second.now = now
    return second


def tight(provider):
    from app.providers.base import Quote

    async def quotes(self, symbols=None):
        return {s: Quote(s, self.name, s, p, p, p) for s, p in self.prices.items() if symbols is None or s in symbols}

    return quotes


def test_it_measures_the_last_minute_against_the_usual():
    pace = turbo.Pace()
    assert not pace.add(1000, 100.0) and pace.burst() is None
    pace.fill([[60 * i, *(100.0 + 0.02 * (i % 2),) * 4, 1.0] for i in range(120)])
    assert abs(pace.burst()) < 2
    t = pace.at
    assert pace.add(t + 1, 100.2) and pace.burst() > 5 and pace.at == t + 1
    assert not pace.add(t + 400, 100.0)


def test_the_broker_wall():
    # 475 de garantía a x500: 237.500 movidos y 262,5 de margen hasta el cierre
    assert turbo.TurboService._wall(500, 475, [(237.5, 1000.0, 1)], 1000.0) == pytest.approx(1000 - 262.5 / 237.5)
    assert turbo.TurboService._wall(500, 475, [(237.5, 1000.0, -1)], 1000.0) > 1000


async def test_it_plays_adds_and_takes_what_it_wins(client, ctx, play):
    r = (await client.put(URL, json={"enabled": True})).json()
    assert r["leverage"] == 500 and r["levels"] == [50, 100, 200, 500]
    b = await play(seconds=5)
    assert b["open"] == [] and "Espera un arreón" in b["headline"] and len(b["curve"]) == 5
    b = await play(1002.0)
    assert len(b["open"]) == 1 and b["open"][0]["side"] == 1 and b["moved"] == pytest.approx(237_500) and b["liquidation_drop_pct"] == pytest.approx(0.1105, abs=0.001)
    p = 1002.0
    for _ in range(12):
        p *= 1.0008
        b = await play(p)
        if not b["open"]:
            break
        balance(b)
    # la jugada se cierra con 4.000: retira todo menos 500 y sigue en el mismo intento
    assert b["attempt"] == 1 and b["enabled"] and b["equity"] == pytest.approx(500) and b["open"] == [] and len(b["closed"]) == 5
    assert b["taken"] >= 3500 and b["safe"] == pytest.approx(b["taken"], abs=0.01) and b["pnl"] == pytest.approx(b["taken"]) and b["curve"][-1] >= 4000
    assert (await play())["safe"] == b["safe"]  # solo se retira una vez
    events = (await client.get("/api/alerts/events")).json()["events"]
    assert len(events) == 1 and "Retira" in events[0]["message"]


async def test_it_loses_everything_never_owes_and_starts_again(client, ctx, play):
    cash = (await client.get("/api/paper/account")).json()["cash"]
    await client.put(URL, json={"enabled": True})
    await play(seconds=2)
    await play(998.0)
    b = await play(1030.0)  # un salto mucho mayor que su garantía
    assert b["attempt"] == 2 and b["attempts"][0]["result"] == "ruin" and b["attempts"][0]["final"] == 0 and b["totals"]["got"] == 0
    assert b["enabled"] and b["equity"] == 500 and "perdido casi todo" in " ".join(d["text"] for d in b["diary"])
    assert (await client.get("/api/alerts/events")).json()["events"] == [] and (await client.get("/api/paper/account")).json()["cash"] == cash


async def test_the_broker_closes_at_half_the_margin_and_it_goes_on(client, play):
    await client.put(URL, json={"enabled": True})
    await play(seconds=2)
    await play(1002.0)
    b = await play(1002.0 * (1 - 0.00112))
    assert b["open"] == [] and b["attempt"] == 1 and b["closed"][0]["exit_label"] == "Liquidada" and 200 < b["equity"] < 240
    balance(b)


async def test_it_closes_after_an_hour(client, play):
    await client.put(URL, json={"enabled": True})
    await play(seconds=2)
    await play(1002.0)
    play.now[0] += turbo.HOLD
    b = await play(1002.1)
    assert b["open"] == [] and b["closed"][0]["exit_label"] == "Se acabó el tiempo"


async def test_costs_are_paid(client, play, monkeypatch):
    monkeypatch.setitem(turbo.SPREADS, "BTC", 0.02)
    await client.put(URL, json={"enabled": True})
    await play(seconds=2)
    b = await play(1002.0)
    assert b["fees"] == pytest.approx(237_500 * 0.0002) and b["equity"] == pytest.approx(500 - 47.5)


async def test_gold_only_while_the_world_market_is_open(client, play):
    await client.put(URL, json={"enabled": True})
    play.now[0] += 3 * 86400  # sábado
    b = await play(1005.0, GOLD, seconds=2)
    assert b["open"] == [] and "cerrado" in next(s["text"] for s in b["sees"] if s["symbol"] == GOLD)


async def test_stop_sells_and_the_emergency_stop_holds_it(client, ctx, play):
    await client.put(URL, json={"enabled": True, "leverage": 50})
    await play(seconds=2)
    b = await play(1002.0)
    assert b["moved"] == pytest.approx(23_750)
    b = (await client.post(f"{URL}/stop")).json()
    assert not b["enabled"] and b["open"] == [] and b["closed"][0]["exit_label"] == "Vender todo y apagar"
    b = (await client.post(f"{URL}/restart")).json()
    assert b["enabled"] and b["attempts"][0]["result"] == "manual" and b["equity"] == 500
    await client.post("/api/risk/emergency-stop", json={"close_positions": True})
    await play(seconds=70)
    b = await play(1010.0)
    assert b["open"] == []
    async with ctx.sessions() as db:
        assert (await db.get(TurboTrade, 1)).run == 1


def plays(run: int, symbol: str, results: list[float]) -> list[TurboTrade]:
    at = datetime.fromtimestamp(WEDNESDAY, UTC)
    return [
        TurboTrade(
            user_id=1, run=run, key=f"{symbol}-{run}-{i}", symbol=symbol, provider="kraken", status="closed", leverage=500, side=1, qty=237.5, entry_price=1000, stop_loss=999, fees=1, funding=0,
            funded_at=0, why="", seen={"how": "arreón", "until": i, "first": 1000, "target": 1010}, opened_at=at, closed_at=at, exit_price=999, exit_reason="liquidation", pnl=r,
        )
        for i, r in enumerate(results)
    ]  # fmt: skip


async def test_it_learns_from_every_play_what_to_let_pass(client, ctx, provider, play, monkeypatch):
    monkeypatch.setitem(turbo.SPREADS, "SOL", 0.0)
    provider.prices["SOL/USD"] = 1000.0
    provider.candles[("SOL/USD", "1m")] = provider.candles[(BTC, "1m")]
    async with ctx.sessions() as db:
        db.add_all([*plays(1, "SOL/USD", [-300.0] * 25), *plays(2, BTC, [-100.0] * 25)])
        await db.commit()
    await client.put(URL, json={"enabled": True})
    b = await play(symbol="SOL/USD", seconds=3)
    groups = {g["name"]: g for g in b["learned"]["groups"]}
    assert b["learned"]["trades"] == 50 and groups["Solana"]["avoided"] and not groups["Bitcoin"]["avoided"] and groups["Solana"]["change_pct"] < groups["Bitcoin"]["change_pct"] - 10
    assert "Ha repasado sus 50 jugadas" in b["learned"]["log"][0]["text"] and "Solana" in b["learned"]["log"][0]["text"]
    bot, burst = ctx.bots["turbo"], {"SOL/USD": 4.0}
    for _ in range(turbo.RETRY - 1):
        await bot._decide(1, burst)
    assert (await bot.view(1))["open"] == []
    await bot._decide(1, burst)
    b = await bot.view(1)
    assert len(b["open"]) == 1 and "juega uno de cada 5" in b["open"][0]["why"]
    b = await play(998.0, symbol="SOL/USD")
    assert b["open"] == [] and b["learned"]["trades"] == 51 and "Ha perdido" in b["learned"]["log"][0]["text"] and "menos de Solana" in b["learned"]["log"][0]["text"]
    await bot._decide(1, burst | {BTC: 3.5})
    assert [t["symbol"] for t in (await bot.view(1))["open"]] == [BTC]


async def test_what_it_took_is_never_played_again(client, ctx, play):
    await client.put(URL, json={"enabled": True})
    await play(seconds=2)
    b = await play(1002.0)
    assert b["taken"] == 0 and b["equity"] == pytest.approx(500)
    play.now[0] += turbo.HOLD
    b = await play(1002.5)  # gana poco y se acaba el tiempo: también se retira
    taken = b["taken"]
    assert 50 < taken < 300 and b["equity"] == pytest.approx(500) and "Retira" in b["diary"][0]["text"]
    await ctx.bots["turbo"]._decide(1, {BTC: 4.0})
    b = await ctx.bots["turbo"].view(1)
    assert b["open"][0]["value"] == pytest.approx(237_500)  # juega con 500, no con lo ganado
    b = await play(900.0)
    assert b["attempt"] == 2 and b["equity"] == 500 and b["taken"] == 0 and b["safe"] == pytest.approx(taken, abs=0.01)
    assert b["attempts"][0]["final"] == b["attempts"][0]["taken"] == pytest.approx(taken, abs=0.01) and b["totals"]["reached"] == 0
    assert "ya retirados" in " ".join(d["text"] for d in b["diary"])


async def test_what_it_won_before_the_rule_counts_as_taken(client, ctx, play):
    await client.put(URL, json={"enabled": True})
    async with ctx.sessions() as db:
        row = await db.get(TurboBot, 1)
        row.state = row.state | {"attempts": [{"result": "ruin", "final": 40.0}, {"result": "goal", "final": 4002.98}]}
        await db.commit()
    assert (await ctx.bots["turbo"].view(1))["safe"] == 4002.98
    await ctx.bots["turbo"]._take((await ctx.bots["turbo"]._load(1))[0], 100.0)
    assert (await ctx.bots["turbo"].view(1))["safe"] == 4102.98
