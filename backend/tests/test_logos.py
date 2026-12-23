import httpx

from app.market.logos import LogoService, match, trusted
from app.market.service import MarketService

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
IMG = "https://coin-images.coingecko.com/coins/images/1/large/x.png"


def coin(symbol, price, image=IMG):
    return {"symbol": symbol, "current_price": price, "image": image}


def test_a_logo_needs_the_same_ticker_and_the_same_price():
    prices = {"TON": 0.718, "BTC": 1000.0}
    coins = [coin("ton", 0.194), coin("btc", 5.0), coin("btc", 1010.0, IMG.replace("x.png", "btc.png")), coin("eth", 1)]
    assert match(coins, prices) == {"BTC": "https://coin-images.coingecko.com/coins/images/1/small/btc.png"}


def test_images_from_other_sites_are_ignored():
    bad = ["http://a.coingecko.com/large/x.png", "https://evil.test/large/x.png", "https://evilcoingecko.com/x.png", None]
    assert match([coin("btc", 1000.0, u) for u in bad], {"BTC": 1000.0}) == {}


async def test_logos_are_downloaded_once_and_survive_a_restart(provider, tmp_path):
    asked = []

    def handler(request):
        asked.append(request.url.host)
        if request.url.host == "api.coingecko.com":
            return httpx.Response(200, json=[coin("btc", 1000.0), coin("eth", 100.0, IMG.replace("x.png", "e.svg"))])
        return httpx.Response(200, content=b"<svg/>" if request.url.path.endswith("svg") else PNG)

    def service(h):
        return LogoService(MarketService([provider]), "USD", str(tmp_path), True, httpx.MockTransport(h))

    first = service(handler)
    await first.refresh()
    assert first.available() == ["BTC", "ETH"]
    assert (await first.get("BTC")).type == "image/png" and await first.get("BTC")
    assert await first.get("ETH") is None  # un SVG puede llevar código
    assert await first.get("SOL") is None
    assert len(asked) == 3

    def offline(request):
        raise httpx.ConnectError("sin red")

    second = service(offline)
    second._load()
    assert len(second.available()) > 300 and all(trusted(u) for u in second._urls.values())
    assert (await second.get("BTC")).data == PNG


async def test_logo_endpoints(app, client):
    ctx = app.state.container
    ctx.logos._urls = {"BTC": IMG}
    ctx.logos._transport = httpx.MockTransport(lambda r: httpx.Response(200, content=PNG))
    assert (await client.get("/api/market/logos")).json() == ["BTC"]
    r = await client.get("/api/market/logos/BTC")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == PNG
    assert "max-age" in r.headers["cache-control"]
    assert (await client.get("/api/market/logos/ETH")).status_code == 404
    assert (await client.get("/api/market/logos/..%2Fx")).status_code in (404, 422)


async def test_the_request_quota_is_waited_out(provider, tmp_path, monkeypatch):
    monkeypatch.setattr("app.market.logos.COOLDOWN", 0)
    answers = [httpx.Response(429), httpx.Response(200, json=[coin("btc", 1000.0)])]
    transport = httpx.MockTransport(lambda r: answers.pop(0))
    logos = LogoService(MarketService([provider]), "USD", str(tmp_path), True, transport)
    await logos.refresh()
    assert logos.available() == ["BTC"]
