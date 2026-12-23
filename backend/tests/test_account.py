"""Segundo paso, sesión recordada, copias, Telegram desde la aplicación, modo de trabajo e importe."""

import json
import sqlite3
from datetime import date, timedelta

import httpx
import pytest
from conftest import PASSWORD, set_price
from sqlalchemy import select, update
from test_api import buy

from app.core import totp
from app.core.clock import utcnow
from app.core.vault import Vault
from app.db.models import AlertRule, PaperPosition, Session, TelegramLink, User
from app.news.calendar import DATES, upcoming

LOGIN = {"username": "owner", "password": PASSWORD}


# ---- segundo paso -----------------------------------------------------------------------
def test_totp_matches_the_rfc_vectors():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # RFC 6238, apéndice B, últimos seis dígitos
    for at, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert totp.code_at(secret, at // 30) == code
    step = totp.matching_step(secret, "287082", now=59)
    assert step == 1 and totp.matching_step(secret, "287082", now=89) == 1  # un intervalo de margen
    assert totp.matching_step(secret, "287082", now=150) is None
    assert totp.matching_step(secret, "287082", after=1, now=59) is None  # ya usado
    assert totp.matching_step(secret, "ñandú", now=59) is None


async def enable(client) -> tuple[str, list[str]]:
    start = (await client.post("/api/auth/two-steps/start", json={"password": PASSWORD})).json()
    assert len(start["qr"]) == len(start["qr"][0]) >= 21
    code = totp.code_at(start["secret"], int(utcnow().timestamp()) // 30)
    r = await client.post("/api/auth/two-steps/confirm", json={"code": code})
    assert r.status_code == 200, r.text
    return start["secret"], r.json()["recovery_codes"]


async def test_second_step_is_required_once_enabled(client, ctx):
    assert (await client.post("/api/auth/two-steps/start", json={"password": "mala"})).status_code == 403
    secret, recovery = await enable(client)
    async with ctx.sessions() as db:
        u = await db.scalar(select(User))
        assert secret not in u.totp_secret and recovery[0] not in json.dumps(u.recovery_codes)
    client.cookies.clear()
    missing = await client.post("/api/auth/login", json=LOGIN)
    assert missing.status_code == 401 and missing.json()["code"] == "code_required"
    assert "dartan_session" not in client.cookies
    wrong = await client.post("/api/auth/login", json={**LOGIN, "password": "no", "code": recovery[0]})
    assert wrong.json()["code"] == "unauthorized"  # sin la contraseña no se gasta ni se delata nada
    assert (await client.post("/api/auth/login", json={**LOGIN, "code": recovery[0]})).status_code == 200
    assert (await client.get("/api/auth/me")).json() == {"username": "owner", "two_steps": True, "recovery_left": 7}
    client.cookies.clear()
    assert (await client.post("/api/auth/login", json={**LOGIN, "code": recovery[0]})).status_code == 401
    # El código con el que se activó ya está gastado; el del intervalo siguiente sirve.
    now = int(utcnow().timestamp()) // 30
    assert (await client.post("/api/auth/login", json={**LOGIN, "code": totp.code_at(secret, now + 1)})).status_code == 200


async def test_code_guesses_are_limited(client):
    await enable(client)
    client.cookies.clear()
    codes = [(await client.post("/api/auth/login", json={**LOGIN, "code": "abcdef"})).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


async def test_second_step_can_be_removed_with_password_and_code(client):
    _, recovery = await enable(client)
    off = "/api/auth/two-steps/disable"
    assert (await client.post(off, json={"password": "mala", "code": recovery[0]})).status_code == 403
    assert (await client.post(off, json={"password": PASSWORD, "code": "000000"})).status_code == 403
    assert (await client.post(off, json={"password": PASSWORD, "code": recovery[1]})).status_code == 204
    client.cookies.clear()
    assert (await client.post("/api/auth/login", json=LOGIN)).status_code == 200


async def test_remembered_session_lasts_thirty_days(client, ctx):
    for remember, low, high in ((False, 0, 1), (True, 29, 31)):
        async with ctx.sessions() as db:
            await db.execute(update(Session).values(expires_at=utcnow() - timedelta(days=1)))
            await db.commit()
        r = await client.post("/api/auth/login", json={**LOGIN, "remember": remember})
        assert r.status_code == 200
        async with ctx.sessions() as db:
            left = (await db.scalar(select(Session.expires_at))) - utcnow()
        assert timedelta(days=low) < left < timedelta(days=high)


def test_vault_keeps_its_key_and_rejects_another(tmp_path):
    v = Vault("", str(tmp_path / "k"))
    sealed = v.seal("secreto")
    assert "secreto" not in sealed and Vault("", str(tmp_path / "k")).open(sealed) == "secreto"
    assert Vault("", str(tmp_path / "otra")).open(sealed) is None


# ---- copias de seguridad --------------------------------------------------------------------
async def test_backup_is_a_complete_database(client, ctx, tmp_path):
    if not ctx.backups.supported:
        assert (await client.post("/api/backups")).status_code == 409
        return
    assert ctx.backups.due()
    b = (await client.post("/api/backups")).json()
    assert len(b["items"]) == 1 and not ctx.backups.due()
    name = b["items"][0]["name"]
    r = await client.get(f"/api/backups/{name}")
    (tmp_path / "bajada.db").write_bytes(r.content)
    with sqlite3.connect(tmp_path / "bajada.db") as db:
        assert db.execute("SELECT username FROM users").fetchall() == [("owner",)]
    for bad in ("..%2Ft.db", "t.db", "dartan-20260101-000000.db"):
        assert (await client.get(f"/api/backups/{bad}")).status_code == 404


async def test_old_backups_are_removed(client, ctx):
    if not ctx.backups.supported:
        return
    ctx.backups._dir.mkdir()
    for d in range(1, 21):
        (ctx.backups._dir / f"dartan-202501{d:02}-000000.db").write_bytes(b"x")
    (ctx.backups._dir / "mi-archivo.db").write_bytes(b"x")
    assert ctx.backups.due()
    await ctx.backups.create()
    names = [i["name"] for i in ctx.backups.items()]
    assert len(names) == 14 and names[-1] == "dartan-20250108-000000.db"
    assert (ctx.backups._dir / "mi-archivo.db").exists()


# ---- Telegram ------------------------------------------------------------------------------------
TOKEN = "123456789:" + "A" * 35


async def test_telegram_is_linked_only_with_the_code(client, ctx):
    sent, updates = [], []

    def handler(request):
        method, body = request.url.path.rsplit("/", 1)[1], json.loads(request.content or b"{}")
        if TOKEN not in request.url.path:
            return httpx.Response(401, json={"ok": False})
        if method == "sendMessage":
            sent.append(body)
        return httpx.Response(200, json={"ok": True, "result": {"getMe": {"username": "mi_bot"}, "getUpdates": updates}.get(method, {})})

    ctx.telegram._transport = httpx.MockTransport(handler)
    connect = "/api/alerts/telegram/connect"
    assert (await client.post(connect, json={"token": "hola"})).status_code == 400
    assert (await client.post(connect, json={"token": "987654321:" + "B" * 35})).status_code == 400
    r = (await client.post(connect, json={"token": f" {TOKEN} "})).json()
    assert r["url"] == f"https://t.me/mi_bot?start={r['code']}"
    say = lambda text, cid, kind="private": {"message": {"text": text, "chat": {"id": cid, "type": kind, "first_name": "Ana"}}}  # noqa: E731
    updates[:] = [say("/start", 666), say(f"/start {r['code']}", 667, "group"), {"edited_message": {}}]
    assert (await client.post("/api/alerts/telegram/detect")).json()["connected"] is False
    updates.append(say(f"/start {r['code']}", 42))
    assert (await client.post("/api/alerts/telegram/detect")).json() == {"connected": True, "chat": "Ana"}
    assert sent[0]["chat_id"] == "42"
    status = (await client.get("/api/status")).json()
    assert status["telegram_configured"] and status["telegram"] == {"bot": "mi_bot", "chat": "Ana"} and TOKEN not in json.dumps(status)
    async with ctx.sessions() as db:
        assert TOKEN not in (await db.scalar(select(TelegramLink.token)))
        rules = {r.kind: r.telegram for r in (await db.scalars(select(AlertRule))).all()}
    assert rules["stop_loss"] and not rules["signal"]
    # Tras reiniciar se carga de la base de datos.
    ctx.telegram.forget()
    assert not ctx.telegram.configured
    await ctx.load_telegram()
    assert ctx.telegram.configured
    assert (await client.delete("/api/alerts/telegram")).status_code == 204
    assert not (await client.get("/api/status")).json()["telegram_configured"]


async def test_telegram_without_internet_says_so(client, ctx):
    def fail(request):
        raise httpx.ConnectError(str(request.url))

    ctx.telegram._transport = httpx.MockTransport(fail)
    r = await client.post("/api/alerts/telegram/connect", json={"token": TOKEN})
    assert r.status_code == 503 and TOKEN not in r.text


async def test_alert_value_can_be_edited_and_fires_again(client, ctx):
    rule = (await client.post("/api/alerts/rules", json={"kind": "price_above", "symbol": "BTC/USD", "threshold": 900})).json()
    await ctx.alerts.on_prices({"BTC/USD": 1000})
    path = f"/api/alerts/rules/{rule['id']}"
    r = (await client.patch(path, json={"threshold": 990, "cooldown_minutes": 5})).json()
    assert (r["threshold"], r["cooldown_minutes"], r["last_fired_at"]) == (990, 5, None)
    await ctx.alerts.on_prices({"BTC/USD": 1000})
    assert len((await client.get("/api/alerts/events")).json()["events"]) == 2
    signal = next(x for x in (await client.get("/api/alerts/rules")).json() if x["kind"] == "signal")
    assert (await client.patch(f"/api/alerts/rules/{signal['id']}", json={"threshold": 5})).status_code == 400


# ---- modo, importe e historial ------------------------------------------------------------------------
async def test_analysis_mode_blocks_purchases_but_not_exits(client, ctx, provider):
    p = (await buy(client)).json()
    r = await client.put("/api/risk/mode", json={"mode": "analysis"})
    assert r.json()["mode"] == "analysis" and (await client.get("/api/status")).json()["mode"] == "ANALYSIS"
    blocked = await buy(client, client_order_id="orden-0002", symbol="ETH/USD", stop_loss="95", take_profit=None)
    assert blocked.status_code == 422 and "Solo análisis" in blocked.json()["message"]
    await set_price(ctx, provider, "BTC/USD", 940.0)
    await ctx.paper.tick(1)  # lo que ya está comprado conserva su límite de pérdida
    async with ctx.sessions() as db:
        assert (await db.get(PaperPosition, p["id"])).exit_reason == "stop_loss"
    assert (await client.put("/api/risk/mode", json={"mode": "live"})).status_code == 422


@pytest.mark.parametrize("depth", [1000.0, 0.05])
async def test_buying_by_amount_never_spends_more(client, ctx, provider, depth):
    provider.depth = depth
    before = (await client.get("/api/paper/account")).json()["cash"]
    r = await buy(client, amount="40")
    assert r.status_code == 201, r.text
    spent = before - (await client.get("/api/paper/account")).json()["cash"]
    assert 39.9 < spent <= 40.0001
    assert (await buy(client, client_order_id="orden-0003", amount="40", qty="1")).status_code == 422


async def test_history_filters_by_origin(client, ctx):
    p = (await buy(client)).json()
    await client.post(f"/api/paper/positions/{p['id']}/close")
    for origin, n in (("manual", 1), ("bot", 0)):
        assert (await client.get("/api/paper/trades", params={"strategy": origin})).json()["total"] == n
        csv = (await client.get("/api/paper/trades.csv", params={"strategy": origin})).text
        assert len(csv.strip().splitlines()) == n + 1


# ---- calendario ---------------------------------------------------------------------------------------------
def test_calendar_only_shows_future_decisions():
    first = upcoming(date(2026, 12, 23))["events"]
    assert [(e["date"], e["days"]) for e in first[:2]] == [("2027-01-27", 35), ("2027-02-04", 43)]
    assert upcoming(date(2027, 1, 27))["events"][0]["days"] == 0
    assert upcoming(date(2029, 1, 1))["events"] == []
    # Las decisiones del BCE son en jueves y las de la Reserva Federal, en miércoles.
    assert {date.fromisoformat(d).weekday() for d in DATES["ecb"]} == {3}
    assert {date.fromisoformat(d).weekday() for d in DATES["fed"]} == {2}
