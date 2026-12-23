import asyncio
import time

import numpy as np
import pytest
from conftest import FakeProvider, make_rows
from sqlalchemy import func, select

from app.analysis.indicators import atr, frame
from app.analysis.trend import HIGHER, analyze
from app.backtest.engine import Bars, Costs, Trade, simulate
from app.backtest.metrics import metrics, verdict
from app.backtest.service import trial_keys
from app.backtest.validation import Setup, evaluate
from app.core.errors import DartanError
from app.db.models import Candle
from app.market.history import HistoryService, closed_before, missing_spans
from app.risk.engine import Limits
from app.signals.engine import evaluate as evaluate_signal
from app.strategies.base import Table
from app.strategies.confluence import long_signals
from app.strategies.library import STRATEGIES

END = 1_750_000_000 // 86400 * 86400
FREE = Costs(0, 0, 0)
ALL_IN = Limits(100, 5, 100, 100, 100, 0.8, 100, 100)  # sin freno de exposición: facilita el cálculo a mano
PARAMS = {"stop_atr": 1.0, "target_atr": 0.0, "trail_atr": 0.0}


def bars(ohlc, atr_value=10.0):
    x = np.array(ohlc, dtype=float)
    return Bars(np.arange(len(x)) * 3600, *x.T, np.full(len(x), atr_value))


def run(b, entry_at, exit_at=(), params=None, costs=FREE, limits=ALL_IN):
    entries, exits = np.zeros(len(b), bool), np.zeros(len(b), bool)
    entries[list(entry_at)] = True
    exits[list(exit_at)] = True
    return simulate(b, entries, exits, {**PARAMS, **(params or {})}, costs, limits, 1000.0, 0, len(b))


FLAT = [100, 101, 99, 100]


def walk(n=3000, seed=1, drift=0.0, tf="1h"):
    rng = np.random.default_rng(seed)
    rows = make_rows(list(100 * np.exp(np.cumsum(rng.normal(drift, 0.01, n)))), tf, end=END, spread=0.004)
    for r, v in zip(rows, rng.uniform(50, 200, n), strict=True):
        r[5] = float(v)
    return rows


# ---- motor ---------------------------------------------------------------------------
def test_signal_is_filled_at_the_next_open():
    b = bars([FLAT, [100, 130, 99, 130], [120, 125, 119, 124], [126, 127, 125, 126]])
    s = run(b, [1], [2])
    t = s.trades[0]
    assert (t.entry_price, t.exit_price, t.reason) == (120, 126, "rule")
    assert t.entry_index == 2 and t.exit_index == 3
    assert s.equity[-1] == pytest.approx(1000 + t.qty * 6)


def test_stop_wins_when_stop_and_target_are_in_the_same_candle():
    b = bars([FLAT, [100, 120, 85, 110], FLAT])
    t = run(b, [0], params={"target_atr": 1.0}).trades[0]
    assert t.reason == "stop_loss" and t.exit_price == 90


def test_gap_below_the_stop_is_sold_at_the_open():
    b = bars([FLAT, FLAT, [70, 75, 60, 72], FLAT])
    t = run(b, [0]).trades[0]
    assert t.exit_price == 70 and t.r == pytest.approx(-3)


def test_trailing_uses_only_closed_candles():
    # El máximo de 130 sube el stop a 117, pero la caída a 112 de esa misma vela no lo ejecuta.
    b = bars([FLAT, [100, 130, 112, 125], [124, 126, 110, 112], FLAT])
    t = run(b, [0], params={"stop_atr": 2.0, "trail_atr": 1.0}).trades[0]
    assert (t.reason, t.exit_index) == ("trailing_stop", 2) and t.exit_price == pytest.approx(117)


def test_costs_are_charged_on_both_sides():
    b = bars([FLAT, FLAT, FLAT, FLAT])
    s = run(b, [0], [1], costs=Costs(1, 50, 100))
    t = s.trades[0]
    assert t.entry_price == pytest.approx(101) and t.exit_price == pytest.approx(99)
    assert t.fees == pytest.approx(t.qty * 2) and t.slippage == pytest.approx(t.qty * 2)
    assert t.pnl == pytest.approx(-t.qty * 4) and s.equity[-1] == pytest.approx(1000 + t.pnl)


def test_loss_at_the_stop_respects_the_risk_limit():
    limits = Limits(0.5, 5, 60, 25, 40, 0.8, 2, 10)
    s = run(bars([FLAT, FLAT, [100, 100, 80, 85], FLAT]), [0], costs=Costs(0.8, 5, 5), limits=limits)
    assert s.trades[0].reason == "stop_loss" and s.trades[0].r == pytest.approx(-1, abs=1e-6)
    assert -5 <= s.trades[0].pnl < -4.9  # 0,5 % de 1000


def test_accounts_balance_on_random_markets():
    rows, rng = walk(2000), np.random.default_rng(5)
    df = frame(rows)
    b = Bars(
        df["time"].to_numpy(),
        *(df[c].to_numpy() for c in ("open", "high", "low", "close")),
        np.nan_to_num(atr(df).to_numpy()),
    )
    entries, exits = rng.random(2000) < 0.1, rng.random(2000) < 0.05
    p = {"stop_atr": 1.5, "target_atr": 3.0, "trail_atr": 2.0}
    s = simulate(b, entries, exits, p, Costs(0.1, 5, 5), ALL_IN, 1000, 300, 1900)
    assert len(s.trades) > 50 and not np.isnan(s.equity).any() and len(s.equity) == 1600
    assert s.equity[-1] == pytest.approx(1000 + sum(t.pnl for t in s.trades))
    assert {t.reason for t in s.trades} >= {"stop_loss", "take_profit", "trailing_stop", "rule"}
    for a, c in zip(s.trades, s.trades[1:], strict=False):
        assert a.exit_index < c.entry_index or (a.reason == "rule" and a.exit_index <= c.entry_index)
    assert s.trades[0].entry_index >= 300 and s.trades[-1].exit_index < 1900


# ---- sin mirar al futuro -----------------------------------------------------------------
@pytest.mark.parametrize("key", [k for k, s in STRATEGIES.items() if s.rules])
def test_rules_do_not_change_when_the_future_arrives(key):
    rows, s = walk(), STRATEGIES[key]
    full = s.signals(Table(frame(rows)), s.defaults())
    for cut in (900, 1700, 2500):
        part = s.signals(Table(frame(rows[:cut])), s.defaults())
        assert all((f[:cut] == p).all() for f, p in zip(full, part, strict=True))
    assert full[0].sum() > 5 and full[1].sum() > 5


def test_confluence_matches_what_the_app_would_have_shown():
    rows = walk(1500, seed=4, drift=0.0004)
    higher = {}
    for tf, n in (("4h", 4), ("1d", 24)):
        groups = {}
        for r in rows:
            groups.setdefault(r[0] // (n * 3600), []).append(r)
        higher[tf] = [
            [k * n * 3600, g[0][1], max(x[2] for x in g), min(x[3] for x in g), g[-1][4], sum(x[5] for x in g)]
            for k, g in sorted(groups.items()) if len(g) == n
        ]  # fmt: skip
    found = long_signals(rows, "1h", higher, 700, 0.8)
    assert found.sum() >= 3
    rng = np.random.default_rng(0)
    for i in [*np.flatnonzero(found)[:15], *rng.integers(720, 1500, 60)]:
        t = rows[i][0] + 3600
        above = {
            tf: analyze([r for r in higher[tf] if r[0] + s <= t][-720:], tf) for tf, s in (("4h", 14400), ("1d", 86400))
        }
        assert set(above) == set(HIGHER["1h"])
        live = evaluate_signal(analyze(rows[max(0, i - 719) : i + 1], "1h"), above)
        assert (live.direction == "long") == found[i], i


def _setup(rows, key, costs=FREE):
    df, s = frame(rows), STRATEGIES[key]
    table = Table(df)
    b = Bars(
        df["time"].to_numpy(),
        *(df[c].to_numpy() for c in ("open", "high", "low", "close")),
        np.nan_to_num(atr(df).to_numpy()),
    )
    return Setup(
        b, 600, lambda p: s.signals(table, p), s.defaults(), s.variants(s.defaults()), costs, ALL_IN, 1000, 3600, 100
    )


@pytest.mark.parametrize("method", ["oos", "walk_forward"])
def test_parameters_are_chosen_without_seeing_the_test_period(method):
    rows = walk(4000, seed=8)
    base = evaluate(_setup(rows, "ema_crossover"), method, 1)
    changed = [r[:] for r in rows]
    start = next(i for i, r in enumerate(rows) if r[0] >= base["from"])
    for r in changed[start + 1 :]:  # se altera solo lo posterior al primer tramo de elección
        r[1:5] = [x * 3 for x in r[1:5]]
    again = evaluate(_setup(changed, "ema_crossover"), method, 1)
    pick = lambda r: r["folds"][0]["params"] if r["folds"] else r["params"]  # noqa: E731
    assert pick(base) == pick(again)
    assert base["metrics"]["final_equity"] != again["metrics"]["final_equity"]


def test_walk_forward_covers_the_second_half_without_overlap():
    r = evaluate(_setup(walk(4600), "breakout"), "walk_forward", 1)
    assert len(r["folds"]) == 6
    for a, b in zip(r["folds"], r["folds"][1:], strict=False):
        assert a["to"] == b["from"] and b["train_from"] < b["from"]
    assert r["metrics"]["final_equity"] == pytest.approx(1000 + sum(t["pnl"] for t in r["trades"]), abs=0.01)


# ---- métricas ----------------------------------------------------------------------------
def test_metrics_against_hand_calculation():
    t = np.arange(40) * 86400
    equity = 1000 * np.cumprod(np.tile([1.02, 0.99], 20))
    m = metrics(t, equity, 1000, [], 0, 86400)
    r = np.tile([0.02, -0.01], 20)
    assert m["sharpe"] == pytest.approx(r.mean() / r.std(ddof=1) * 365**0.5)
    assert m["sortino"] == pytest.approx(0.005 / (0.0001 / 2) ** 0.5 * 365**0.5)
    assert m["max_drawdown"] == pytest.approx(1)
    assert m["annual_return"] is None and m["win_rate"] is None and m["profit_factor"] is None


def _trades(values):
    return [Trade(0, 1, 0, 1, 1, 1, 1, v, 0, 0, v, "rule") for v in values]


def test_verdict_is_demanding():
    rng = np.random.default_rng(2)
    good, noise = rng.normal(0.4, 1, 100), rng.normal(0.02, 1, 100)
    assert verdict(_trades(good[:29]), 1, True)["level"] == "insufficient"
    assert verdict(_trades(noise), 1, True)["level"] == "inconclusive"
    assert verdict(_trades(good), 1, True)["level"] == "favorable"
    assert verdict(_trades(good), 1, False)["level"] == "unconfirmed"
    assert verdict(_trades(-good), 1, True)["level"] == "negative"
    assert verdict(_trades(good), 1_000_000, True)["level"] != "favorable"  # quien prueba mucho necesita más pruebas


def test_random_markets_do_not_look_profitable():
    levels = [evaluate(_setup(walk(3000, seed=s), k), "walk_forward", 1)["verdict"]["level"]
              for s in range(4) for k in ("ema_crossover", "momentum", "breakout")]  # fmt: skip
    assert levels.count("favorable") <= 1


def test_repeating_the_same_test_is_not_a_new_trial():
    a = {"method": "oos", "start": 1, "end": 2, "strategies": {"momentum": {"x": 1}}}
    assert len(trial_keys(a) | trial_keys(dict(a))) == 1
    assert len(trial_keys(a) | trial_keys({**a, "strategies": {"momentum": {"x": 2}}})) == 2


# ---- estrategias ----------------------------------------------------------------------------
def test_parameters_are_validated():
    s = STRATEGIES["ema_crossover"]
    for bad in ({"fast": 30, "slow": 20}, {"fast": 1}, {"fast": 9.5}, {"nada": 1}):
        with pytest.raises(DartanError):
            s.validate(bad)
    assert s.validate({"fast": 10.0})["fast"] == 10
    for s in STRATEGIES.values():
        assert s.validate(None) == s.defaults() and all(s.coherent(v) for v in s.variants(s.defaults()))
        assert all(p.min <= v <= p.max for p in s.params for v in (p.default, *p.grid))


# ---- histórico ----------------------------------------------------------------------------
def test_missing_spans():
    assert missing_spans([], 0, 100, 10) == [(0, 100)]
    assert missing_spans(list(range(0, 100, 10)), 0, 100, 10) == []
    have = [t for t in range(0, 50_000, 10) if not (100 <= t < 200 or 30_000 <= t < 45_000)]
    assert missing_spans(have, 0, 50_000, 10) == [(100, 200), (30_000, 45_000)]
    assert closed_before([0, 10, 20], 10, 29) == 2 and closed_before([0, 10, 20], 10, 30) == 3


class LongProvider(FakeProvider):
    long_history = True

    def __init__(self, rows):
        super().__init__("largo")
        self.rows, self.asked = rows, []

    async def fetch_history(self, symbol, timeframe, start, end):
        self._check()
        self.asked.append(start)
        return [r for r in self.rows if start <= r[0] < end][:1000]


async def test_history_is_downloaded_once_and_stored(ctx):
    rows = walk(3500)
    p = LongProvider(rows)
    ctx.market.providers.insert(0, p)
    ctx.market.health["largo"] = ctx.market.health["fake"]
    h = HistoryService(ctx.market, ctx.sessions)
    start = int(rows[0][0])
    first = await h.load("BTC/USD", "1h", start, END)
    assert len(first.rows) == 3500 and first.provider == "largo" and len(p.asked) == 4
    again = await h.load("BTC/USD", "1h", start, END)
    assert again.rows == first.rows and len(p.asked) == 4
    await h.load("BTC/USD", "1h", start - 5 * 3600, END)
    assert len(p.asked) == 5  # solo pide el tramo que falta
    async with ctx.sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Candle)) == 3500


async def test_open_candle_is_never_part_of_the_history(ctx, provider):
    now = time.time()
    h = await HistoryService(ctx.market, ctx.sessions).load("BTC/USD", "1h", int(now) - 200 * 3600, int(now) + 9999)
    assert h.rows[-1][0] + 3600 <= now and h.provider == "fake"


# ---- API ------------------------------------------------------------------------------------
BODY = {
    "symbol": "BTC/USD",
    "timeframe": "1h",
    "start": "2026-01-01",
    "strategies": {"ema_crossover": {}, "breakout": {}},
}


async def _finish(client, ctx, run_id):
    await asyncio.wait_for(asyncio.shield(ctx.backtests._jobs[run_id].task), 60)
    return (await client.get(f"/api/backtests/{run_id}")).json()


@pytest.fixture
def long_market(ctx):
    midnight = int(time.time()) // 86400 * 86400
    rng = np.random.default_rng(3)
    rows = make_rows(list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 3000)))), "1h", end=midnight)
    for r, v in zip(rows, rng.uniform(50, 200, 3000), strict=True):
        r[5] = float(v)
    p = LongProvider(rows)
    ctx.market.providers.insert(0, p)
    ctx.market.health["largo"] = ctx.market.health["fake"]
    BODY["start"] = time.strftime("%Y-%m-%d", time.gmtime(rows[700][0] + 86400))
    return p


async def test_backtest_from_request_to_exports(client, ctx, long_market):
    r = await client.post("/api/backtests", json=BODY)
    assert r.status_code == 201, r.text
    assert (await client.post("/api/backtests", json=BODY)).status_code == 409
    d = await _finish(client, ctx, r.json()["id"])
    assert d["status"] == "done", d["error"]
    assert d["request"]["costs"]["fee_pct"] == 0.8 and d["request"]["limits"]["risk_per_trade_pct"] == 0.5
    assert set(d["result"]["strategies"]) == {"ema_crossover", "breakout"}
    one = d["result"]["strategies"]["ema_crossover"]
    assert one["verdict"]["trials"] == 2 and len(one["folds"]) == 6 and one["curve"]
    listed = (await client.get("/api/backtests")).json()
    assert listed[0]["summary"]["breakout"]["trades"] == d["result"]["strategies"]["breakout"]["metrics"]["trades"]
    csv = (await client.get(f"/api/backtests/{d['id']}/trades.csv")).text.strip().splitlines()
    assert len(csv) == 1 + sum(s["metrics"]["trades"] for s in d["result"]["strategies"].values())
    html = await client.get(f"/api/backtests/{d['id']}/report")
    assert "EMA Crossover" in html.text and "<script" not in html.text


async def test_backtest_failures_are_explained(client, ctx, provider):
    r = await client.post("/api/backtests", json={**BODY, "start": "2026-01-01"})  # solo hay 300 velas recientes
    d = await _finish(client, ctx, r.json()["id"])
    assert d["status"] == "failed" and "velas" in d["error"] and "result" not in d
    for bad in (
        {"timeframe": "15m", "start": "2015-01-01"}, {"strategies": {"nada": {}}}, {"strategies": {}}, {"start": "2099-01-01"},
        {"strategies": {"confluence": {}}, "timeframe": "1d", "start": "2020-01-01"}, {"strategies": {"breakout": {"channel": 1}}},
    ):  # fmt: skip
        assert (await client.post("/api/backtests", json={**BODY, **bad})).status_code in (400, 422), bad


async def test_backtest_can_be_cancelled_and_survives_a_restart(client, ctx, long_market):
    run_id = (await client.post("/api/backtests", json=BODY)).json()["id"]
    assert (await client.post(f"/api/backtests/{run_id}/cancel")).status_code == 204
    await asyncio.gather(ctx.backtests._jobs[run_id].task, return_exceptions=True)
    assert (await client.get(f"/api/backtests/{run_id}")).json()["status"] == "cancelled"
    async with ctx.sessions() as db:
        row = await db.get(type(await ctx.backtests.get(1, run_id)), run_id)
        row.status = "running"
        await db.commit()
    ctx.backtests._jobs.clear()
    assert "interrumpió" in (await client.get(f"/api/backtests/{run_id}")).json()["error"]
