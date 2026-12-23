"""Métricas y contraste estadístico. Lo que no se puede calcular es None, nunca cero."""

import math
from collections.abc import Sequence
from statistics import NormalDist

import numpy as np

from app.backtest.engine import Trade

DAY = 86400
MIN_DAYS = 30  # rendimientos diarios necesarios para Sharpe y Sortino
MIN_TRADES = 30  # por debajo, ninguna conclusión


def _daily(time: np.ndarray, equity: np.ndarray, capital: float) -> np.ndarray:
    """Rendimientos entre cierres de día UTC."""
    if not len(time):
        return np.empty(0)
    day = time // DAY
    last = np.append(np.flatnonzero(np.diff(day)), len(day) - 1)
    values = np.concatenate([[capital], equity[last]])
    return np.diff(values) / values[:-1]


def drawdown(equity: np.ndarray, capital: float) -> np.ndarray:
    full = np.concatenate([[capital], equity])
    peak = np.maximum.accumulate(full)
    return ((peak - full) / peak * 100)[1:]


def metrics(
    time: np.ndarray, equity: np.ndarray, capital: float, trades: Sequence[Trade], in_market: int, tf: int
) -> dict:
    pnl = np.array([t.pnl for t in trades])
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]
    n, final = len(trades), float(equity[-1]) if len(equity) else capital
    total = final / capital - 1
    days = (int(time[-1]) + tf - int(time[0])) / DAY if len(time) else 0
    r = _daily(time, equity, capital)
    enough = len(r) >= MIN_DAYS
    std = float(r.std(ddof=1)) if enough else 0.0
    down = float(np.sqrt(np.mean(np.minimum(r, 0) ** 2))) if enough else 0.0
    year = math.sqrt(365)
    return {
        "days": days,
        "final_equity": final,
        "total_return": total * 100,
        # Anualizar unas semanas exagera el resultado.
        "annual_return": ((1 + total) ** (365 / days) - 1) * 100 if days >= 90 and total > -1 else None,
        "sharpe": float(r.mean()) / std * year if std > 0 else None,
        "sortino": float(r.mean()) / down * year if down > 0 else None,
        "max_drawdown": float(drawdown(equity, capital).max()) if len(equity) else 0.0,
        "trades": n,
        "win_rate": len(wins) / n * 100 if n else None,
        "profit_factor": float(wins.sum() / -losses.sum()) if len(losses) else None,
        "expectancy": float(pnl.mean()) if n else None,
        "expectancy_r": float(np.mean([t.r for t in trades])) if n else None,
        "avg_win": float(wins.mean()) if len(wins) else None,
        "avg_loss": float(losses.mean()) if len(losses) else None,
        "fees": float(sum(t.fees for t in trades)),
        "slippage": float(sum(t.slippage for t in trades)),
        "gross_pnl": float(sum(t.pnl + t.fees + t.slippage for t in trades)),
        "time_in_market": in_market / len(time) * 100 if len(time) else 0.0,
    }


def verdict(trades: Sequence[Trade], trials: int, out_of_sample: bool) -> dict:
    """¿Hay pruebas de que la ganancia media por operación sea mayor que cero?

    Intervalo de la media de R. La confianza se endurece según cuántas pruebas se han hecho sobre
    el mismo mercado (Bonferroni): quien prueba muchas variantes acaba encontrando una buena por azar.
    """
    r = np.array([t.r for t in trades])
    n = len(r)
    out = {
        "trades": n,
        "trials": trials,
        "out_of_sample": out_of_sample,
        "mean_r": float(r.mean()) if n else None,
        "low": None,
        "high": None,
    }
    if n < MIN_TRADES or r.std() == 0:
        return out | {
            "level": "insufficient",
            "title": "Datos insuficientes",
            "text": f"Hay {n} operaciones y hacen falta al menos {MIN_TRADES} para sacar una conclusión.",
        }
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * max(1, trials)))
    margin = z * float(r.std(ddof=1)) / math.sqrt(n)
    low, high = float(r.mean()) - margin, float(r.mean()) + margin
    out |= {"low": low, "high": high}
    if high < 0:
        return out | {
            "level": "negative",
            "title": "Pierde de forma consistente",
            "text": "Después de costes, la pérdida media por operación es estadísticamente clara.",
        }
    if low <= 0:
        side = "gana" if r.mean() > 0 else "pierde"
        return out | {
            "level": "inconclusive",
            "title": "Sin ventaja demostrada",
            "text": f"De media {side}, pero el resultado es compatible con el azar.",
        }
    if not out_of_sample:
        return out | {
            "level": "unconfirmed",
            "title": "Positivo, sin confirmar",
            "text": "Gana en el periodo completo, pero falta comprobarlo fuera de muestra. Repite la prueba con walk-forward.",
        }
    return out | {
        "level": "favorable",
        "title": "Ventaja en el histórico",
        "text": "Gana fuera de muestra más de lo que explica el azar. Sigue sin garantizar resultados futuros: pruébala en Paper Trading.",
    }


def histogram(trades: Sequence[Trade]) -> list[dict]:
    """Operaciones por resultado en R. Los extremos se agrupan para que un valor raro no aplaste el resto."""
    r = np.array([t.r for t in trades])
    if not len(r):
        return []
    edges = np.arange(-2, 6.01, 0.5)
    counts, _ = np.histogram(np.clip(r, -1.999, 5.999), edges)
    return [{"from": float(a), "to": float(a + 0.5), "count": int(n)} for a, n in zip(edges, counts, strict=False)]
