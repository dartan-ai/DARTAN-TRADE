"""¿Subirá el precio? Tres modelos frente a la referencia de repetir la frecuencia histórica."""

import itertools
import os
from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.core.logging import get_logger
from app.ml.evaluation import compare, log_loss, walk_forward
from app.ml.features import LABELS, NAMES

log = get_logger("ml")
JOBS = max(1, (os.cpu_count() or 2) // 2)  # deja núcleos libres para precios y vigilancia de posiciones
Tick = Callable[[], None]


def _logistic():
    return make_pipeline(StandardScaler(), LogisticRegression(alpha=100.0, max_iter=1000))


def _forest():
    return RandomForestClassifier(n_estimators=200, max_depth=5, min_samples_leaf=100, max_features="sqrt", n_jobs=JOBS, random_state=7)


def _boosting():
    from xgboost import XGBClassifier

    return XGBClassifier(
        n_estimators=150, max_depth=3, learning_rate=0.03, subsample=0.7, colsample_bytree=0.7, min_child_weight=50,
        reg_lambda=10, tree_method="hist", n_jobs=JOBS, random_state=7,
    )  # fmt: skip


# Ajustes fijados de antemano y prudentes. No se buscan los mejores: eso sería otra vía de sobreajuste.
MODELS = {
    "logistic": ("Regresión logística", _logistic),
    "forest": ("Random Forest", _forest),
    "xgboost": ("XGBoost", _boosting),
}


def _available() -> dict[str, tuple[str, Callable]]:
    out = dict(MODELS)
    try:
        import xgboost  # noqa: F401
    except Exception as exc:  # en Windows falla si falta la biblioteca de Visual C++, con un error propio de XGBoost
        log.warning("xgboost_unavailable", error=str(exc)[:200])
        del out["xgboost"]
    return out


def study(x: pd.DataFrame, close: np.ndarray, horizon: int, tick: Tick) -> dict:
    """Mide los modelos y solo da una predicción si alguno mejora la referencia con margen suficiente."""
    data = x[list(NAMES)].to_numpy(dtype=float)
    future = np.full(len(close), np.nan)
    future[:-horizon] = close[horizon:]
    known = np.flatnonzero(~np.isnan(future) & ~np.isnan(data).any(axis=1))
    features, y = data[known], (future[known] > close[known]).astype(int)
    models = _available()
    folds = [(a, b) for a, b in walk_forward(len(y), horizon) if len(np.unique(y[a])) == 2]
    if not folds or len(y) < 40 * horizon:
        return {"available": False, "reason": "No hay velas suficientes para entrenar y probar.", "models": []}
    tested = np.concatenate([b for _, b in folds])
    base = np.concatenate([np.full(len(b), y[a].mean()) for a, b in folds])
    truth = y[tested]
    base_loss = log_loss(truth, base)
    rows, probs, last = [], {}, {}
    for key, (name, build) in models.items():
        parts = []
        for a, b in folds:
            tick()
            m = build().fit(features[a], y[a])
            parts.append(m.predict_proba(features[b])[:, 1])
        last[key], probs[key] = m, np.concatenate(parts)
        p = probs[key]
        rows.append(
            {
                "key": key, "name": name, "log_loss": float(log_loss(truth, p).mean()), "auc": float(roc_auc_score(truth, p)) if len(np.unique(truth)) == 2 else None,
                "accuracy": float(((p > 0.5) == truth).mean() * 100), **compare(base_loss, log_loss(truth, p), 2 * horizon, len(models)),
            }
        )  # fmt: skip
    passed = [r for r in rows if r["level"] == "better"]
    best = min(passed or rows, key=lambda r: r["log_loss"])
    tick()
    out = {
        "available": True, "models": rows, "best": best["key"], "publish": bool(passed), "samples": len(y), "tested": len(truth),
        "reference": {"log_loss": float(base_loss.mean()), "accuracy": float(((base > 0.5) == truth).mean() * 100), "up_share": float(truth.mean() * 100)},
        "missing": [name for k, (name, _) in MODELS.items() if k not in models],
        "calibration": calibration(truth, probs[best["key"]]), "importance": _importance(last[best["key"]], features[folds[-1][1]], y[folds[-1][1]]),
        "prediction": None,
    }  # fmt: skip
    if passed and not np.isnan(data[-1]).any():
        final = models[best["key"]][1]().fit(features, y)
        p = float(final.predict_proba(data[-1:])[0, 1])
        similar = next((c for c in out["calibration"] if c["from"] <= p < c["to"]), None)
        out["prediction"] = {"probability_up": p * 100, "similar": similar}
    return out


def calibration(y: np.ndarray, p: np.ndarray) -> list[dict]:
    """De las veces que el modelo dio una probabilidad parecida, cuántas subió de verdad."""
    edges = [0, 0.4, 0.45, 0.5, 0.55, 0.6, 1.0001]
    out = []
    for a, b in itertools.pairwise(edges):
        inside = (p >= a) & (p < b)
        if inside.sum():
            out.append(
                {"from": a, "to": b, "predicted": float(p[inside].mean() * 100), "observed": float(y[inside].mean() * 100), "count": int(inside.sum())}
            )
    return out


def _importance(model, x: np.ndarray, y: np.ndarray) -> list[dict]:
    """Cuánto empeora el modelo en el último tramo de prueba al desordenar cada variable."""
    rng = np.random.default_rng(7)
    pick = rng.choice(len(x), min(len(x), 3000), replace=False)
    x, y = x[pick], y[pick]
    start = log_loss(y, model.predict_proba(x)[:, 1]).mean()
    out = []
    for j, name in enumerate(NAMES):
        mixed = x.copy()
        mixed[:, j] = rng.permutation(mixed[:, j])
        out.append({"name": LABELS[name], "loss": float(log_loss(y, model.predict_proba(mixed)[:, 1]).mean() - start)})
    return sorted(out, key=lambda r: -r["loss"])[:6]
