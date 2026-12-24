"""Ejecución contra un Kraken de mentira. Ninguna prueba habla con el real."""

import hmac
import subprocess
import sys
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from urllib.parse import parse_qs
from uuid import uuid4

import pytest
from aiohttp import web

from app.core.clock import utcnow
from app.exchange.executor import Authorization, Executor, Intent
from app.exchange.kraken import NEEDED, KrakenPrivate, LiveDisabled, sign
from app.risk.engine import Check

# Clave del ejemplo público de la documentación de Kraken: no abre ninguna cuenta.
SECRET = "kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6F1huXg=="
GOOD = [Check("risk", "Riesgo", True, "0,5 %")]


class FakeKraken:
    def __init__(self):
        self.permissions, self.balance = set(NEEDED), "200.0"
        self.orders: dict[str, dict] = {}
        self.mode = "ok"  # ok, reject, lost_after (la crea y no contesta) o lost_before
        self.calls: list[str] = []
        self.nonce = 0

    async def handle(self, request):
        method, body = request.match_info["method"], (await request.read()).decode()
        form = {k: v[0] for k, v in parse_qs(body).items()}
        self.calls.append(method)
        assert hmac.compare_digest(request.headers["API-Sign"], sign(request.path, body, form["nonce"], SECRET))
        assert int(form["nonce"]) > self.nonce
        self.nonce = int(form["nonce"])
        return await getattr(self, method)(form)

    def ok(self, result):
        return web.json_response({"error": [], "result": result})

    async def GetApiKeyInfo(self, _):
        return self.ok({"permissions": sorted(self.permissions)})

    async def Balance(self, _):
        return self.ok({"ZUSD": self.balance})

    async def AddOrder(self, form):
        if self.mode == "reject":
            return web.json_response({"error": ["EOrder:Insufficient funds"]})
        if self.mode == "lost_before":
            return web.Response(status=502)
        txid = f"O{len(self.orders)}"
        self.orders[txid] = form
        if self.mode == "lost_after":
            return web.json_response({"error": ["EService:Timeout"]})
        return self.ok({"txid": [txid]})

    async def OpenOrders(self, form):
        return self.ok({"open": {k: v for k, v in self.orders.items() if v["cl_ord_id"] == form["cl_ord_id"]}})

    async def ClosedOrders(self, _):
        return self.ok({"closed": {}})


class Memory:
    def __init__(self):
        self.rows: dict[str, Intent] = {}

    async def save(self, i):
        self.rows[i.client_id] = i

    async def get(self, client_id):
        return self.rows.get(client_id)

    async def unsettled(self):
        return [i for i in self.rows.values() if i.state in ("pending", "unknown")]


@pytest.fixture
async def kraken():
    fake = FakeKraken()
    app = web.Application()
    app.router.add_post("/0/private/{method}", fake.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    fake.url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    yield fake
    await runner.cleanup()


@pytest.fixture
def desk(kraken):
    clock = {"now": utcnow()}
    e = Executor(KrakenPrivate(kraken.url, "clave", SECRET), Memory(), Authorization(True, Decimal(50)), lambda: clock["now"])
    e.clock = clock
    return e


def order(**kw):
    return replace(Intent(str(uuid4()), "XBTUSD", Decimal("0.0005"), Decimal(47000), Decimal(46000)), **kw)


def test_signature_matches_the_example_in_kraken_docs():
    body = "nonce=1616492376594&ordertype=limit&pair=XBTUSD&price=37500&type=buy&volume=1.25"
    expected = "4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ=="
    assert sign("/0/private/AddOrder", body, "1616492376594", SECRET) == expected


@pytest.mark.parametrize("url", ["https://api.kraken.com", "https://API.KRAKEN.COM.", "https://kraken.com:443/x", ""])
def test_the_real_kraken_is_out_of_reach(url):
    with pytest.raises(LiveDisabled):
        KrakenPrivate(url, "clave", SECRET)


def test_the_application_does_not_load_this_module():
    code = "import sys, app.main, app.container; print([m for m in sys.modules if m.startswith('app.exchange')])"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)  # noqa: S603
    assert done.stdout.strip() == "[]"


async def test_a_purchase_carries_its_stop_and_is_never_repeated(desk, kraken):
    i = order()
    done = await desk.buy(i, GOOD, 0.8)
    assert (done.state, done.txid) == ("sent", "O0")
    sent = kraken.orders["O0"]
    assert (sent["close[ordertype]"], sent["close[price]"], sent["timeinforce"]) == ("stop-loss", "46000", "IOC")
    assert await desk.buy(i, GOOD, 0.8) == done and len(kraken.orders) == 1


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"permissions": NEEDED | {"withdraw-funds"}}, "retirar fondos"),
        ({"permissions": NEEDED | {"add-withdraw-address"}}, "retirar fondos"),
        ({"permissions": NEEDED - {"modify-trades"}}, "faltan permisos"),
        ({"balance": "10"}, "saldo"),
    ],
)
async def test_the_key_and_the_balance_are_checked_first(desk, kraken, change, reason):
    for k, v in change.items():
        setattr(kraken, k, v)
    done = await desk.buy(order(), GOOD, 0.8)
    assert done.state == "rejected" and reason in done.reason and not kraken.orders


@pytest.mark.parametrize(
    ("change", "checks", "reason"),
    [
        ({}, [Check("daily", "Pérdida diaria", False, "2,1 %")], "Pérdida diaria"),
        ({}, [], "comprobación de riesgo"),
        ({"qty": Decimal("0.01")}, GOOD, "máximo autorizado"),
        ({"stop": Decimal(48000)}, GOOD, "límite de pérdida"),
        ({"client_id": "hola"}, GOOD, "identificador"),
    ],
)
async def test_bad_orders_never_reach_kraken(desk, kraken, change, checks, reason):
    done = await desk.buy(order(**change), checks, 0.8)
    assert done.state == "rejected" and reason in done.reason and kraken.calls == []


async def test_without_authorization_nothing_is_even_asked(desk, kraken):
    desk._auth = Authorization(False, Decimal(50))
    assert "no está autorizada" in (await desk.buy(order(), GOOD, 0.8)).reason and kraken.calls == []


@pytest.mark.parametrize(("mode", "end", "created"), [("lost_after", "sent", 1), ("lost_before", "not_sent", 0)])
async def test_a_lost_answer_is_resolved_by_asking(desk, kraken, mode, end, created):
    kraken.mode = mode
    doubtful = await desk.buy(order(), GOOD, 0.8)
    assert doubtful.state == "unknown"
    kraken.mode = "ok"
    blocked = await desk.buy(order(), GOOD, 0.8)
    assert blocked.state == "rejected" and "sin confirmar" in blocked.reason
    assert await desk.reconcile() == []  # hasta que venza el plazo, la orden aún podría entrar
    desk.clock["now"] += timedelta(seconds=8)
    settled = await desk.reconcile()
    assert [i.state for i in settled] == [end] and len(kraken.orders) == created
    assert (await desk.buy(order(), GOOD, 0.8)).state == "sent"


async def test_a_clear_refusal_is_final(desk, kraken):
    kraken.mode = "reject"
    done = await desk.buy(order(), GOOD, 0.8)
    assert done.state == "rejected" and "Insufficient funds" in done.reason and not await desk._journal.unsettled()
