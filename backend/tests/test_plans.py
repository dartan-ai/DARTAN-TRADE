"""Planes de inversión: comprar un reparto, seguirlo y venderlo, siempre con dinero ficticio."""

import pytest
from conftest import make_rows, set_price

from app.plans.service import IDEAS, broken, combine, worst_drop

BODY = {
    "key": "plan-prueba-0001", "name": " Mi reparto ", "amount": "1000",
    "items": [{"symbol": "AAPLx/USD", "weight": 3}, {"symbol": "BTC/USD", "weight": 1}],
}  # fmt: skip


@pytest.fixture
def stock(provider):
    provider.prices["AAPLx/USD"] = 340.0
    return provider


async def test_buys_follows_and_sells_a_split(client, ctx, stock):
    r = await client.post("/api/plans", json=BODY)
    assert r.status_code == 201, r.text
    assert (await client.post("/api/plans", json=BODY)).json() == r.json()  # repetir la petición no compra otra vez
    [plan] = (await client.get("/api/plans")).json()
    assert plan["name"] == "Mi reparto" and [i["share"] for i in plan["items"]] == [75, 25]
    assert sum(i["paid"] for i in plan["items"]) == pytest.approx(1000, abs=0.01)
    assert -4 < plan["pnl"] < 0 and plan["reliable"]  # recién comprado se pierde la diferencia entre compra y venta y la comisión
    assert (await client.get("/api/paper/account")).json()["equity"] == ctx.settings.paper_initial_capital  # no toca la cuenta de práctica

    await set_price(ctx, stock, "AAPLx/USD", 680.0)
    [plan] = (await client.get("/api/plans")).json()
    assert 740 < plan["pnl"] < 750 and plan["items"][0]["pnl_pct"] == pytest.approx(99.5, abs=0.5)
    curve = (await client.get(f"/api/plans/{plan['id']}/curve")).json()
    assert curve[0]["equity"] == 1000 and curve[-1]["equity"] == pytest.approx(plan["value"])
    sold = (await client.post(f"/api/plans/{plan['id']}/sell")).json()
    assert sold["closed_at"] and 735 < sold["pnl"] < plan["pnl"]
    assert (await client.post(f"/api/plans/{plan['id']}/sell")).status_code == 409
    await set_price(ctx, stock, "AAPLx/USD", 1.0)
    assert (await client.get("/api/plans")).json()[0]["pnl"] == sold["pnl"]  # vendido, ya no cambia


async def test_closed_market_blocks_the_whole_plan_and_the_practice_account(client, ctx, stock):
    practice = {"client_order_id": "accion-0001", "symbol": "AAPLx/USD", "stop_loss": "330"}
    bought = (await client.post("/api/paper/orders", json=practice)).json()
    assert (await client.post("/api/plans", json=BODY)).status_code == 201
    stock.closed = frozenset({"AAPLx/USD"})
    r = await client.post("/api/plans", json={**BODY, "key": "plan-prueba-0002"})
    assert r.status_code == 409 and "cerrada" in r.json()["message"] and "AAPL " in r.json()["message"]
    [plan] = (await client.get("/api/plans")).json()  # no se ha comprado la mitad que sí estaba abierta
    assert (await client.post(f"/api/plans/{plan['id']}/sell")).status_code == 409
    preview = (await client.post("/api/plans/preview", json={k: BODY[k] for k in ("amount", "items")})).json()
    assert not preview["ok"] and [i["open"] for i in preview["items"]] == [False, True]
    assert (await client.post("/api/paper/orders", json={**practice, "client_order_id": "accion-0002"})).status_code == 409
    # El límite de pérdida no puede vender con la bolsa cerrada: lo hace al abrir.
    user = (await ctx.paper.users())[0]
    await set_price(ctx, stock, "AAPLx/USD", 300.0)
    await ctx.paper.tick(user)
    assert [p["id"] for p in (await client.get("/api/paper/account")).json()["positions"]] == [bought["id"]]
    stock.closed = frozenset()
    await ctx.paper.tick(user)
    assert (await client.get("/api/paper/account")).json()["positions"] == []
    rows = {q["symbol"]: q["open"] for q in (await client.get("/api/market/list")).json()["rows"]}
    assert rows["AAPLx/USD"]


async def test_preview_shows_costs_and_the_past(client, stock):
    stock.candles[("AAPLx/USD", "1d")] = make_rows([100 + i for i in range(101)], "1d")
    stock.candles[("BTC/USD", "1d")] = make_rows([1000.0] * 300, "1d")
    split = {k: BODY[k] for k in ("amount", "items")}
    p = (await client.post("/api/plans/preview", json=split)).json()
    assert p["ok"] and 0 < p["entry_cost"] < 4
    past = p["past"]
    assert past["change_pct"] == pytest.approx(75) and past["final"] == pytest.approx(1750) and past["worst_drop_pct"] == 0
    assert past["limited_by"] == "AAPLx/USD" and past["days"] == 100
    stock.candles[("TSLAx/USD", "1d")] = make_rows([100.0] * 40 + [1000.0] * 3 + [100.0] * 40, "1d")
    stock.prices["TSLAx/USD"] = 100.0
    p = (await client.post("/api/plans/preview", json={"amount": "100", "items": [{"symbol": "TSLAx/USD", "weight": 1}]})).json()
    assert p["ok"] and p["past"] == {"ok": False, "skipped": ["TSLAx/USD"]}  # un salto imposible no se enseña como ganancia


@pytest.mark.parametrize(
    "change",
    [{"amount": "5"}, {"items": []}, {"name": "  "}, {"items": [BODY["items"][0]] * 2}, {"items": [{"symbol": "AAPLx/USD", "weight": 0}]}],
)
async def test_rejects_an_impossible_split(client, stock, change):
    assert (await client.post("/api/plans", json=BODY | change)).status_code == 422


async def test_only_what_exists_in_the_account_currency(client, stock):
    stock.prices["EUR/GBP"] = 0.85
    for symbol, status in (("NOPE/USD", 404), ("EUR/GBP", 400)):
        r = await client.post("/api/plans", json=BODY | {"items": [{"symbol": symbol, "weight": 1}]})
        assert r.status_code == status
    assert (await client.get("/api/plans/99/curve")).status_code == 404
    assert (await client.get("/api/plans")).json() == []


async def test_plans_need_a_session(anon):
    assert (await anon.get("/api/plans")).status_code == 401


async def test_ideas_only_when_everything_is_offered(client, provider):
    assert (await client.get("/api/plans/ideas")).json() == []
    provider.prices |= {f"{b}/USD": 10.0 for b in IDEAS[2][3]}
    assert [i["key"] for i in (await client.get("/api/plans/ideas")).json()] == ["space"]
    assert all(sum(i[3].values()) == 100 for i in IDEAS)


def test_quiet_assets_keep_their_last_price():
    rows = {"A": [[0, 0, 0, 0, 10, 0], [60, 0, 0, 0, 20, 0]], "B": [[0, 0, 0, 0, 1, 0]]}
    assert combine(rows, {"A": 1, "B": 5}, 60, cash=2) == [(60, 27)]
    assert worst_drop([100, 120, 60, 130]) == -50
    assert broken([[0, 0, 0, 0, 10, 0], [1, 0, 0, 0, 100, 0]]) and not broken([[0, 0, 0, 0, 10, 0], [1, 0, 0, 0, 12, 0]])
