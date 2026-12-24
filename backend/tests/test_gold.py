import math

import numpy as np
import pytest
from bots import WEDNESDAY, balance
from conftest import set_price

from app.bot import gold
from app.bot.account import DAY
from app.bot.live import weekday

URL = "/api/bot/gold"
GOLD, NVDA = "PAXG/USD", "NVDAx/USD"


def slow(closes: list[float], n: int) -> bool:
    """La regla de un periodo, día a día, escrita sin atajos."""
    on, stop = False, 0.0
    for i in range(n - 1, len(closes)):
        window = closes[i - n + 1 : i + 1]
        mid = (max(window) + min(window)) / 2
        if on:
            stop = max(stop, mid)
            on = closes[i] > stop
        elif closes[i] == max(window) > min(window):
            on, stop = True, mid
    return on


@pytest.mark.parametrize("seed", range(5))
def test_each_period_follows_its_rule(seed):
    closes = list(100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0003, 0.02, 420))))
    t = gold.follow(closes)
    assert t.on == tuple(slow(closes, n) for n in gold.WINDOWS)
    assert t.rising(max(closes) * 1.01) == (True,) * 9 and t.rising(min(closes) * 0.9) == (False,) * 9
    assert all(stop < closes[-1] for stop, on in zip(t.stops, t.on, strict=True) if on)
    assert gold.follow(closes[:20]) is None and gold.follow(closes[:100]).on[6:] == (False,) * 3  # sin historia no cuenta


def test_half_goes_to_gold_and_half_to_stocks():
    w = gold.weights({GOLD: 1.0, NVDA: 1.0, "SPYx/USD": 0.0}, {GOLD: 0.2, NVDA: 0.5, "SPYx/USD": 0.2}, 2)
    assert w[GOLD] == pytest.approx(0.475) and w["SPYx/USD"] == 0 and w[NVDA] == pytest.approx(0.95 * 0.4)
    wild = gold.weights({f"{b}/USD": 1.0 for b in (gold.GOLD, *gold.STOCKS)}, {f"{b}/USD": 0.1 for b in (gold.GOLD, *gold.STOCKS)}, 10)
    assert sum(wild.values()) == pytest.approx(0.95)


@pytest.fixture
def trend(ctx, provider, monkeypatch):
    monkeypatch.setattr(gold, "DEAR", 0.2)  # el libro de prueba tiene un 0,1 % a cada lado
    now = [float(WEDNESDAY)]
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])
    days = [t for t in range((WEDNESDAY // DAY - 720) * DAY, WEDNESDAY // DAY * DAY, DAY)]
    for symbol, top in ((GOLD, 4000.0), (NVDA, 200.0)):
        n, closes = len([t for t in days if weekday(t)]), {}
        path = iter(top * (0.5 + 0.5 * i / n + 0.002 * math.sin(i * 1.7)) for i in range(1, n + 1))
        last = top / 2
        for t in days:
            last = next(path) if weekday(t) else last
            closes[t] = last
        provider.candles[(symbol, "1d")] = [[t, c, c * 1.001, c * 0.999, c, 1.0] for t, c in closes.items()] + [[WEDNESDAY // DAY * DAY, last, last, last, last, 1.0]]
        provider.prices[symbol] = last

    async def turn(hours: float = 0.01, **prices) -> dict:
        now[0] += hours * 3600
        for b, p in prices.items():
            provider.prices[f"{b}/USD"] = p
        for s in (GOLD, NVDA):
            await set_price(ctx, provider, s, provider.prices[s])
        bot = ctx.bots["gold"]
        await bot.prepare()
        await bot.tick()
        await bot.step()
        return await bot.view(1)

    turn.now = now
    return turn


async def test_it_buys_what_rises_sells_a_part_and_then_all(client, provider, trend):
    await client.put(URL, json={"enabled": True})
    b = await trend()
    values = {t["symbol"]: t["value"] for t in b["open"]}
    assert set(values) == {GOLD, NVDA} and values[GOLD] == pytest.approx(237.5, rel=0.02) and b["leverage"] == 1 and b["moved"] <= 475
    assert "9 de los 9 periodos" in b["open"][0]["why"] and all(0 < t["stop_loss"] < t["entry_price"] for t in b["open"])
    first = next(t for t in b["open"] if t["symbol"] == GOLD)
    b = await trend(1)
    assert len(b["open"]) == 2 and not b["closed"] and b["fees"] > 0  # no toca lo que ya está bien
    top = provider.prices[GOLD]
    b = await trend(0.1, PAXG=top * 0.9)
    part = next(t for t in b["open"] if t["symbol"] == GOLD)
    assert b["closed"][0]["exit_label"] == "Ajuste de tamaño" and part["qty"] < first["qty"] and "una parte de oro" in b["diary"][0]["text"]
    balance(b)
    b = await trend(0.1, PAXG=top * 0.99)
    assert next(t for t in b["open"] if t["symbol"] == GOLD)["qty"] == part["qty"]  # para volver a comprar espera una hora
    b = await trend(1.1, PAXG=top * 0.99)
    assert next(t for t in b["open"] if t["symbol"] == GOLD)["qty"] > part["qty"] and "Compra más oro" in b["diary"][0]["text"]
    b = await trend(0.1, PAXG=top * 0.4)
    assert [t["symbol"] for t in b["open"]] == [NVDA] and next(t for t in b["closed"] if t["symbol"] == GOLD)["exit_label"] == "Límite de pérdida"
    b = await trend(2, PAXG=top * 0.4)
    assert [t["symbol"] for t in b["open"]] == [NVDA]
    balance(b)


async def test_stocks_wait_while_the_market_is_closed_and_gold_does_not(client, provider, trend):
    provider.closed = frozenset({NVDA})
    await client.put(URL, json={"enabled": True})
    b = await trend()
    assert [t["symbol"] for t in b["open"]] == [GOLD]
    assert "bolsa está cerrada" in next(s["text"] for s in b["sees"] if s["symbol"] == NVDA)
    provider.closed = frozenset()
    assert len((await trend(1))["open"]) == 2


async def test_what_is_still_loading_keeps_its_place(client, ctx, provider, trend, monkeypatch):
    provider.prices["TSLAx/USD"] = 300.0  # de momento sin velas de ayer
    provider.candles[("TSLAx/USD", "1d")] = provider.candles[(NVDA, "1d")][:-9]
    seen, real = [], gold.weights
    monkeypatch.setattr(gold, "weights", lambda shares, vols, among: seen.append((set(shares), among)) or real(shares, vols, among))
    await client.put(URL, json={"enabled": True})
    await trend()
    assert seen[-1] == ({GOLD, NVDA}, 2)
    ctx.bots["gold"]._trends["TSLAx/USD"] = (ctx.bots["gold"]._trends[NVDA][0], None)  # ya se sabe que no tiene historia
    await trend(1)
    assert seen[-1] == ({GOLD, NVDA}, 1)


async def test_a_stock_that_is_dear_to_trade_is_left_alone(client, trend, monkeypatch):
    monkeypatch.setattr(gold, "DEAR", 0.05)
    await client.put(URL, json={"enabled": True})
    assert [t["symbol"] for t in (await trend())["open"]] == [GOLD]
