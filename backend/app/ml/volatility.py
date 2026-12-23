"""Cuánto puede moverse el precio. Modelo HAR: la volatilidad futura a partir de la de tres plazos."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from app.ml.evaluation import compare, walk_forward
from app.ml.features import realized

COVERAGE = 0.8
FLOOR = 1e-6


def study(df: pd.DataFrame, horizon: int) -> dict:
    close = df["close"].to_numpy(dtype=float)
    past = [np.log(np.maximum(realized(df, k * horizon).to_numpy() / np.sqrt(k), FLOOR)) for k in (1, 5, 20)]
    x = np.column_stack(past)
    target, move = np.full(len(close), np.nan), np.full(len(close), np.nan)
    target[:-horizon] = past[0][horizon:]
    move[:-horizon] = np.log(close[horizon:] / close[:-horizon])
    known = np.flatnonzero(~np.isnan(x).any(axis=1) & ~np.isnan(target))
    if len(known) < 40 * horizon:
        return {"available": False, "reason": "No hay velas suficientes para medir la volatilidad."}
    xk, yk, mk = x[known], target[known], move[known]
    guess, inside, tested = [], [], []
    for a, b in walk_forward(len(known), horizon):
        m = LinearRegression().fit(xk[a], yk[a])
        low, high = _band(m, xk[a], mk[a])
        size = np.exp(m.predict(xk[b]))
        guess.append(m.predict(xk[b]))
        inside.append((mk[b] >= low * size) & (mk[b] <= high * size))
        tested.append(b)
    test, pred = np.concatenate(tested), np.concatenate(guess)
    err = np.abs(yk[test] - pred)
    # Dos referencias: que todo siga como en el último periodo o como en la media de los 20 últimos.
    refs = {"Igual que el último periodo": np.abs(yk[test] - xk[test, 0]), "Media de los 20 últimos periodos": np.abs(yk[test] - xk[test, 2])}
    name, ref = min(refs.items(), key=lambda kv: kv[1].mean())
    verdict = compare(ref, err, 2 * horizon)
    final = LinearRegression().fit(xk, yk)
    low, high = _band(final, xk, mk)
    size = float(np.exp(final.predict(x[-1:])[0]))
    history = np.exp(past[0][~np.isnan(past[0])])
    better = verdict["level"] == "better"
    # Si el modelo no mejora, se muestra la referencia, no el modelo.
    if not better:
        k = 0 if name.startswith("Igual") else 2
        size = float(np.exp(x[-1, k]))
        scaled = mk / np.exp(xk[:, k])
        low, high = np.quantile(scaled, [(1 - COVERAGE) / 2, (1 + COVERAGE) / 2])
        inside = [_inside_reference(xk[:, k], mk, a, b) for a, b in walk_forward(len(known), horizon)]
    return {
        "available": True, "publish": better, "reference": name, "error_model": _factor(err), "error_reference": _factor(ref), **verdict,
        "expected_pct": float((np.exp(size) - 1) * 100), "current_pct": float((np.exp(np.exp(x[-1, 0])) - 1) * 100),
        "percentile": float((history <= size).mean() * 100),
        "range": {
            "price": float(close[-1]), "low": float(close[-1] * np.exp(low * size)), "high": float(close[-1] * np.exp(high * size)),
            "coverage": COVERAGE * 100, "measured": float(np.concatenate(inside).mean() * 100),
        },
        "tested": len(test),
    }  # fmt: skip


def _band(m: LinearRegression, x: np.ndarray, move: np.ndarray) -> tuple[float, float]:
    """Cuantiles de los movimientos pasados, medidos en unidades de la volatilidad prevista."""
    scaled = move / np.exp(m.predict(x))
    low, high = np.quantile(scaled, [(1 - COVERAGE) / 2, (1 + COVERAGE) / 2])
    return float(low), float(high)


def _inside_reference(size: np.ndarray, move: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    scaled = move / np.exp(size)
    low, high = np.quantile(scaled[a], [(1 - COVERAGE) / 2, (1 + COVERAGE) / 2])
    return (scaled[b] >= low) & (scaled[b] <= high)


def _factor(err: np.ndarray) -> float:
    """Error medio como porcentaje: 25 significa que suele fallar por un factor de 1,25."""
    return float((np.exp(err.mean()) - 1) * 100)
