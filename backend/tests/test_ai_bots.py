import pytest
from bots import ai, balance  # noqa: F401
from conftest import set_price
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.ai import size
from app.db.models import GoalBot, GoalTrade, LeverageTrade, PlainTrade

COINS = ("SOL", "XRP", "BNB", "ADA", "DOGE", "LINK")


async def view(client, name="plain") -> dict:
    return (await client.get(f"/api/bot/{name}")).json()


async def turn_on(client, name="plain", **body) -> None:
    r = await client.put(f"/api/bot/{name}", json={"enabled": True} | body)
    assert r.status_code == 200, r.text


async def test_the_bots_start_off_with_500_and_show_what_the_tests_gave(client):
    bots = (await client.get("/api/bot")).json()
    assert {b["id"]: (b["levels"], b.get("slots")) for b in bots} == {"goal": ([3], 8), "leverage": ([2, 3, 5], 8), "plain": ([1], 5), "practice": ([1], 8), "gold": ([1], None), "turbo": ([50, 100, 200, 500], 5)}
    for b in bots:
        if b["id"] == "turbo":
            continue  # sus pruebas cuentan intentos, no años
        assert not b["enabled"] and b["equity"] == b["budget"] == 500 and b["open"] == [] and b["headline"]
        assert [x["leverage"] for x in b["tested"]["levels"]] == b["levels"] and all(p["trades_day"] >= 3 for x in b["tested"]["levels"] for p in x["periods"]) and b["learned"]["trades"] == 0
    assert (await client.get("/api/bot/rapido")).status_code == 404 and (await client.put("/api/bot/goal", json={"enabled": True, "leverage": 50})).status_code == 400


def test_each_trade_gets_an_equal_part():
    assert size(500, 0, 1, 5) == 95 and size(500, 0, 3, 8) == 187.5
    assert size(500, 400, 1, 5) == 75 and size(500, 470, 1, 5) == 0  # nunca más de lo que tiene


async def test_it_opens_both_ways_at_once_and_closes_when_the_move_ends(client, ctx, provider, ai):  # noqa: F811
    provider.prices |= {"SOL/USD": 50.0, "XRP/USD": 2.0, "ADA/USD": 1.0}
    cash = (await client.get("/api/paper/account")).json()["cash"]
    await turn_on(client)
    await ai("plain", ETH=0.02, SOL=(-0.001, -1), XRP=(-0.003, 1), ADA=(None, 1, 1))
    b = await view(client)
    assert {(t["symbol"], t["side"]) for t in b["open"]} == {("ETH/USD", 1), ("SOL/USD", -1), ("XRP/USD", 1)}
    assert all(t["value"] == pytest.approx(95 if t["symbol"] != "XRP/USD" else 95 / 4, rel=0.01) and t["leverage"] == 1 for t in b["open"])  # si espera perder un 0,3 %, pone la cuarta parte and b["fees"] == pytest.approx(b["moved"] * 0.0005, rel=0.02)
    eth, sol = (next(t for t in b["open"] if t["symbol"] == s) for s in ("ETH/USD", "SOL/USD"))
    assert "ganar un 2,00 % de media después de costes" in eth["why"] and eth["stop_loss"] == pytest.approx(eth["entry_price"] * 0.9)
    assert "perder un 0,10 %" in sol["why"] and "para practicar" in sol["why"]
    xrp = next(s for s in b["sees"] if s["symbol"] == "XRP/USD")
    assert not xrp["good"] and b["sees"][0]["held"] and b["pace"] == "una hora"
    balance(b)
    assert (await client.get("/api/paper/account")).json()["cash"] == cash and (await view(client, "practice"))["open"] == []
    await ai("plain", ETH=0.02, SOL=(-0.001, -1))
    assert len((await view(client))["open"]) == 3  # no repite
    await set_price(ctx, provider, "SOL/USD", 45.0)
    await ai("plain", ETH=0.02, SOL=(None, -1, 1))
    b = await view(client)
    assert b["closed"] == [] and "dentro de 60 minutos" in next(s for s in b["sees"] if s["symbol"] == "SOL/USD")["text"]
    await ai("plain", hours=0.9, ETH=0.02, SOL=(-0.001, -1))  # vuelve: era una falsa alarma
    await ai("plain", hours=0.9, ETH=0.02, SOL=(None, -1, 1))
    assert (await view(client))["closed"] == [] and "El movimiento sigue" in next(s for s in (await view(client))["sees"] if s["symbol"] == "ETH/USD")["text"]
    await ai("plain", ETH=0.02, SOL=(None, -1, 1))  # lleva una hora parado
    b = await view(client)
    t = b["closed"][0]
    assert t["symbol"] == "SOL/USD" and t["pnl"] > 8 and t["exit_label"] == "La bajada se ha acabado" and "se ha acabado" in b["diary"][0]["text"]
    assert t["story"].startswith("Apostó a que bajaría y el precio bajó un ") and b["day"]["closed"] == 1
    balance(b)


async def test_every_closed_trade_changes_what_it_does_next(client, ctx, provider, ai):  # noqa: F811
    provider.prices["SOL/USD"] = 50.0
    await turn_on(client)
    await ai("plain", SOL=-0.0005)
    await set_price(ctx, provider, "SOL/USD", 47.0)
    await ai("plain", hours=0.1, SOL=(None, 1, 1))
    await ai("plain", SOL=(None, 1, 1))  # pierde un 6 %
    b = await view(client)
    lost, groups = b["closed"][0], {g["name"]: g for g in b["learned"]["groups"]}
    assert set(groups) == {"SOL al alza", "3 condiciones al alza"} and b["learned"]["trades"] == 1 and b["learned"]["pnl"] == pytest.approx(lost["pnl"])
    each = (lost["pnl"] / lost["moved"] + 0.0005) / 21 * 100
    assert groups["SOL al alza"]["change_pct"] == pytest.approx(each) and each < -0.2
    assert "Ha perdido" in b["learned"]["log"][0]["text"] and "menos" in b["learned"]["log"][0]["text"]
    await ai("plain", SOL=-0.0005, ETH=(-0.0005, -1))
    b = await view(client)
    # no se para: lo que antes aceptaba lo prueba ahora con la cuarta parte. En la otra dirección no ha aprendido nada
    trial, normal = ({t["symbol"]: t for t in b["open"]}[s] for s in ("SOL/USD", "ETH/USD"))
    assert trial["value"] == pytest.approx(normal["value"] / 4, rel=0.02) and "cuarta parte" in trial["why"] and "cuarta parte" not in normal["why"]
    sol = next(s for s in b["sees"] if s["symbol"] == "SOL/USD")
    assert sol["learned_pct"] == pytest.approx(2 * each) and sol["expected_pct"] == pytest.approx(-0.05 + 2 * each) and not sol["good"]
    await ai("plain", SOL=0.02)
    assert "con lo que ha aprendido de sus operaciones espera" in next(t for t in (await view(client))["open"] if t["symbol"] == "SOL/USD")["why"]
    await client.post("/api/bot/plain/stop")
    b = (await client.post("/api/bot/plain/restart")).json()
    assert b["learned"]["trades"] == 3 and len(b["learned"]["log"]) == 3  # al empezar otro intento no se olvida


async def test_the_best_go_first_and_the_slots_have_a_limit(client, provider, ai):  # noqa: F811
    provider.prices |= {f"{c}/USD": 50.0 for c in COINS}
    await turn_on(client)
    await ai("plain", **{c: 0.01 + i / 1000 for i, c in enumerate(COINS)})
    b = await view(client)
    assert [t["symbol"].split("/")[0] for t in b["open"]] == list(COINS[:0:-1]) and b["moved"] <= 500 * 0.96
    assert "ocupadas" in next(s["text"] for s in b["sees"] if s["symbol"] == "SOL/USD")


async def test_the_practice_bot_is_always_full(client, provider, ai):  # noqa: F811
    provider.prices |= {f"{c}/USD": 50.0 for c in COINS}
    await turn_on(client, "practice")
    await ai("practice", ETH=-0.05, **dict.fromkeys(COINS, -0.02))
    assert len((await view(client, "practice"))["open"]) == 7


async def test_the_stop_works_every_second_and_it_comes_back_in_five_minutes(client, ctx, provider, ai):  # noqa: F811
    await turn_on(client)
    await ai("plain", ETH=0.05)
    await set_price(ctx, provider, "ETH/USD", 89.0)
    await ctx.bots["plain"].tick()
    b = await view(client)
    assert b["open"] == [] and b["closed"][0]["exit_label"] == "Límite de pérdida" and -12 < b["closed"][0]["pnl"] < -9
    await ai("plain", hours=0.05, ETH=0.05)
    assert (await view(client))["open"] == []
    await ai("plain", hours=0.05, ETH=0.05)
    assert len((await view(client))["open"]) == 1


async def test_leverage_moves_more_and_pays_funding_by_time(client, ctx, ai):  # noqa: F811
    await turn_on(client, "leverage", leverage=5)
    await ai("leverage", ETH=0.02)
    b = await view(client, "leverage")
    assert b["moved"] == pytest.approx(500 * 5 / 8, rel=0.01) and b["margin"] == pytest.approx(b["moved"] / 5) and "(x5)" in b["open"][0]["why"]
    await ai("leverage", hours=12, ETH=0.02)
    b = await view(client, "leverage")
    assert b["funding"] == pytest.approx(b["moved"] * 0.0003 / 2, rel=0.02)
    await turn_on(client, "leverage", leverage=2)
    assert "x5 a x2" in (await view(client, "leverage"))["diary"][0]["text"]
    balance(b)


async def test_losing_it_all_starts_another_attempt_and_keeps_the_trades(client, ctx, provider, ai):  # noqa: F811
    provider.prices |= {f"{c}/USD": 50.0 for c in COINS}
    await turn_on(client, "goal")
    await ai("goal", ETH=(0.02, 1, 3, 0.24), **{c: (0.02, 1, 3, 0.24) for c in COINS})
    b = await view(client, "goal")
    assert len(b["open"]) == 7 and b["liquidation_drop_pct"] < 40
    for s in provider.prices:
        await set_price(ctx, provider, s, provider.prices[s] * 0.6)
    await ctx.bots["goal"].tick()
    b = await view(client, "goal")
    assert b["attempt"] == 2 and b["enabled"] and b["equity"] == 500 and b["open"] == [] and "casi sin nada" in (await client.get("/api/alerts/events")).json()["events"][0]["message"]
    assert b["past"][0]["attempt"] == 1 and b["past"][0]["trades"] == 7 and b["past"][0]["pnl"] == pytest.approx(-500, abs=1) and b["past"][0]["same_rules"]
    async with ctx.sessions() as db:
        assert len((await db.scalars(select(GoalTrade))).all()) == 7


async def test_reaching_the_goal_stops_it(client, ctx, provider, ai):  # noqa: F811
    await turn_on(client, "goal")
    await ai("goal", ETH=0.02)
    await set_price(ctx, provider, "ETH/USD", 2100.0)
    await ctx.bots["goal"].tick()
    b = await view(client, "goal")
    assert b["reached"] and not b["enabled"] and b["open"] == [] and b["equity"] >= 4000 and b["best"] >= 4000 and "ha llegado" in b["headline"].lower()
    assert (await client.put("/api/bot/goal", json={"enabled": True})).status_code == 409
    b = (await client.post("/api/bot/goal/restart")).json()
    assert b["enabled"] and not b["reached"] and b["attempt"] == 2 and b["equity"] == 500


async def test_what_it_opened_with_the_old_rules_is_closed_and_kept_apart(client, ctx, provider, ai):  # noqa: F811
    provider.prices["SPYx/USD"] = 700.0
    await turn_on(client, "goal")
    await ai("goal", ETH=0.02)
    async with ctx.sessions() as db:
        t = await db.scalar(select(GoalTrade))
        t.seen = {"checks": ["supertrend"], "size": 1}
        old = GoalTrade(**{k: getattr(t, k) for k in ("user_id", "run", "provider", "leverage", "side", "fees", "funding", "funded_at", "why", "opened_at", "seen")}, key="vieja", symbol="SPYx/USD", qty=1, entry_price=700, stop_loss=600)
        db.add(old)
        row = await db.get(GoalBot, 1)
        row.state = row.state | {"way": 3, "learned": [{"text": "algo"}]}
        await db.commit()
    provider.closed = frozenset({"SPYx/USD"})  # con la bolsa cerrada vale el último precio
    await ctx.bots["goal"].tick()
    b = await view(client, "goal")
    assert b["attempt"] == 2 and b["enabled"] and b["equity"] == 500 and b["open"] == [] and b["learned"]["trades"] == 0
    assert b["past"][0]["trades"] == 2 and not b["past"][0]["same_rules"] and b["past"][0]["costs"] > 0
    async with ctx.sessions() as db:
        assert (await db.get(GoalBot, 1)).state["way"] == 3 and (await db.get(GoalBot, 1)).state["learned"]  # lo apuntado no se borra
        assert {t.exit_reason for t in (await db.scalars(select(GoalTrade))).all()} == {"rules"}


async def test_an_attempt_that_only_has_old_closed_trades_also_starts_again(client, ctx, ai):  # noqa: F811
    await turn_on(client)
    await ai("plain", ETH=0.02)
    await client.post("/api/bot/plain/stop")
    async with ctx.sessions() as db:
        (await db.scalar(select(PlainTrade))).seen = {}
        await db.commit()
    ctx.bots["plain"]._closed.clear()  # como al arrancar la versión nueva
    await ctx.bots["plain"].tick()
    b = await view(client)
    assert b["attempt"] == 2 and not b["enabled"] and b["equity"] == 500


async def test_stop_sells_everything_and_restart_needs_it_empty(client, ctx, ai):  # noqa: F811
    await turn_on(client)
    assert (await client.post("/api/bot/plain/restart")).status_code == 409
    await ai("plain", ETH=0.02)
    assert (await client.post("/api/bot/plain/restart")).status_code == 409
    b = (await client.post("/api/bot/plain/stop")).json()
    assert not b["enabled"] and b["open"] == [] and b["closed"][0]["exit_label"] == "Vender todo y apagar"
    await ai("plain", ETH=0.02)
    assert (await view(client))["open"] == []
    assert (await client.post("/api/bot/plain/restart")).json()["attempt"] == 2


async def test_the_emergency_stop_and_the_analysis_mode_reach_every_bot(client, ctx, ai):  # noqa: F811
    await turn_on(client, "practice")
    await ai("practice", ETH=0.02)
    assert (await client.post("/api/risk/emergency-stop", json={"close_positions": True})).status_code == 200
    b = await view(client, "practice")
    assert b["open"] == []
    await turn_on(client, "practice")
    await ai("practice", hours=2, ETH=0.02)
    assert (await view(client, "practice"))["open"] == []


async def test_it_says_when_it_stops_seeing_the_market(client, ctx, provider, ai):  # noqa: F811
    await turn_on(client)
    await ai("plain", ETH=0.02)
    assert (await view(client))["late_since"] is None
    ai.now[0] += 900
    await ctx.bots["plain"].step()  # la IA no ha vuelto a mirar
    assert (await view(client))["late_since"] is not None


async def test_one_failing_bot_does_not_stop_the_others(ctx, monkeypatch):
    done = []

    async def bad():
        raise RuntimeError("roto")

    async def good():
        done.append(1)

    monkeypatch.setattr(ctx.bots["plain"], "tick", bad)
    monkeypatch.setattr(ctx.bots["gold"], "tick", good)
    await ctx.live._each("tick")
    assert done == [1]


async def test_what_the_bots_watch_gets_live_prices(client, ctx, provider):
    provider.prices |= {"NVDAx/USD": 200.0, "SOL/USD": 50.0}
    assert not {"NVDAx/USD", "SOL/USD"} & set(await ctx.live._followed())
    await turn_on(client, "gold")
    await turn_on(client, "practice")
    assert {"BTC/USD", "SOL/USD", "NVDAx/USD"} <= set(await ctx.live._followed())


async def test_each_trade_notes_what_was_being_said(client, ctx, ai):  # noqa: F811
    assert all(b.told == ctx.social.context for b in ctx.bots.values())

    async def told(symbol):
        return {"of": symbol}

    ctx.bots["leverage"].told = told
    for name, table, want in (("leverage", LeverageTrade, {"of"}), ("plain", PlainTrade, {"events"})):
        await turn_on(client, name)
        await ai(name, ETH=0.02)
        async with ctx.sessions() as db:
            assert set((await db.scalar(select(table))).seen["context"]) == want


async def test_a_trade_that_closes_while_reading_is_not_kept_as_open(client, ctx, ai, monkeypatch):  # noqa: F811
    await turn_on(client)
    await ai("plain", ETH=0.02)
    bot = ctx.bots["plain"]
    real, done = AsyncSession.scalars, []

    async def scalars(self, *args, **kwargs):
        """La cierra otra tarea justo después de la primera lectura de operaciones."""
        out = await real(self, *args, **kwargs)
        if not done and "plain_trades" in str(args[0]):
            done.append(1)
            async with ctx.sessions() as db:
                t = await db.scalar(select(PlainTrade))
                t.status, t.exit_price, t.pnl, t.exit_reason, t.closed_at = "closed", t.entry_price, -1, "signal", t.opened_at
                await db.commit()
        return out

    bot._closed.clear()
    monkeypatch.setattr(AsyncSession, "scalars", scalars)
    await bot._load(1)
    assert done
    assert [t.status for t in (await bot._load(1))[1]] == ["closed"]
