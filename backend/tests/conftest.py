"""Doble de prueba del proveedor y aplicación completa sobre una base de datos vacía.

Por defecto usa SQLite. Con DARTAN_TEST_DATABASE_URL las mismas pruebas corren en PostgreSQL.
"""

import os
import time

import httpx
import pytest

from app.core.clock import TF_SECONDS
from app.core.config import Settings
from app.db.models import Base
from app.main import create_app
from app.providers.base import MarketDataProvider, OrderBook, ProviderError, Quote

ORIGIN = "http://localhost:55055"
PASSWORD = "una-clave-larga-de-prueba"


def make_rows(closes, tf="1h", end=None, volume=100.0, spread=0.002):
    """Velas a partir de cierres; la última queda cerrada justo antes de `end`."""
    size = TF_SECONDS[tf]
    end = int((end or time.time()) // size * size)
    rows, prev = [], closes[0]
    for i, c in enumerate(closes):
        t = end - size * (len(closes) - i)
        rows.append([t, prev, max(prev, c) * (1 + spread), min(prev, c) * (1 - spread), c, volume])
        prev = c
    return rows


class FakeProvider(MarketDataProvider):
    def __init__(self, name="fake", prices=None, depth=1000.0):
        self.name = name
        self.label = name.title()
        self.prices = prices or {"BTC/USD": 1000.0, "ETH/USD": 100.0}
        self.depth = depth
        self.down = False
        self.book_down = False
        self.candles: dict[tuple[str, str], list] = {}
        self.calls = 0

    def _check(self):
        self.calls += 1
        if self.down:
            raise ProviderError(f"{self.name} caído")

    async def start(self): ...

    async def close(self): ...

    async def symbols(self):
        if self.down:
            raise ProviderError(f"{self.name} caído")
        return {s: s for s in self.prices}

    async def fetch_candles(self, symbol, timeframe, limit):
        self._check()
        if (symbol, timeframe) in self.candles:
            return self.candles[(symbol, timeframe)]
        import math

        base = self.prices[symbol]
        return make_rows([base * (1 + 0.01 * math.sin(i / 7 + len(symbol))) for i in range(300)], timeframe)

    async def fetch_quotes(self, symbols=None):
        self._check()
        return {
            s: Quote(s, self.name, s, p, p * 0.999, p * 1.001, change_pct=1.0, quote_volume=1e6)
            for s, p in self.prices.items()
            if symbols is None or s in symbols
        }

    async def fetch_order_book(self, symbol, depth=50):
        self._check()
        if self.book_down:
            raise ProviderError("libro no disponible")
        p = self.prices[symbol]
        return OrderBook(self.name, symbol, [(p * 0.999, self.depth)], [(p * 1.001, self.depth)])

    async def stream_quotes(self, symbols):
        raise ProviderError("sin flujo")
        yield


@pytest.fixture
def provider():
    return FakeProvider()


@pytest.fixture
def settings(tmp_path):
    url = os.getenv("DARTAN_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path}/t.db"
    return Settings(
        _env_file=None, environment="test", database_url=url, redis_url=os.getenv("DARTAN_TEST_REDIS_URL", ""),
        enable_background_tasks=False, coingecko_enabled=False, default_assets="BTC,ETH", log_level="ERROR",
        backup_dir=str(tmp_path / "copias"), secret_key_file=str(tmp_path / "clave"),
        reset_file=str(tmp_path / "codigo"),
    )  # fmt: skip


@pytest.fixture
async def app(settings, provider):
    application = create_app(settings, [provider])
    async with application.router.lifespan_context(application):
        ctx = application.state.container
        async with ctx.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        if ctx.store.kind == "redis":
            await ctx.store._r.flushdb()
        yield application


@pytest.fixture
def ctx(app):
    return app.state.container


@pytest.fixture
async def anon(app):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", headers={"origin": ORIGIN}) as c:
        yield c


@pytest.fixture
async def client(anon):
    r = await anon.post("/api/auth/setup", json={"username": "Owner", "password": PASSWORD})
    assert r.status_code == 201, r.text
    return anon


async def set_price(ctx, provider, symbol, price):
    provider.prices[symbol] = price
    quotes = list((await provider.fetch_quotes()).values())
    for q in quotes:
        q.received_at = ctx.market._clock()
    ctx.market.put_quotes(quotes)
