"""Señales por confluencia.

Una señal necesita tres cosas:
1. Un disparador en la última vela cerrada (cruce, ruptura o salida de extremo).
2. Acuerdo de al menos tres familias de evidencia independientes.
3. Que las temporalidades superiores no apunten en sentido contrario.

La puntuación mide cuánta evidencia coincide. No es una probabilidad de acierto: en las pruebas
de docs/FASE-2.md estas reglas no mostraron ventaja después de costes.
"""

from dataclasses import dataclass, field

from app.analysis.trend import MarketState, _n, price_text

TRIGGERS = {
    "long": {
        "ema_cross_up": "Cruce alcista de EMA 9 y 21",
        "macd_cross_up": "Cruce alcista de MACD",
        "breakout_up": "Ruptura de resistencia",
        "rsi_exit_oversold": "Salida de sobreventa",
        "golden_cross_up": "Cruce alcista de EMA 50 y 200",
    },
    "short": {
        "ema_cross_down": "Cruce bajista de EMA 9 y 21",
        "macd_cross_down": "Cruce bajista de MACD",
        "breakout_down": "Ruptura de soporte",
        "rsi_exit_overbought": "Salida de sobrecompra",
        "golden_cross_down": "Cruce bajista de EMA 50 y 200",
    },
}
WEIGHTS = {"trend": 25, "higher": 25, "momentum": 20, "volume": 15, "structure": 15}
FAMILY_LABEL = {
    "trend": "Tendencia",
    "higher": "Temporalidades superiores",
    "momentum": "Momentum",
    "volume": "Volumen",
    "structure": "Estructura de precio",
}
MIN_FAMILIES = 3
MIN_SCORE = 60


@dataclass
class Evaluation:
    direction: str | None  # long | short | None
    side: str  # lado evaluado, aunque no haya señal
    score: int
    triggers: list[str]
    evidence: list[dict]  # familia, a favor/en contra/neutral, detalle
    blockers: list[str]
    risks: list[str]
    plan: dict | None
    summary: str
    higher: list[dict] = field(default_factory=list)


def _evidence(side: str, s: MarketState, higher: dict[str, MarketState | None]) -> list[dict]:
    long, i = side == "long", s.indicators
    want, against = ("up", "down") if long else ("down", "up")
    out = []

    def add(family: str, verdict: str, detail: str) -> None:
        out.append(
            {
                "family": family,
                "label": FAMILY_LABEL[family],
                "verdict": verdict,
                "weight": WEIGHTS[family],
                "detail": detail,
            }
        )

    add(
        "trend",
        "for" if s.direction == want else "against" if s.direction == against else "neutral",
        f"{s.label}, coincide el {s.strength} % de los criterios"
        if s.direction != "range"
        else "Mercado lateral en esta temporalidad",
    )

    known = {tf: h for tf, h in higher.items() if h}
    if not known:
        add("higher", "neutral", "Sin datos de temporalidades superiores")
    else:
        dirs = [h.direction for h in known.values()]
        text = " y ".join(f"{tf}: {h.label.lower()}" for tf, h in known.items())
        add("higher", "against" if against in dirs else "for" if want in dirs else "neutral", text)

    hist, r = i["macd_hist"], i["rsi"]
    macd_ok = hist is not None and (hist > 0) == long
    # El RSI acompaña si está en su mitad de la escala y no ha llegado a un extremo.
    rsi_ok = 50 <= r < 70 if long else 30 < r <= 50
    extreme = r >= 70 if long else r <= 30
    verdict = (
        "for"
        if macd_ok and (rsi_ok or "rsi_exit" in "".join(s.events))
        else "against"
        if extreme or (not macd_ok and not rsi_ok)
        else "neutral"
    )
    add("momentum", verdict, f"RSI {_n(r, 1)} e histograma MACD {'positivo' if hist and hist > 0 else 'negativo'}")

    vr = i["volume_ratio"]
    if vr is None:
        add("volume", "neutral", "Sin volumen de referencia")
    else:
        add(
            "volume",
            "for" if vr >= 1.2 else "against" if vr < 0.6 else "neutral",
            f"{_n(vr, 1)} veces la media de 20 velas",
        )

    codes = set(s.events)
    good = {"breakout_up", "rsi_bull_divergence"} if long else {"breakout_down", "rsi_bear_divergence"}
    bad = {"breakout_down", "rsi_bear_divergence"} if long else {"breakout_up", "rsi_bull_divergence"}
    hits = [c.detail for c in s.conditions if c.code in good]
    vwap = i["vwap"]
    if codes & good:
        add("structure", "for", hits[0])
    elif codes & bad:
        add("structure", "against", next(c.detail for c in s.conditions if c.code in bad))
    elif vwap and (s.close > vwap) == long:
        add("structure", "for", f"Precio {'por encima' if long else 'por debajo'} del VWAP ({price_text(vwap)})")
    else:
        add("structure", "neutral", "Sin ruptura ni divergencia, y el VWAP no acompaña")
    return out


def _plan(side: str, s: MarketState) -> dict | None:
    """Niveles de referencia: stop a 2 ATR y objetivo a 2 veces el riesgo."""
    atr = s.indicators["atr"]
    if not atr or atr <= 0:
        return None
    sign = 1 if side == "long" else -1
    stop, target = s.close - sign * 2 * atr, s.close + sign * 4 * atr
    if min(stop, target) <= 0:
        return None
    return {
        "entry": s.close,
        "stop_loss": stop,
        "take_profit": target,
        "stop_pct": 2 * atr / s.close * 100,
        "reward_risk": 2.0,
        "method": "Stop a 2 ATR y objetivo a 4 ATR",
    }


def _risks(side: str, s: MarketState, plan: dict | None, fee_pct: float) -> list[str]:
    i, out = s.indicators, []
    if i["volatility_percentile"] >= 90:
        out.append(
            "La volatilidad está en máximos recientes: el stop puede saltar por ruido y ejecutarse con peor precio."
        )
    if i["volatility_percentile"] <= 10:
        out.append("La volatilidad es muy baja y puede expandirse de golpe en cualquier dirección.")
    near = s.resistances if side == "long" else s.supports
    if near and plan and abs(near[0]["price"] - s.close) < abs(plan["take_profit"] - s.close):
        kind = "resistencia" if side == "long" else "soporte"
        out.append(f"Hay {kind} en {price_text(near[0]['price'])}, antes del objetivo.")
    if plan and 2 * fee_pct > 0.25 * plan["stop_pct"]:
        out.append(
            f"Las comisiones de ida y vuelta ({_n(2 * fee_pct)} %) son grandes frente a un stop del {_n(plan['stop_pct'])} %."
        )
    if side == "short":
        out.append(
            "La cuenta simulada opera al contado y no abre cortos: esta señal sirve para evitar compras o revisar posiciones."
        )
    out.append("Estas reglas no han demostrado ventaja después de costes en backtesting.")
    return out


def evaluate(s: MarketState, higher: dict[str, MarketState | None], fee_pct: float = 0.8) -> Evaluation:
    fired = {side: [label for code, label in t.items() if code in s.events] for side, t in TRIGGERS.items()}
    options = []
    for side in ("long", "short"):
        ev = _evidence(side, s, higher)
        score = sum(e["weight"] for e in ev if e["verdict"] == "for") - sum(
            e["weight"] // 2 for e in ev if e["verdict"] == "against"
        )
        options.append((bool(fired[side]), max(0, score), side, ev))
    options.sort(key=lambda o: (o[0], o[1]), reverse=True)
    _, score, side, ev = options[0]

    favor = [e for e in ev if e["verdict"] == "for"]
    blockers = []
    if not fired[side]:
        blockers.append("No hay cruce, ruptura ni salida de extremo en la última vela cerrada.")
    if fired["long"] and fired["short"]:
        blockers.append("Hay disparadores en las dos direcciones a la vez.")
    if len(favor) < MIN_FAMILIES:
        blockers.append(f"Coinciden {len(favor)} de 5 familias de evidencia y hacen falta {MIN_FAMILIES}.")
    if any(e["family"] == "higher" and e["verdict"] == "against" for e in ev):
        blockers.append("Una temporalidad superior apunta en sentido contrario.")
    if score < MIN_SCORE:
        blockers.append(f"La confluencia es {score} y el mínimo es {MIN_SCORE}.")

    plan = _plan(side, s)
    direction = None if blockers else side
    if direction:
        names = ", ".join(e["label"].lower() for e in favor)
        summary = f"{'Señal alcista' if side == 'long' else 'Señal bajista'} por {fired[side][0][0].lower() + fired[side][0][1:]}. A favor: {names}."
    else:
        summary = "Sin señal. " + blockers[0]
    return Evaluation(
        direction=direction,
        side=side,
        score=score,
        triggers=fired[side],
        evidence=ev,
        blockers=blockers,
        risks=_risks(side, s, plan, fee_pct) if direction else [],
        plan=plan if direction else None,
        summary=summary,
        higher=[
            {
                "timeframe": tf,
                "direction": h.direction if h else None,
                "label": h.label if h else "Sin datos",
                "strength": h.strength if h else None,
                "phase": h.phase if h else None,
            }
            for tf, h in higher.items()
        ],
    )
