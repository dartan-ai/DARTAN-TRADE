"""Clasificación de señales: ¿qué compras de las estrategias tienen más opciones de acabar en ganancia?"""

import itertools
from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.backtest.engine import Costs, simulate
from app.backtest.service import signal_source, tables
from app.ml.evaluation import FOLDS, compare, log_loss
from app.ml.features import NAMES
from app.providers.base import Row
from app.risk.engine import Limits
from app.strategies.library import STRATEGIES

# El resultado se mide en R, así que el tamaño no influye: basta con los límites iniciales de la aplicación.
LIMITS = Limits(
    risk_per_trade_pct=0.5, max_open_positions=5, max_total_exposure_pct=60, max_asset_exposure_pct=25, max_correlated_exposure_pct=40,
    correlation_threshold=0.8, daily_loss_limit_pct=2, max_drawdown_pct=10,
)  # fmt: skip
BLOCK = 5  # operaciones seguidas que se promedian: suelen compartir el mismo momento de mercado


def study(rows: list[Row], x: pd.DataFrame, timeframe: str, higher: dict, costs: Costs, first: int, report: Callable[[float], None]) -> dict:
    table, bars = tables(rows)
    keys = [k for k, s in STRATEGIES.items() if timeframe in s.timeframes]
    request = {"timeframe": timeframe, "costs": {"fee_pct": costs.fee_pct}}
    data = x[list(NAMES)].to_numpy(dtype=float)
    found, live = [], []
    for n, key in enumerate(keys):
        s = STRATEGIES[key]
        step = lambda share, n=n: report((n + share) / len(keys))  # noqa: E731
        step(0.0)
        params = s.defaults()
        entries, exits = signal_source(key, table, rows, request, higher, first, step)(params)
        for t in simulate(bars, entries, exits, params, costs, LIMITS, 10_000, first, len(bars)).trades:
            if t.reason != "end" and not np.isnan(data[t.entry_index - 1]).any():
                found.append((t.entry_index - 1, t.exit_index, n, t.pnl > 0, t.r))
        if entries[-1] and not exits[-1]:
            live.append(n)
    found.sort()
    out = {"available": False, "trades": len(found), "live": [STRATEGIES[keys[n]].name for n in live], "publish": False, "scores": []}
    if len(found) < 300:
        return {**out, "reason": f"Las estrategias solo dejaron {len(found)} operaciones en este periodo y hacen falta 300."}
    at, end, kind, won, r = (np.array(c) for c in zip(*found, strict=True))
    y = won.astype(int)
    kinds = np.eye(len(keys))
    z = np.hstack([data[at], kinds[kind]])
    edges = np.linspace(len(at) // 2, len(at), FOLDS + 1).astype(int)
    probs, base, tested = [], [], []
    for a, b in itertools.pairwise(edges):
        # Solo se aprende de operaciones ya cerradas cuando empieza el tramo de prueba.
        train = np.flatnonzero(end[:a] < at[a])
        if len(np.unique(y[train])) < 2:
            return {**out, "reason": "Casi todas las operaciones terminan igual: no hay nada que clasificar."}
        probs.append(_model().fit(z[train], y[train]).predict_proba(z[a:b])[:, 1])
        base.append(_usual(y[train], kind[train], len(keys))[kind[a:b]])
        tested.append(np.arange(a, b))
    test, p, ref = np.concatenate(tested), np.concatenate(probs), np.concatenate(base)
    truth = y[test]
    verdict = compare(log_loss(truth, ref), log_loss(truth, p), BLOCK)
    cut = np.quantile(p, 2 / 3)
    top, rest = r[test][p >= cut], r[test][p < cut]
    publish = verdict["level"] == "better"
    scores = []
    if publish and live and not np.isnan(data[-1]).any():
        now = np.hstack([np.repeat(data[-1:], len(live), axis=0), kinds[live]])
        final = _model().fit(z, y).predict_proba(now)[:, 1]
        scores = [{"strategy": STRATEGIES[keys[n]].name, "probability": float(v * 100)} for n, v in zip(live, final, strict=True)]
    return {
        **out, "available": True, "publish": publish, "scores": scores, "tested": len(test), "win_rate": float(truth.mean() * 100),
        "auc": float(roc_auc_score(truth, p)) if len(np.unique(truth)) == 2 else None, **verdict,
        "top_r": float(top.mean()), "rest_r": float(rest.mean()), "top_count": len(top),
        "by_strategy": [
            {"name": STRATEGIES[k].name, "trades": int((kind == n).sum()), "win_rate": float(y[kind == n].mean() * 100), "mean_r": float(r[kind == n].mean())}
            for n, k in enumerate(keys) if (kind == n).any()
        ],
    }  # fmt: skip


def _model():
    return make_pipeline(StandardScaler(), LogisticRegression(alpha=20.0, max_iter=1000))


def _usual(y: np.ndarray, kind: np.ndarray, n: int) -> np.ndarray:
    """Tasa de acierto pasada de cada estrategia, acercada a la media cuando hay pocas operaciones."""
    mean = y.mean()
    return np.array([(y[kind == k].sum() + 20 * mean) / ((kind == k).sum() + 20) for k in range(n)])
