import asyncio
from datetime import timedelta

import httpx
import pytest
from conftest import ORIGIN, PASSWORD, make_rows, set_price
from sqlalchemy import func, select, update

from app.alerts.service import TelegramNotifier
from app.core.clock import utcnow
from app.core.config import Settings
from app.db.models import AlertEvent, PaperPosition, RiskSettings, Session, Signal, User

ORDER = {"client_order_id": "orden-0001", "symbol": "BTC/USD", "stop_loss": "950", "take_profit": "1100"}


async def buy(client, **kw):
    return await client.post("/api/paper/orders", json={**ORDER, **kw})


# ---- autenticación ------------------------------------------------------------------
async def test_every_private_route_needs_a_session(anon, app):
    public = {"/api/health", "/api/auth/state", "/api/auth/setup", "/api/auth/login", "/api/auth/logout", "/api/auth/reset"}
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        if path in public:
            continue
        for method in ops:
            r = await anon.request(method, path.replace("{position_id}", "1").replace("{rule_id}", "1").replace("{run_id}", "1").replace("{name}", "x"), json={})
            assert r.status_code == 401, (method, path, r.status_code)
            checked += 1
    assert checked >= 25


async def test_setup_only_once_and_session_cookie_is_protected(anon, ctx):
    assert (await anon.get("/api/auth/state")).json()["setup_required"]
    weak = await anon.post("/api/auth/setup", json={"username": "owner", "password": "corta"})
    assert weak.status_code == 422 and "corta" not in weak.text
    r = await anon.post("/api/auth/setup", json={"username": "owner", "password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert (await anon.post("/api/auth/setup", json={"username": "otro", "password": PASSWORD})).status_code == 409
    async with ctx.sessions() as db:
        assert (await db.scalar(select(User.password_hash))).startswith("$argon2id$")
        assert (await db.scalar(select(Session.token_hash))) != anon.cookies["dartan_session"]


async def test_setup_token(app, anon):
    app.state.container.settings.setup_token = type(app.state.container.settings.setup_token)("codigo-secreto")
    body = {"username": "owner", "password": PASSWORD}
    assert (await anon.post("/api/auth/setup", json=body)).status_code == 403
    assert (await anon.post("/api/auth/setup", json={**body, "setup_token": "codigo-secreto"})).status_code == 201


async def test_login_logout_expiry_and_lockout(client, ctx):
    old = client.cookies["dartan_session"]
    await client.post("/api/auth/logout")
    client.cookies.set("dartan_session", old)
    assert (await client.get("/api/auth/me")).status_code == 401  # la sesión se anula en el servidor
    client.cookies.clear()
    good = {"username": "OWNER", "password": PASSWORD}
    assert (await client.post("/api/auth/login", json=good)).status_code == 200
    async with ctx.sessions() as db:
        await db.execute(update(Session).values(expires_at=utcnow() - timedelta(seconds=1)))
        await db.commit()
    assert (await client.get("/api/auth/me")).status_code == 401
    codes = [(await client.post("/api/auth/login", json={**good, "password": "no"})).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    assert (await client.post("/api/auth/login", json=good)).status_code == 429


async def test_password_change_closes_other_sessions(client, app):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as other:
        await other.post("/api/auth/login", json={"username": "owner", "password": PASSWORD})
        new = {"current": PASSWORD, "new": "otra-clave-larga-distinta"}
        assert (await client.post("/api/auth/password", json={**new, "current": "mala"})).status_code == 403
        assert (await client.post("/api/auth/password", json=new)).status_code == 204
        assert (await other.get("/api/auth/me")).status_code == 401
        assert (await client.get("/api/auth/me")).status_code == 200


async def test_foreign_origin_is_rejected(client):
    r = await client.post("/api/risk/emergency-stop", headers={"origin": "https://malo.example"})
    assert r.status_code == 403


def test_production_refuses_unsafe_configuration():
    s = Settings(_env_file=None, environment="production", data_providers="simulated")
    assert len(s.startup_errors()) == 3
    assert Settings(_env_file=None, data_providers="kraken,simulated").startup_errors()


# ---- mercado y análisis --------------------------------------------------------------
async def test_market_endpoints(client):
    o = (await client.get("/api/market/overview")).json()
    assert o["global"]["available"] is False and o["gainers"][0]["provider"] == "fake"
    c = (await client.get("/api/market/candles", params={"symbol": "BTC/USD", "timeframe": "1h"})).json()
    assert len(c["candles"]) == len(c["indicators"]["rsi"]) == 300
    assert c["indicators"]["ema200"][198] is None and c["indicators"]["ema200"][199] is not None
    a = (await client.get("/api/analysis", params={"symbol": "BTC/USD", "timeframe": "15m"})).json()
    assert [h["timeframe"] for h in a["evaluation"]["higher"]] == ["1h", "4h"]
    assert (await client.get("/api/analysis", params={"symbol": "ZZZ/USD"})).status_code == 503
    assert (await client.get("/api/market/candles", params={"symbol": "'; DROP TABLE users;--"})).status_code == 422


async def test_watchlist(client, ctx):
    first = (await client.get("/api/watchlist")).json()
    assert first[0]["trend"] is None and first[0]["error"] is None  # responde sin esperar al análisis
    await ctx.analysis._warming["1h"]
    rows = (await client.get("/api/watchlist")).json()
    assert [r["symbol"] for r in rows] == ["BTC/USD", "ETH/USD"] and rows[0]["quote"]["fresh"] and rows[0]["trend"]
    assert (await client.post("/api/watchlist", json={"symbol": "BTC/USD"})).status_code == 409
    assert (await client.post("/api/watchlist", json={"symbol": "NOPE/USD"})).status_code == 404
    assert (await client.delete("/api/watchlist", params={"symbol": "ETH/USD"})).status_code == 204
    assert (await client.post("/api/watchlist", json={"symbol": "ETH/USD"})).status_code == 201


# ---- paper trading ---------------------------------------------------------------------
async def test_buy_and_close_accounting(client, ctx, provider):
    pre = (await client.post("/api/paper/orders/preview", json=ORDER)).json()
    assert pre["ok"] and pre["risk_amount"] <= 50 and pre["fill"]["fee"] > 0
    p = (await buy(client)).json()
    assert p["qty"] == pytest.approx(pre["qty"], rel=1e-6)
    await set_price(ctx, provider, "BTC/USD", 1050.0)
    acc = (await client.get("/api/paper/account")).json()
    assert acc["equity"] - 10000 == pytest.approx(acc["realized_pnl"] + acc["unrealized_pnl"], abs=1e-6)
    closed = (await client.post(f"/api/paper/positions/{p['id']}/close")).json()
    acc = (await client.get("/api/paper/account")).json()
    assert acc["positions"] == [] and acc["cash"] - 10000 == pytest.approx(closed["pnl"], abs=1e-6)
    expected = p["qty"] * (closed["exit_price"] - p["entry_price"]) - p["entry_fee"] - closed["exit_fee"]
    assert closed["pnl"] == pytest.approx(expected, abs=1e-6)
    assert (await client.post(f"/api/paper/positions/{p['id']}/close")).status_code == 409


async def test_preview_warns_when_the_target_does_not_cover_the_fees(client, ctx, provider):
    async def preview(target):
        body = {**ORDER, "take_profit": target}
        return (await client.post("/api/paper/orders/preview", json=body)).json()

    entry, even = (pre := await preview("1100"))["fill"]["price"], pre["breakeven"]
    assert pre["target_profit"] > 0 and even > entry
    assert (await preview(f"{(entry + even) / 2:.4f}"))["target_profit"] < 0  # sube, pero no cubre los costes
    assert abs((await preview(f"{even:.8f}"))["target_profit"]) < 1e-3
    assert (await preview(None))["target_profit"] is None
    # Lo previsto coincide con lo que se cobra de verdad al llegar al objetivo.
    p = (await buy(client)).json()
    await set_price(ctx, provider, "BTC/USD", 1100.0)
    closed = (await client.post(f"/api/paper/positions/{p['id']}/close")).json()
    assert closed["pnl"] == pytest.approx(pre["target_profit"], rel=0.05)


async def test_same_order_twice_opens_one_position(client, ctx):
    results = await asyncio.gather(*(buy(client) for _ in range(4)))
    assert {r.status_code for r in results} == {201} and len({r.json()["id"] for r in results}) == 1
    async with ctx.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(PaperPosition)) == 1


async def test_risk_blocks_orders_and_leaves_a_trace(client):
    r = await buy(client, qty="5")
    assert r.status_code == 422 and r.json()["code"] == "risk_rejected"
    assert (await buy(client, stop_loss="999.5")).status_code == 422  # por encima del precio de venta
    assert (await client.get("/api/paper/account")).json()["cash"] == 10000
    assert "paper.order_rejected" in [a["action"] for a in (await client.get("/api/audit")).json()]


async def test_loss_at_stop_stays_near_the_budget(client, ctx, provider):
    await buy(client)
    await set_price(ctx, provider, "BTC/USD", 949.0 / 0.999)
    await ctx.paper.tick(1)
    t = (await client.get("/api/paper/trades")).json()
    assert t["trades"][0]["exit_reason"] == "stop_loss"
    assert -52 < t["trades"][0]["pnl"] < -48
    events = (await client.get("/api/alerts/events")).json()
    assert events["events"][0]["kind"] == "stop_loss" and events["unread"] == 1


async def test_take_profit_and_trailing(client, ctx, provider):
    await buy(client)
    await set_price(ctx, provider, "BTC/USD", 1110.0)
    await ctx.paper.tick(1)
    await set_price(ctx, provider, "BTC/USD", 1000.0)
    await buy(client, client_order_id="orden-0002", take_profit=None, trailing_pct=5)
    for price in (1100.0, 1200.0, 1130.0):
        await set_price(ctx, provider, "BTC/USD", price)
        await ctx.paper.tick(1)
    t = (await client.get("/api/paper/trades")).json()
    assert [x["exit_reason"] for x in t["trades"]] == ["trailing_stop", "take_profit"]
    assert t["stats"]["wins"] == 2 and t["stats"]["profit_factor"] is None  # sin pérdidas no se puede calcular


async def test_stale_price_never_triggers_an_exit(client, ctx, provider):
    await buy(client)
    await set_price(ctx, provider, "BTC/USD", 500.0)
    for q in ctx.market.quotes.values():
        q.received_at -= 3600
    await ctx.paper.tick(1)
    assert len((await client.get("/api/paper/account")).json()["positions"]) == 1
    assert (await buy(client, client_order_id="orden-0003", symbol="ETH/USD", stop_loss="95")).status_code == 422


async def test_stop_can_only_move_up(client, ctx, provider):
    p = (await buy(client)).json()
    await set_price(ctx, provider, "BTC/USD", 1000.0)
    url = f"/api/paper/positions/{p['id']}"
    assert (await client.patch(url, json={"stop_loss": 900})).status_code == 422
    r = await client.patch(url, json={"stop_loss": 980})
    assert r.json()["stop_loss"] == 980 and r.json()["take_profit"] == 1100  # lo no enviado no cambia
    assert (await client.patch(url, json={"take_profit": None})).json()["take_profit"] is None


async def test_daily_loss_trips_the_breaker_until_midnight(client, ctx, provider):
    await client.put(
        "/api/risk", json={**(await client.get("/api/risk")).json()["settings"], "daily_loss_limit_pct": 0.3}
    )
    await buy(client)
    await set_price(ctx, provider, "BTC/USD", 960.0)
    await ctx.paper.tick(1)
    risk = (await client.get("/api/risk")).json()
    assert "Pérdida diaria" in risk["breaker_reason"] and risk["breaker_until"]
    assert (await buy(client, client_order_id="orden-0009", symbol="ETH/USD", stop_loss="95")).status_code == 422
    assert (await client.post("/api/risk/rearm")).status_code == 409
    async with ctx.sessions() as db:
        await db.execute(
            update(RiskSettings).values(breaker_until=utcnow() - timedelta(seconds=1), daily_loss_limit_pct=5)
        )
        await db.commit()
    await ctx.paper.tick(1)
    assert (await client.get("/api/risk")).json()["breaker_reason"] is None
    assert "loss_limit" in [e["kind"] for e in (await client.get("/api/alerts/events")).json()["events"]]


async def test_emergency_stop_closes_everything(client, ctx, provider):
    await buy(client)
    provider.book_down = True
    r = (await client.post("/api/risk/emergency-stop")).json()
    assert r["closed"] == [] and len(r["failed"]) == 1  # el fallo se comunica, no se oculta
    provider.book_down = False
    assert len((await client.post("/api/risk/emergency-stop")).json()["closed"]) == 1
    assert (await buy(client, client_order_id="orden-0004")).status_code == 422
    assert (await client.post("/api/risk/resume")).json()["kill_switch"] is False
    assert (await buy(client, client_order_id="orden-0005")).status_code == 201


async def test_reset_requires_flat_account_and_csv_export(client):
    p = (await buy(client)).json()
    body = {"initial_capital": 5000, "fee_pct": 0.4, "slippage_bps": 2}
    assert (await client.post("/api/paper/reset", json=body)).status_code == 409
    await client.post(f"/api/paper/positions/{p['id']}/close")
    csv = await client.get("/api/paper/trades.csv")
    assert len(csv.text.strip().splitlines()) == 2 and "simulada" in csv.text
    assert (await client.post("/api/paper/reset", json=body)).status_code == 204
    assert (await client.get("/api/paper/account")).json()["equity"] == 5000
    assert (await client.get("/api/paper/trades")).json()["total"] == 0


# ---- alertas y señales -------------------------------------------------------------------
async def test_price_alert_fires_once_per_crossing(client, ctx):
    r = await client.post(
        "/api/alerts/rules", json={"kind": "price_above", "symbol": "BTC/USD", "threshold": 1100, "cooldown_minutes": 0}
    )
    assert r.status_code == 201
    for price in (1050, 1101, 1105, 1090, 1102):
        await ctx.alerts.on_prices({"BTC/USD": price})
    assert (await client.get("/api/alerts/events")).json()["unread"] == 2
    await client.post("/api/alerts/events/read")
    assert (await client.get("/api/alerts/events")).json()["unread"] == 0


@pytest.mark.parametrize("body", [
    {"kind": "price_above", "symbol": "BTC/USD"}, {"kind": "rsi_above", "symbol": "BTC/USD", "threshold": 70},
    {"kind": "rsi_above", "symbol": "BTC/USD", "threshold": 170, "timeframe": "1h"}, {"kind": "inventada"},
])  # fmt: skip
async def test_incoherent_alerts_are_rejected(client, body):
    assert (await client.post("/api/alerts/rules", json=body)).status_code == 422


async def test_scan_stores_one_signal_and_one_alert_per_candle(client, ctx, provider):
    from test_analysis import breakout_rows, noisy

    rows = breakout_rows()
    shift = make_rows([1.0], "1h")[-1][0] - rows[-1][0]
    provider.candles[("BTC/USD", "1h")] = [[r[0] + shift, *r[1:]] for r in rows]
    for tf in ("4h", "1d"):
        provider.candles[("BTC/USD", tf)] = make_rows(noisy(0.004), tf)
    assert await ctx.live.scan("BTC/USD", "1h") and await ctx.live.scan("BTC/USD", "1h")
    signals = (await client.get("/api/signals")).json()
    assert len(signals) == 1 and signals[0]["direction"] == "long" and signals[0]["evidence"] and signals[0]["risks"]
    async with ctx.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Signal)) == 1
        assert await db.scalar(select(func.count()).select_from(AlertEvent).where(AlertEvent.kind == "signal")) == 1


async def test_disconnect_alert_and_recovery(client, ctx, provider):
    await ctx.live._poll_loop()
    assert ctx.live.connected
    provider.down = True
    for q in ctx.market.quotes.values():
        q.received_at -= 3600
    await ctx.live._poll_loop()
    ctx.live._down_since -= 60
    await ctx.live._poll_loop()
    provider.down = False
    await ctx.live._poll_loop()
    msgs = [e["message"] for e in (await client.get("/api/alerts/events")).json()["events"]]
    assert "vuelven" in msgs[0] and "ningún proveedor responde" in msgs[1]


async def test_the_open_chart_gets_live_prices_without_being_listed(client, ctx, provider):
    provider.prices["SOL/USD"] = 50.0
    assert "SOL/USD" not in (await ctx.live._assignment())["fake"]
    assert (await client.get("/api/market/candles", params={"symbol": "SOL/USD", "timeframe": "1h"})).status_code == 200
    assert "SOL/USD" in (await ctx.live._assignment())["fake"]
    await ctx.live._poll_loop()
    assert ctx.market.cached_quote("SOL/USD").last == 50.0
    ctx.live._viewed["SOL/USD"] -= 3600
    assert "SOL/USD" not in (await ctx.live._assignment())["fake"]


async def test_the_coins_of_the_bot_get_live_prices_while_it_is_open(client, ctx, provider, monkeypatch):
    provider.prices["SOL/USD"] = 50.0
    seen = {**ctx.eye.view(True), "coins": [{"symbol": "SOL/USD", "score": 1, "price": 49.0, "checks": []}]}
    monkeypatch.setattr(ctx.eye, "view", lambda both: seen)
    for path in ("/api/bot", "/api/bot/leverage"):
        ctx.live._viewed.clear()
        assert "SOL/USD" not in (await ctx.live._assignment())["fake"]
        assert (await client.get(path)).status_code == 200
        assert "SOL/USD" in (await ctx.live._assignment())["fake"]


async def test_telegram(client):
    assert (await client.post("/api/alerts/telegram/test")).json()["status"] == "not_configured"
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200 if len(seen) == 1 else 401, json={"ok": len(seen) == 1})

    s = Settings(_env_file=None, telegram_bot_token="123:abc", telegram_chat_id="42")
    t = TelegramNotifier(s, httpx.MockTransport(handler))
    assert await t.send("hola") == "sent" and await t.send("hola") == "failed"
    assert seen[0].url.path == "/bot123:abc/sendMessage"


async def test_websocket_checks_origin_and_session(app, client):
    from starlette.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    token = client.cookies["dartan_session"]
    ws = TestClient(app)  # sin `with`: la aplicación ya está arrancada por la prueba
    for headers in ({"origin": "https://malo.example", "cookie": f"dartan_session={token}"}, {"origin": ORIGIN}):
        with pytest.raises(WebSocketDisconnect), ws.websocket_connect("/api/ws", headers=headers) as s:
            s.receive_json()
