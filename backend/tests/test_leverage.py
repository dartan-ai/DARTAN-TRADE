import pytest
from conftest import set_price
from sqlalchemy import select
from test_bot import DAY, market, reading, walk  # noqa: F401

from app.analysis.indicators import frame
from app.bot import live, rules
from app.db.models import LeverageTrade

ON = {"enabled": True, "budget": 200, "daily_loss_pct": 2, "leverage": 5, "minute": False, "both": True}
URL = "/api/bot/leverage"


async def view(client):
    return (await client.get(URL)).json()


@pytest.fixture
def lev(ctx, market):  # noqa: F811
    async def day(**scores):
        await market(**scores)
        await ctx.leverage.step()

    day.now = market.now
    return day


def balance(b):
    """El dinero cuadra con la suma de sus operaciones."""
    assert b["equity"] == pytest.approx(b["budget"] + sum(t["pnl"] for t in (*b["open"], *b["closed"])))


async def test_starts_off_at_the_lowest_level_and_shows_every_result(client, ctx, lev):
    await lev()
    b = await view(client)
    assert not b["enabled"] and b["equity"] == 500 and b["leverage"] == 2 and b["minute"] and b["open"] == []
    assert b["levels"] == [2, 3, 5, 10] and [x["leverage"] for x in b["evidence"]["levels"]] == [1, *b["levels"]]


async def test_moves_more_than_it_puts_and_leaves_the_first_bot_alone(client, ctx, lev):
    cash = (await client.get("/api/paper/account")).json()["cash"]
    assert (await client.put(URL, json=ON)).status_code == 200
    await lev()
    await ctx.leverage.step()
    b = await view(client)
    assert len(b["open"]) == 2 and all(t["leverage"] == 5 and 50 <= t["value"] <= 251 for t in b["open"])
    assert b["margin"] == pytest.approx(b["moved"] / 5) and b["margin"] <= 120 and b["risk_pct"] == 10
    assert b["fees"] == pytest.approx(b["moved"] * 0.0005, rel=0.02)
    assert "x5" in b["open"][0]["why"]
    balance(b)
    assert (await client.get("/api/paper/account")).json()["cash"] == cash and (await client.get("/api/bot")).json()["open"] == []


async def test_funding_is_charged_by_time(client, ctx, lev):
    await client.put(URL, json=ON)
    await lev(ETH=0)
    paid = (await view(client))["funding"]
    lev.now[0] += DAY / 2
    await set_price(ctx, ctx.providers[0], "BTC/USD", ctx.providers[0].prices["BTC/USD"])
    b = await view(client)
    assert paid == pytest.approx(0, abs=1e-6) and b["funding"] == pytest.approx(b["moved"] * 0.0003 / 2)
    await ctx.leverage.tick()
    assert (await view(client))["funding"] == pytest.approx(b["funding"])
    balance(b)


async def test_stop_and_end_of_the_rise(client, ctx, provider, lev):
    await client.put(URL, json=ON)
    await lev()
    await set_price(ctx, provider, "BTC/USD", 700)
    await ctx.leverage.tick()
    b = await view(client)
    assert [t["exit_label"] for t in b["closed"]] == ["Límite de pérdida"] and -35 < b["closed"][0]["pnl"] < -25
    assert "límite de pérdida" in b["diary"][0]["text"]
    t, d = b["closed"][0], b["day"]
    assert t["story"].startswith("Apostó a que subiría y el precio bajó un ") and "falló y perdió" in t["story"] and t["moved"] == pytest.approx(t["qty"] * t["entry_price"])
    assert (d["closed"], d["wins"]) == (1, 0) and d["pnl"] == pytest.approx(t["pnl"]) and d["costs"] == pytest.approx(t["fees"] + t["funding"]) and "ha ganado en 0" in d["text"]
    await ctx.leverage.step()
    assert (await view(client))["paused"]
    await lev(ETH=1, BTC=1)
    b = await view(client)
    assert b["open"] == [] and b["closed"][0]["exit_label"] == "La subida se ha acabado"
    balance(b)


async def test_liquidation_loses_everything_but_never_more(client, ctx, provider, lev):
    await client.put(URL, json={**ON, "leverage": 10})
    await lev()
    b = await view(client)
    assert 0 < b["liquidation_drop_pct"] < 50
    for s in ("BTC/USD", "ETH/USD"):  # un hueco enorme: ni el límite de pérdida llega a tiempo
        await set_price(ctx, provider, s, provider.prices[s] * 0.4)
    await ctx.leverage.tick()
    b = await view(client)
    assert b["equity"] == pytest.approx(0, abs=1e-6) and b["liquidated"] and not b["enabled"] and b["open"] == []
    assert {t["exit_label"] for t in b["closed"]} == {"Liquidada"} and "Liquidado" in b["diary"][0]["text"] and all("a la fuerza" in t["story"] for t in b["closed"])
    assert (await client.put(URL, json=ON)).status_code == 409
    b = (await client.post(f"{URL}/restart")).json()
    assert b["equity"] == 200 and b["run"] == 2 and b["closed"] == [] and not b["liquidated"]
    async with ctx.sessions() as db:
        assert len((await db.scalars(select(LeverageTrade))).all()) == 2  # el intento perdido no se borra


async def test_a_rise_can_liquidate_the_shorts(client, ctx, provider, lev):
    await client.put(URL, json={**ON, "leverage": 10})
    await lev(BTC=-4, ETH=-4)
    b = await view(client)
    drop = b["liquidation_drop_pct"] / 100
    assert all(t["side"] == -1 for t in b["open"]) and 0 < drop < 0.5
    assert b["equity"] - b["moved"] * drop == pytest.approx(0.05 * b["moved"] * (1 + drop))
    for s in ("BTC/USD", "ETH/USD"):
        await set_price(ctx, provider, s, provider.prices[s] * 1.7)
    await ctx.leverage.tick()
    b = await view(client)
    assert b["liquidated"] and b["equity"] == pytest.approx(0, abs=1e-6) and b["funding"] == 0


async def test_sells_the_excess_and_the_accounts_still_match(client, ctx, provider, lev):
    await client.put(URL, json=ON)
    await lev(ETH=0)
    before = await view(client)
    lev.now[0] += DAY / 4
    await set_price(ctx, provider, "BTC/USD", provider.prices["BTC/USD"] * 1.6)
    trade = (await view(client))["open"][0]
    assert trade["value"] / 5 / (await view(client))["equity"] < 0.35  # con ganancias el dinero crece casi igual
    async with ctx.sessions() as db:
        row = await db.scalar(select(LeverageTrade))
        row.qty *= 12
        await db.commit()
    await lev()
    b = await view(client)
    (left,), (part,) = b["open"], b["closed"]
    assert part["exit_label"] == "Pesaba demasiado" and left["value"] / 5 / b["equity"] == pytest.approx(0.25, abs=0.01)
    assert left["qty"] + part["qty"] == pytest.approx(before["open"][0]["qty"] * 12)
    balance(b)


async def test_stop_and_emergency_close_it_too(client, ctx, lev):
    await client.put(URL, json=ON)
    await lev()
    b = (await client.post(f"{URL}/stop")).json()
    assert not b["enabled"] and b["open"] == [] and len(b["closed"]) == 2
    await client.put(URL, json=ON)
    await lev()
    assert len((await view(client))["open"]) == 2
    assert (await client.post("/api/risk/emergency-stop", json={})).status_code == 200
    assert (await view(client))["open"] == []
    await client.put(URL, json=ON)
    await lev()
    b = await view(client)
    assert b["open"] == [] and any("emergencia" in r["text"] for r in b["readings"])


async def test_bad_settings_are_rejected(client):
    for bad in ({"leverage": 7}, {"leverage": 50}, {"budget": 10}, {"daily_loss_pct": 0}):
        assert (await client.put(URL, json={**ON, **bad})).status_code in (400, 422)
    assert (await client.post(f"{URL}/restart")).status_code == 409


# ---- cada minuto ----------------------------------------------------------------------------
def test_reading_today_halfway_matches_the_close():
    df = frame(walk())
    closed = rules.read(df.iloc[:-1])
    today = walk()[-1]
    up, _ = live.prepare(walk()[:-1]).at(today[4], today[2], today[3])
    assert up == [k for k, ok in rules.read(df).checks.items() if ok] and closed.move == live.prepare(walk()[:-1]).move


@pytest.mark.parametrize("which", ["bot", "leverage"])
async def test_buys_within_the_day_only_if_asked(client, ctx, lev, which):
    url = URL if which == "leverage" else "/api/bot"
    service = getattr(ctx, which)
    await client.put(url, json={**ON, "minute": False})
    await lev(BTC=2, ETH=2)
    for minute, expected in ((False, 0), (True, 1), (True, 1)):
        lev.now[0] += 60
        ctx.eye.now = {"BTC/USD": reading(2, ctx.providers[0].prices["BTC/USD"]), "ETH/USD": reading(3, ctx.providers[0].prices["ETH/USD"])}
        ctx.eye.at = lev.now[0]
        assert (await client.put(url, json={**ON, "minute": minute})).json()["minute"] is minute
        await set_price(ctx, ctx.providers[0], "ETH/USD", ctx.providers[0].prices["ETH/USD"])
        await service.step()
        assert len((await client.get(url)).json()["open"]) == expected
    b = (await client.get(url)).json()
    assert "ETH/USD" in b["headline"] and b["now"]["coins"][0]["symbol"] == "ETH/USD" and b["now"]["leader"] == {"up": 2, "down": 0}
    lev.now[0] += 3600  # una lectura vieja no sirve
    assert (await client.get(url)).json()["now"]["at"] is None


async def test_the_eye_looks_every_second_and_survives_a_failure(client, ctx, provider, monkeypatch):
    rows = walk()
    rows.append([rows[-1][0] + DAY, 100.0, 130.0, 90.0, 120.0, 5.0])  # la vela de hoy, a medias
    provider.candles[("BTC/USD", "1d")] = rows
    clock = [ctx.market._clock()]
    if clock[0] % DAY < 10:
        clock[0] += 10
    monkeypatch.setattr(ctx.market, "_clock", lambda: clock[0])
    await ctx.eye.refresh()
    for price in (120, 121):
        await set_price(ctx, provider, "BTC/USD", price)
        await ctx.eye.look()
        assert ctx.eye.current()["BTC/USD"].close == price and "ETH/USD" not in ctx.eye.now
    assert (await client.get("/api/bot")).json()["now"]["coins"][0]["checks"] and ctx.eye.watching()
    clock[0] += 60  # sin precios nuevos no inventa nada
    await ctx.eye.look()
    assert ctx.eye.current() == {}


@pytest.mark.parametrize("which", ["bot", "leverage"])
async def test_it_also_closes_and_opens_again_within_the_day(client, ctx, provider, lev, which):
    url, service = (URL if which == "leverage" else "/api/bot"), getattr(ctx, which)

    async def second(eth):
        lev.now[0] += 1
        for s in ("BTC/USD", "ETH/USD"):
            await set_price(ctx, provider, s, provider.prices[s])
        ctx.eye.now = {"BTC/USD": reading(2, provider.prices["BTC/USD"]), "ETH/USD": reading(eth, provider.prices["ETH/USD"])}
        ctx.eye.at = lev.now[0]
        await service.step()
        return (await client.get(url)).json()

    await client.put(url, json={**ON, "minute": True})
    await lev(BTC=2, ETH=2)
    b = await second(3)
    assert len(b["open"]) == 1, (b["readings"], b["headline"])
    b = await second(1)
    assert b["open"] == [] and b["closed"][0]["exit_label"] == "La subida se ha acabado" and "cerrar ETH/USD" in b["headline"]
    assert len((await second(4))["open"]) == 1  # al segundo siguiente puede volver
    balance((await client.get(url)).json())


async def test_more_money_makes_what_it_has_bigger_without_counting_as_a_win(client, ctx, provider, lev):
    async def second(eth=3):
        lev.now[0] += 1
        for s in ("BTC/USD", "ETH/USD"):
            await set_price(ctx, provider, s, provider.prices[s])
        ctx.eye.now = {"BTC/USD": reading(2, provider.prices["BTC/USD"]), "ETH/USD": reading(eth, provider.prices["ETH/USD"])}
        ctx.eye.at = lev.now[0]
        await ctx.leverage.step()
        return await view(client)

    now = {**ON, "minute": True, "leverage": 2, "daily_loss_pct": 100}
    await client.put(URL, json=now)
    await lev(BTC=2, ETH=2)
    before = (await second())["open"][0]
    lost = (await view(client))["pnl"]
    await client.put(URL, json={**now, "budget": 500})
    b = await view(client)
    assert b["equity"] == pytest.approx(500 + lost) and b["pnl"] == pytest.approx(lost)
    for eth, times in ((2, 1), (3, 2.5), (3, 2.5)):  # solo agranda lo que sigue viendo claro, y una vez
        b = await second(eth)
        assert len(b["open"]) == 1 and b["open"][0]["value"] == pytest.approx(before["value"] * times, rel=0.03)
    t = b["open"][0]
    assert t["stop_loss"] == before["stop_loss"] and t["fees"] == pytest.approx(before["fees"] * 2.5, rel=0.03) and "agrandó" in t["why"]
    assert "Agranda" in b["diary"][0]["text"] and b["margin"] <= 0.95 * b["equity"]
    balance(b)
