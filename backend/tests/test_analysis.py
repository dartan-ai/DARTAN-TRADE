import numpy as np
import pytest
from conftest import make_rows

from app.analysis.indicators import frame
from app.analysis.levels import levels, pivots
from app.analysis.trend import analyze
from app.signals.engine import evaluate

END = 1_800_000_000


def noisy(drift, n=300, seed=3, vol=0.004):
    rng = np.random.default_rng(seed)
    return list(100 * np.exp(np.cumsum(rng.normal(drift, vol, n))))


@pytest.mark.parametrize(("drift", "expected"), [(0.004, "up"), (-0.004, "down")])
def test_trend_direction(drift, expected):
    s = analyze(make_rows(noisy(drift), end=END), "1h")
    assert s.direction == expected and s.strength >= 75


def test_oscillation_is_a_range():
    s = analyze(make_rows([100 + np.sin(i * 1.3) for i in range(300)], end=END), "1h")
    assert s.direction == "range"


def test_short_history_gives_no_opinion():
    assert analyze(make_rows([1.0] * 59, end=END), "1h") is None


def test_pivots_need_confirmation():
    highs, _ = pivots(frame(make_rows([*range(1, 40), 60.0, 59.0, 58.0], end=END)), 5)
    assert highs == []  # el máximo está ahí, pero aún no tiene cinco velas detrás


def test_levels_group_repeated_touches():
    closes = [100 + 5 * np.sin(i / 5) for i in range(300)]
    found = levels(frame(make_rows(closes, end=END)), atr=1.0)
    assert max(z["touches"] for z in found) >= 5
    assert all(94 < z["price"] < 106 for z in found)


def breakout_rows(volume_last=500.0):
    base = [100 + 2 * np.sin(i / 6) for i in range(290)] + [100.5, 100.8, 101, 101.2, 101.4, 101.5, 101.6, 101.7, 101.8]
    rows = make_rows([*base, 105.0], end=END, volume=100.0)
    rows[-1][5] = volume_last
    return rows


def test_breakout_and_volume_are_detected_on_the_breaking_candle():
    s = analyze(breakout_rows(), "1h")
    assert "breakout_up" in s.events and s.phase == "Ruptura"
    assert s.indicators["volume_ratio"] == pytest.approx(5)


def up():
    return analyze(make_rows(noisy(0.004), end=END), "4h")


def down():
    return analyze(make_rows(noisy(-0.004), end=END), "4h")


def test_signal_explains_itself():
    ev = evaluate(analyze(breakout_rows(), "1h"), {"4h": up(), "1d": up()})
    assert ev.direction == "long" and ev.score >= 60
    assert "Ruptura de resistencia" in ev.triggers
    assert sum(e["verdict"] == "for" for e in ev.evidence) >= 3
    assert ev.plan["stop_loss"] < ev.plan["entry"] < ev.plan["take_profit"]
    assert any("backtesting" in r for r in ev.risks)


def test_higher_timeframe_against_blocks_the_signal():
    ev = evaluate(analyze(breakout_rows(), "1h"), {"4h": down(), "1d": up()})
    assert ev.direction is None and ev.plan is None
    assert any("sentido contrario" in b for b in ev.blockers)


def test_trend_alone_is_not_a_signal():
    s = up()
    s.events = [e for e in s.events if "cross" not in e and "breakout" not in e and "exit" not in e]
    ev = evaluate(s, {"1d": up()})
    assert ev.direction is None
    assert "última vela cerrada" in ev.blockers[0]


def test_analysis_only_depends_on_the_past():
    rows = make_rows(noisy(0.001, 400), end=END)
    before = analyze(rows[:300], "1h").as_dict()
    rows[350][4] *= 3
    assert analyze(rows[:300], "1h").as_dict() == before
