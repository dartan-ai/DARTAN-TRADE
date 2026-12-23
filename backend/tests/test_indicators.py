"""Contraste con TA-Lib, una implementación independiente y de referencia."""

import numpy as np
import pandas as pd
import pytest
import talib

from app.analysis import indicators as ind


@pytest.fixture(scope="module")
def df():
    rng = np.random.default_rng(7)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 600)))
    open_ = np.r_[100, close[:-1]]
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.005, 600))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.005, 600))
    return pd.DataFrame({"time": np.arange(600) * 3600, "open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.uniform(1, 100, 600)})  # fmt: skip


def same(ours, theirs, skip=0, tol=1e-8):
    a, b = np.asarray(ours, float)[skip:], np.asarray(theirs, float)[skip:]
    assert np.array_equal(np.isnan(a), np.isnan(b))
    np.testing.assert_allclose(a, b, rtol=tol, atol=tol, equal_nan=True)


@pytest.mark.parametrize("n", [9, 21, 50, 200])
def test_ema(df, n):
    same(ind.ema(df.close, n), talib.EMA(df.close.to_numpy(), n))


def test_sma_and_bollinger(df):
    same(ind.sma(df.close, 20), talib.SMA(df.close.to_numpy(), 20))
    up, mid, low = talib.BBANDS(df.close.to_numpy(), 20, 2, 2)
    b = ind.bollinger(df.close)
    same(b.upper, up, tol=1e-7)
    same(b.mid, mid)
    same(b.lower, low, tol=1e-7)


def test_rsi(df):
    same(ind.rsi(df.close), talib.RSI(df.close.to_numpy(), 14))


def test_atr(df):
    same(ind.atr(df), talib.ATR(df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy(), 14))


def test_macd_and_adx_converge(df):
    """TA-Lib inicia estas dos series de otra forma; tras el calentamiento deben coincidir."""
    line, sig, hist = talib.MACD(df.close.to_numpy())
    m = ind.macd(df.close)
    same(m.macd, line, skip=250, tol=1e-6)
    same(m.signal, sig, skip=250, tol=1e-6)
    same(m["hist"], hist, skip=250, tol=1e-6)
    same(ind.adx(df).adx, talib.ADX(df.high.to_numpy(), df.low.to_numpy(), df.close.to_numpy(), 14), skip=350, tol=1e-6)


def test_obv_changes(df):
    ours, ref = ind.obv(df), talib.OBV(df.close.to_numpy(), df.volume.to_numpy())
    np.testing.assert_allclose(np.diff(ours), np.diff(ref))


def test_vwap_resets_each_utc_day(df):
    v = ind.vwap(df, 3600)
    first = df[df.time == 86400 * 3].index[0]
    x = df.loc[first]
    assert v[first] == pytest.approx((x.high + x.low + x.close) / 3)


def test_flat_market_has_neutral_rsi():
    assert ind.rsi(pd.Series([5.0] * 40)).iloc[-1] == 50


def test_indicators_do_not_look_ahead(df):
    """Añadir velas futuras no puede cambiar ningún valor pasado."""
    full, cut = ind.compute(df, 3600), ind.compute(df.iloc[:400], 3600)
    pd.testing.assert_frame_equal(full.iloc[:400], cut)
