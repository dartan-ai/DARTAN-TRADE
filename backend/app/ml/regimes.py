"""Regímenes de mercado: grupos de velas parecidas en tendencia y volatilidad.

Los grupos salen de una mezcla de gaussianas. Para que no salten de uno a otro en cada vela, se aplica
un filtro de Markov: hace falta evidencia repetida para cambiar. El filtro solo mira hacia atrás.
"""

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.mixture import GaussianMixture

from app.ml.features import realized, returns

GROUPS = 4
WINDOW = 48
STAY = 0.97  # probabilidad supuesta de seguir en el mismo régimen en la vela siguiente


def study(df: pd.DataFrame, horizon: int, points: int = 300) -> dict:
    """Los grupos se aprenden en la primera mitad y sus estadísticas se miden en la segunda."""
    r, log_c = returns(df), np.log(df["close"])
    path = r.abs().rolling(WINDOW).sum()
    trend = (log_c.diff(WINDOW) / path.where(path > 0)).fillna(0.0).where(path.notna())
    vol = np.log(np.maximum(realized(df, WINDOW), 1e-6))
    x = np.column_stack([trend, vol])
    known = np.flatnonzero(~np.isnan(x).any(axis=1))
    half = known[: len(known) // 2]
    if len(half) < 300:
        return {"available": False, "reason": "No hay velas suficientes para separar regímenes."}
    mean, sd = x[half].mean(axis=0), np.maximum(x[half].std(axis=0), 1e-9)
    z = (x[known] - mean) / sd
    model = GaussianMixture(GROUPS, covariance_type="full", n_init=3, reg_covar=1e-3, random_state=7).fit(z[: len(half)])
    prob = _filter(model, z)
    label = prob.argmax(axis=1)
    centres = model.means_ * sd + mean
    names = _names(centres)
    close = df["close"].to_numpy(dtype=float)
    ahead = np.full(len(close), np.nan)
    ahead[:-horizon] = np.abs(np.log(close[horizon:] / close[:-horizon]))
    second = np.arange(len(half), len(known))
    groups = []
    for k in range(GROUPS):
        mine = second[label[second] == k]
        moves = ahead[known[mine]]
        moves = moves[~np.isnan(moves)]
        groups.append(
            {
                "id": k, **names[k], "share": float(len(mine) / len(second) * 100), "duration": _duration(label[second] == k),
                "move": float(np.median(moves) * 100) if len(moves) else None,
            }
        )  # fmt: skip
    usual = ahead[known[second]]
    recent = known[-points:]
    age = len(label) - 1 - int(np.flatnonzero(label != label[-1])[-1]) if (label != label[-1]).any() else len(label)
    return {
        "available": True, "window": WINDOW, "current": {"id": int(label[-1]), **names[int(label[-1])], "probability": float(prob[-1].max() * 100), "age": age},
        "groups": sorted(groups, key=lambda g: -g["share"]), "usual_move": float(np.nanmedian(usual) * 100),
        "timeline": [[int(df["time"].iloc[i]), float(close[i]), int(k)] for i, k in zip(recent, label[-points:], strict=True)],
    }  # fmt: skip


def _filter(model: GaussianMixture, z: np.ndarray) -> np.ndarray:
    """Probabilidad de cada régimen con lo visto hasta esa vela."""
    joint = np.log(np.maximum(model.weights_, 1e-12)) + np.column_stack(
        [stats.multivariate_normal(m, c).logpdf(z) for m, c in zip(model.means_, model.covariances_, strict=True)]
    )
    # Se quita el peso inicial: a partir de la primera vela lo sustituye el régimen anterior.
    likely = np.exp(joint - np.log(np.maximum(model.weights_, 1e-12)) - joint.max(axis=1, keepdims=True))
    out = np.empty_like(likely)
    now = model.weights_
    for i, seen in enumerate(likely):
        now = (now * STAY + (1 - now) * (1 - STAY) / (GROUPS - 1)) * seen
        now = now / now.sum()
        out[i] = now
    return out


def _names(centres: np.ndarray) -> list[dict]:
    """Nombre según el centro del grupo: hacia dónde y, por orden, con cuánta volatilidad."""
    rank = centres[:, 1].argsort().argsort()
    out = []
    for (trend, _), r in zip(centres, rank, strict=True):
        side = "up" if trend > 0.1 else "down" if trend < -0.1 else "range"
        word = {"up": "Subida", "down": "Bajada", "range": "Lateral"}[side]
        out.append({"name": f"{word}, volatilidad {('muy baja', 'baja', 'alta', 'muy alta')[r]}", "side": side, "volatility": int(r)})
    return out


def _duration(mask: np.ndarray) -> float | None:
    edges = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])))
    lengths = edges[1::2] - edges[::2]
    return float(np.median(lengths)) if len(lengths) else None
