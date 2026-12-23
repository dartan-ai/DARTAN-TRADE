"""Los avisos y las señales se entienden sin saber de trading y no prometen nada."""

import itertools
import re

import pytest
from test_analysis import breakout_rows, up

from app.alerts.service import KINDS, full_text, telegram_text
from app.analysis.trend import analyze
from app.signals import plain
from app.signals.engine import FAMILY_LABEL, evaluate
from app.signals.rules import TRIGGERS

JARGON = re.compile(r"confluencia|momentum|alcista|bajista|temporalidad|sobrecompra|sobreventa|\bEMA\b|MACD|VWAP|\bATR\b", re.I)
OLD = (
    "BTC/USDT 1h: Señal alcista por cruce alcista de EMA 9 y 21. "
    "A favor: tendencia, temporalidades superiores, momentum. Confluencia 70 de 100."
)


@pytest.mark.parametrize("side", ["long", "short"])
def test_signal_alert_has_no_jargon_and_fits_the_column(side):
    for label, tf in itertools.product(TRIGGERS[side].values(), plain.TF_TEXT):
        text = plain.signal_message("1000000MOGUSDT/USDT", tf, side, label, 5, 100, "[SIMULADO] ")
        assert not JARGON.search(text) and label not in text and len(text) <= 500
        assert ("subida" if side == "long" else "bajada") in text.splitlines()[0]


def test_signal_alert_says_what_it_is_not():
    sent = telegram_text("signal", plain.signal_message("BTC/USDT", "1h", "long", "Ruptura de resistencia", 3, 60))
    assert sent.startswith("DARTAN TRADE\nBTC/USDT, gráfico de 1 hora: varias pistas apuntan a una subida.")
    assert "Coinciden 3 de las 5 pistas" in sent and "60 puntos de 100, y avisa a partir de 60" in sent
    assert "No es una predicción" in sent and "perdieron dinero" in sent


def test_alerts_saved_by_earlier_versions_are_rewritten():
    text = full_text("signal", OLD)
    assert not JARGON.search(text)
    assert "BTC/USDT, gráfico de 1 hora" in text and "Coinciden 3 de las 5" in text and "70 puntos" in text
    assert plain.EVENT_TEXT["ema_cross_up"] in text
    assert plain.modern("Otro texto cualquiera.") == "Otro texto cualquiera."


def test_every_clue_and_every_candle_alert_has_an_explanation():
    for family, side, verdict in itertools.product(FAMILY_LABEL, ("long", "short"), ("for", "against", "neutral")):
        c = plain.clue({"family": family, "verdict": verdict}, side)
        assert c["plain"] and not JARGON.search(c["plain"] + c["plain_label"])
    codes = {c for t in TRIGGERS.values() for c in t} | {c for k in KINDS.values() for c in k.events}
    assert codes <= plain.EVENT_TEXT.keys()
    assert all(k.help for k in KINDS.values())


def test_summary_and_explanation_of_a_real_signal():
    ev = evaluate(analyze(breakout_rows(), "1h"), {"4h": up(), "1d": up()})
    x = plain.explain(ev.direction, ev.triggers, ev.evidence, ev.score)
    assert ev.summary.startswith("Varias pistas apuntan a una subida.") and not JARGON.search(ev.summary)
    assert x["happened"] and len(x["happened"]) == len(ev.triggers) and x["note"] == plain.SIGNAL_NOTE
