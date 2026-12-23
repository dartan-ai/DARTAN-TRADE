import asyncio
import time

import numpy as np
import pytest

from app.backtest.engine import Costs
from app.backtest.service import Job
from app.backtest.validation import Cancelled
from app.core.clock import TF_SECONDS
from app.market.history import History
from app.ml import anomalies, direction, evaluation, features, patterns, regimes, volatility
from app.ml.service import compute


def market(n=4000, seed=3, vol=None, drift=None, tf="4h"):
    """Paseo aleatorio con mechas y volumen. `vol` y `drift` permiten añadir estructura conocida."""
    rng = np.random.default_rng(seed)
    vol = np.full(n, 0.01) if vol is None else vol
    r = rng.standard_normal(n) * vol + (0 if drift is None else drift)
    close = 100 * np.exp(np.cumsum(r))
    open_ = np.concatenate([[100], close[:-1]])
    wick = np.abs(rng.standard_normal((2, n))) * vol * 0.5
    high, low = np.maximum(open_, close) * (1 + wick[0]), np.minimum(open_, close) * (1 - wick[1])
    size = TF_SECONDS[tf]
    start = (int(time.time()) // size - n) * size
    volume = 1000 * np.exp(rng.standard_normal(n) * 0.3)
    return [[start + i * size, *map(float, row)] for i, row in enumerate(zip(open_, high, low, close, volume, strict=True))]


def swings(n, seed=5):
    """Volatilidad persistente, como la de los mercados reales."""
    rng = np.random.default_rng(seed)
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = 0.99 * x[i - 1] + 0.12 * rng.standard_normal()
    return 0.01 * np.exp(x)


# ---- validación ---------------------------------------------------------------------------
def test_training_never_overlaps_the_result_of_the_test():
    for train, test in evaluation.walk_forward(1000, 24):
        assert train.max() + 24 < test.min()
    tested = np.concatenate([b for _, b in evaluation.walk_forward(1000, 24)])
    assert tested.tolist() == list(range(500, 1000))


def test_comparison_needs_a_real_and_steady_gain():
    rng = np.random.default_rng(1)
    base = np.ones(3000)
    assert evaluation.compare(base, base - 0.1 + rng.normal(0, 0.2, 3000), 10)["level"] == "better"
    assert evaluation.compare(base, base + 0.1 + rng.normal(0, 0.2, 3000), 10)["level"] == "worse"
    assert evaluation.compare(base, base + rng.normal(0, 0.2, 3000), 10)["level"] == "inconclusive"
    assert evaluation.compare(base[:100], base[:100] - 0.5, 10)["level"] == "insufficient"


def test_spaced_events_do_not_share_their_outcome():
    assert evaluation.spaced(np.array([1, 2, 5, 11, 12, 30]), 5).tolist() == [1, 11, 30]


# ---- sin mirar al futuro --------------------------------------------------------------------
def test_features_and_readings_ignore_later_candles():
    rows = market(1500, vol=swings(1500))
    cut = 1200
    full, part = features.table(rows, "4h"), features.table(rows[:cut], "4h")
    np.testing.assert_allclose(features.matrix(full, 6).iloc[:cut], features.matrix(part, 6), rtol=1e-9)
    np.testing.assert_allclose(anomalies.scores(full).iloc[:cut], anomalies.scores(part), rtol=1e-9)
    now, before = patterns.detect(full), patterns.detect(part)
    for key in now:
        assert (now[key][2][:cut] == before[key][2]).all()


def test_regime_filter_only_uses_the_past():
    rng = np.random.default_rng(2)
    z = np.vstack([rng.normal(-2, 1, (400, 2)), rng.normal(2, 1, (400, 2))])
    from sklearn.mixture import GaussianMixture

    gm = GaussianMixture(regimes.GROUPS, random_state=1).fit(z)
    whole, part = regimes._filter(gm, z), regimes._filter(gm, z[:500])
    np.testing.assert_allclose(whole[:500], part)
    np.testing.assert_allclose(whole.sum(axis=1), 1)


# ---- modelos ------------------------------------------------------------------------------------
def test_random_market_gets_no_direction_prediction():
    df = features.table(market(4000), "4h")
    out = direction.study(features.matrix(df, 6), df["close"].to_numpy(), 6, lambda: None)
    assert out["available"] and not out["publish"] and out["prediction"] is None
    assert {m["key"] for m in out["models"]} == {"logistic", "forest", "xgboost"}


def test_a_predictable_market_is_detected():
    """Tramos largos de subida y bajada: aquí sí hay algo que aprender, y el método tiene que verlo."""
    n = 4000
    drift = np.where((np.arange(n) // 60) % 2 == 0, 0.006, -0.006)
    df = features.table(market(n, drift=drift), "4h")
    out = direction.study(features.matrix(df, 6), df["close"].to_numpy(), 6, lambda: None)
    assert out["publish"] and 0 < out["prediction"]["probability_up"] < 100


def test_missing_xgboost_does_not_break_the_analysis(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "xgboost", None)
    df = features.table(market(2500), "4h")
    out = direction.study(features.matrix(df, 6), df["close"].to_numpy(), 6, lambda: None)
    assert out["missing"] == ["XGBoost"] and len(out["models"]) == 2


def test_volatility_range_covers_what_it_says():
    df = features.table(market(6000, vol=swings(6000)), "4h")
    out = volatility.study(df, 6)
    assert out["publish"]
    assert 74 < out["range"]["measured"] < 86
    assert out["range"]["low"] < out["range"]["price"] < out["range"]["high"]


def test_constant_volatility_shows_the_simple_estimate():
    df = features.table(market(3000), "4h")
    out = volatility.study(df, 6)
    # Sin memoria en la volatilidad, el rango sigue siendo válido aunque no haya nada que predecir.
    assert 74 < out["range"]["measured"] < 86


def test_regimes_separate_calm_from_agitated():
    n = 4000
    vol = np.where((np.arange(n) // 400) % 2 == 0, 0.003, 0.03)
    out = regimes.study(features.table(market(n, vol=vol), "4h"), 6)
    assert out["current"]["volatility"] >= 2  # el último tramo es agitado
    assert sum(g["share"] for g in out["groups"]) == pytest.approx(100)
    moves = {g["volatility"]: g["move"] for g in out["groups"] if g["move"] is not None}
    assert moves[max(moves)] > 3 * moves[min(moves)]


def test_a_shock_is_an_anomaly_and_says_why():
    rows = market(3000)
    t, o, h, low, c, v = rows[-1]
    rows[-1] = [t, o, h * 1.2, low, c * 1.15, v * 30]
    out = anomalies.study(features.table(rows, "4h"), 6)
    assert out["now"] and {c["name"] for c in out["latest"][0]["causes"]} == {"Movimiento", "Amplitud de la vela", "Volumen"}
    assert not anomalies.study(features.table(market(3000), "4h"), 6)["now"]


def test_patterns_have_no_effect_in_a_random_market():
    out = patterns.study(features.table(market(6000), "4h"), 6, features.WARMUP)
    assert {r["level"] for r in out["rows"]} <= {"none", "insufficient"}


# ---- informe y API ----------------------------------------------------------------------------------
def full(rows, job=None):
    history = History("BTC/USD", "4h", "simulated", "SIM", True, rows, 0)
    return compute("BTC/USD", "4h", history, {}, Costs(0.8, 5, 5), job or Job())


def test_a_stopped_job_ends():
    job = Job()
    job.stop.set()
    with pytest.raises(Cancelled):
        full(market(1600), job)


async def test_analysis_from_request_to_report(ctx, client, provider):
    provider.long_history = True
    rows = market(6000)

    async def fetch_history(symbol, timeframe, start, end):
        return [r for r in rows if start <= r[0] < end][:1000] if timeframe == "4h" else []

    provider.fetch_history = fetch_history
    r = await client.post("/api/intelligence", json={"symbol": "BTC/USD", "timeframe": "4h"})
    assert r.status_code == 201, r.text
    run = r.json()["id"]
    assert (await client.post("/api/intelligence", json={"symbol": "ETH/USD", "timeframe": "4h"})).status_code == 409
    assert (await client.get(f"/api/intelligence/{run}/report")).status_code == 400
    for _ in range(600):
        d = (await client.get(f"/api/intelligence/{run}")).json()
        if d["status"] != "running":
            break
        await asyncio.sleep(0.1)
    assert d["status"] == "done", d["error"]
    keys = [s["key"] for s in d["result"]["report"]]
    assert keys == ["volatility", "regimes", "direction", "signals", "anomalies", "patterns"]
    page = await client.get(f"/api/intelligence/{run}/report")
    assert "No se publica ninguna predicción" in page.text and "Método y límites" in page.text
    assert (await client.get("/api/intelligence")).json()[0]["status"] == "done"
    assert (await client.get("/api/intelligence/999")).status_code == 404


async def test_short_history_is_explained(ctx, client):
    r = await client.post("/api/intelligence", json={"symbol": "BTC/USD", "timeframe": "1d"})
    await ctx.intelligence._jobs[r.json()["id"]].task
    d = (await client.get(f"/api/intelligence/{r.json()['id']}")).json()
    assert d["status"] == "failed" and "hacen falta 1500" in d["error"]
