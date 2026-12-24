from datetime import UTC, datetime

import pytest
from conftest import make_rows, set_price
from test_bot import market  # noqa: F401
from test_leverage import balance

from app.bot import fast
from app.db.models import RiskSettings

URL = "/api/bot/fast"
EUR = "EUR/USD"


def at(*when):
    return datetime(*when, tzinfo=UTC).timestamp()


def quiet(pace, seconds, price=1.0):
    """Precios que se mueven un poco arriba y abajo."""
    for i in range(seconds):
        pace._push(price * (1 + (0.00004 if i // 60 % 2 else -0.00004)))
    return pace


@pytest.fixture
async def eur(client, ctx, provider, market):  # noqa: F811
    provider.prices |= {EUR: 1.0, "PAXG/USD": 3600.0}
    for p, k in ((EUR, 1.0), ("PAXG/USD", 3600.0)):
        provider.candles[(p, "1m")] = make_rows([k * (1 + 0.0001 * (i % 2)) for i in range(120)], "1m", market.now[0])

    async def price(p, symbol=EUR):
        await set_price(ctx, provider, symbol, p)
        for q in ctx.market.quotes.values():
            q.bid, q.ask, q.received_at = q.last * 0.99999, q.last * 1.00001, market.now[0]

    return price


def seen(side=1, checks=("hour", "minute", "room"), move=0.001, new=True):
    return {"side": side, "checks": list(checks), "found": True, "new": new, "hour": 2.0, "minute": 5.0, "move": move, "room": 9.0, "close": 1.0}


async def view(client):
    return (await client.get(URL)).json()


def test_forex_hours():
    assert not fast.market_open(at(2026, 12, 24, 22, 30)) and not fast.market_open(at(2026, 12, 25, 12)) and fast.market_open(at(2026, 12, 24, 20))
    assert not fast.market_open(at(2026, 12, 26, 12)) and not fast.market_open(at(2026, 12, 27, 21)) and fast.market_open(at(2026, 12, 27, 22, 1))
    assert fast.reopens(at(2026, 12, 25, 12)) == at(2026, 12, 27, 22)
    assert fast.market_open(at(2026, 7, 10, 20, 59)) and not fast.market_open(at(2026, 7, 10, 21, 1))


def test_it_sees_a_burst_only_with_enough_history():
    pace = quiet(fast.Pace(), 500)
    assert pace.read(0.0001) is None
    quiet(pace, 3700)
    calm = pace.read(0.0001)
    assert not calm["found"] and abs(calm["minute"]) < 3
    for _ in range(5):
        pace._push(1.003)
    up = pace.read(0.0001)
    assert up["found"] and up["side"] == 1 and {"minute", "hour"} <= set(up["checks"])
    for _ in range(5):
        pace._push(0.994)
    assert pace.read(0.0001)["side"] == -1
    assert not pace.read(1.0)["found"]  # si operar cuesta más de lo que se mueve, no es una ocasión


def test_a_cut_in_prices_is_not_a_burst():
    rows = make_rows([1.0 + i * 1e-5 for i in range(120)], "1m", 1_800_000_000)
    pace = fast.Pace()
    assert not pace.add(1_800_000_000, 1.0)
    pace.fill(rows)
    assert len(pace._seen) == 3601 and abs(pace.at - 1_800_000_000) <= 60 and pace.read(1e-6)
    assert pace.add(1_800_000_030, 1.002) and pace.at == 1_800_000_030
    assert not pace.add(1_800_000_400, 1.5)
    pace.fill([r for i, r in enumerate(rows) if not 50 < i < 90])
    assert len(pace._seen) < 1900  # lo de antes del corte no cuenta


async def test_it_opens_big_and_closes_by_itself(client, ctx, market, eur):  # noqa: F811
    b = (await client.put(URL, json={"enabled": True, "leverage": 30})).json()
    assert b["budget"] == 500 and b["enabled"] and b["levels"] == [30, 50, 100, 200, 500]
    assert {EUR, "PAXG/USD"} <= set(await ctx.live._followed())
    await eur(1.0)
    await eur(3600.0, "PAXG/USD")
    await ctx.fast._decide(1, {EUR: seen()}, {EUR: seen()})
    b = await view(client)
    t = b["open"][0]
    assert t["value"] == pytest.approx(500 * 0.95 * 30, rel=0.001) and b["margin"] == pytest.approx(475, rel=0.001) and "x30" in t["why"] and len(t["why"]) < 600
    assert b["fees"] == pytest.approx(t["value"] * (0.00009 + 2 * 0.00001), rel=0.01) and b["pnl"] == pytest.approx(-b["fees"], abs=0.02)
    assert b["readings"][0]["action"] == "hold"
    await ctx.fast._decide(1, {EUR: seen()}, {EUR: seen()})
    assert len((await view(client))["open"]) == 1  # no repite la misma
    await eur(1.0031)
    await ctx.fast.tick()
    b = await view(client)
    assert b["closed"][0]["exit_label"] == "Ganancia buscada" and b["closed"][0]["pnl"] == pytest.approx(14250 * 0.0031 - 1.57, rel=0.02)
    assert "acertó y ganó" in b["closed"][0]["story"] and b["closed"][0]["saw"] and "ha ganado en 1" in b["day"]["text"]
    balance(b)
    await ctx.fast._decide(1, {EUR: seen(-1)}, {EUR: seen(-1, ("minute", "room"))})
    assert (await view(client))["margin"] == pytest.approx(b["equity"] * 0.6, rel=0.01)
    market.now[0] += 901
    await eur(1.0031)
    await eur(3600.0, "PAXG/USD")
    await ctx.fast.tick()
    b = await view(client)
    assert b["closed"][0]["exit_label"] == "Pasaron 15 minutos" and b["lessons"]["total"]["trades"] == 2 and b["lessons"]["clear"][0]["name"].endswith("de 3 condiciones")


async def test_gold_is_capped_only_at_the_european_level(client, ctx, eur):
    await client.put(URL, json={"enabled": True, "leverage": 30})
    await eur(1.0)
    await eur(3600.0, "PAXG/USD")
    await ctx.fast.symbols()
    await ctx.fast._decide(1, {"PAXG/USD": seen()}, {"PAXG/USD": seen()})
    assert (await view(client))["open"][0]["leverage"] == 20
    assert (await client.put(URL, json={"enabled": True, "leverage": 500})).json()["spreads"][3]["leverage"] == 500
    assert (await client.put(URL, json={"enabled": True, "leverage": 7})).status_code == 400


async def test_the_broker_closes_it_and_a_new_attempt_starts(client, ctx, eur):
    await client.put(URL, json={"enabled": True, "leverage": 500})
    await eur(1.0)
    await eur(3600.0, "PAXG/USD")
    await ctx.fast.symbols()
    await ctx.fast._decide(1, {EUR: seen()}, {EUR: seen()})
    await eur(0.9989)
    await ctx.fast.tick()
    b = await view(client)
    assert b["attempt"] == 1 and b["open"] == [] and b["closed"][0]["exit_label"] == "Liquidada" and 0 < b["equity"] < 250  # le queda algo y sigue
    await ctx.fast._decide(1, {EUR: seen()}, {EUR: seen()})
    await eur(0.9)  # un salto enorme: pierde más de lo que tenía, pero no debe nada
    await ctx.fast.tick()
    b = await view(client)
    assert b["attempt"] == 2 and b["equity"] == 500 and b["enabled"] and b["leverage"] == 500 and b["open"] == []
    assert b["attempts"][0]["final"] == 0 and b["attempts"][0]["trades"] == 2 and b["attempts"][0]["result"] == "ruin"


async def test_stop_restart_and_emergency(client, ctx, eur):
    await client.put(URL, json={"enabled": True, "leverage": 50})
    await eur(1.0)
    await eur(3600.0, "PAXG/USD")
    await ctx.fast.symbols()
    assert (await client.post(URL + "/restart")).status_code == 409
    async with ctx.sessions() as db:
        (await db.get(RiskSettings, 1)).kill_switch = True
        await db.commit()
    await ctx.fast._decide(1, {EUR: seen()}, {EUR: seen()})
    b = await view(client)
    assert b["open"] == [] and "emergencia" in b["headline"]
    async with ctx.sessions() as db:
        (await db.get(RiskSettings, 1)).kill_switch = False
        await db.commit()
    await ctx.fast._decide(1, {EUR: seen()}, {EUR: seen()})
    assert (await client.post(URL + "/restart")).status_code == 409
    b = (await client.post(URL + "/stop")).json()
    assert not b["enabled"] and b["open"] == [] and len(b["closed"]) == 1
    b = (await client.post(URL + "/restart")).json()
    assert b["enabled"] and b["attempt"] == 2 and b["attempts"][0]["result"] == "manual" and b["equity"] == 500


async def test_the_whole_second_by_second_path(client, ctx, market, eur):  # noqa: F811
    await client.put(URL, json={"enabled": True, "leverage": 100})
    await eur(1.0)
    await ctx.fast.prepare()
    market.now[0] += 1
    await eur(1.0)
    await ctx.fast.step()
    assert (await view(client))["open"] == []
    for i in range(6):
        market.now[0] += 1
        await eur(1.002 if i else 1.0)
        await eur(3600.0, "PAXG/USD")
        await ctx.fast.step()
        await ctx.fast.tick()
    b = await view(client)
    assert len(b["open"]) + len(b["closed"]) == 1 and b["diary"][-1]["kind"] == "on" and b["late_since"] is None
