"""Validación temporal y comparación con una referencia, sin mezclar pasado y futuro."""

import itertools
import math
from collections.abc import Iterator

import numpy as np
from scipy import stats

FOLDS = 5
MIN_BLOCKS = 20
CONFIDENCE = 0.99


def walk_forward(n: int, purge: int, folds: int = FOLDS) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """La primera mitad entrena y la segunda se prueba por tramos, reentrenando con todo lo anterior.

    Se descartan las últimas `purge` filas de cada entrenamiento: su resultado se conoce ya dentro del tramo de prueba.
    """
    edges = np.linspace(n // 2, n, folds + 1).astype(int)
    for a, b in itertools.pairwise(edges):
        yield np.arange(0, max(0, a - purge)), np.arange(a, b)


def log_loss(y: np.ndarray, p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def compare(reference: np.ndarray, model: np.ndarray, block: int, tests: int = 1) -> dict:
    """Mejora media del error frente a la referencia y su intervalo.

    Los resultados de velas vecinas se solapan, así que la unidad de medida es el bloque, no la vela.
    `tests` estrecha la exigencia según cuántos modelos se comparan a la vez.
    """
    gain = reference - model
    n = len(gain) // block
    out = {"gain": float(gain.mean()) if len(gain) else None, "low": None, "high": None, "blocks": n}
    out["relative"] = float(gain.mean() / reference.mean() * 100) if len(gain) and reference.mean() else None
    if n < MIN_BLOCKS:
        return {**out, "level": "insufficient"}
    means = gain[: n * block].reshape(n, block).mean(axis=1)
    t = stats.t.ppf(1 - (1 - CONFIDENCE) / 2 / tests, n - 1)
    margin = float(t * means.std(ddof=1) / math.sqrt(n))
    low, high = float(means.mean()) - margin, float(means.mean()) + margin
    level = "better" if low > 0 else "worse" if high < 0 else "inconclusive"
    return {**out, "low": low, "high": high, "level": level}


def mean_interval(x: np.ndarray, tests: int = 1) -> tuple[float, float] | None:
    """Intervalo de la media de observaciones que no se solapan."""
    if len(x) < MIN_BLOCKS:
        return None
    t = stats.t.ppf(1 - (1 - CONFIDENCE) / 2 / tests, len(x) - 1)
    margin = float(t * x.std(ddof=1) / math.sqrt(len(x)))
    return float(x.mean()) - margin, float(x.mean()) + margin


def spaced(index: np.ndarray, gap: int) -> np.ndarray:
    """Deja solo apariciones separadas al menos `gap` velas, para que sus resultados no se solapen."""
    kept, last = [], -gap
    for i in index:
        if i - last >= gap:
            kept.append(i)
            last = i
    return np.array(kept, dtype=int)
