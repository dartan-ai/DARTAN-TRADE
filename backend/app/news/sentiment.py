"""Sentimiento de un titular en inglés: regresión logística sobre palabras, con pesos legibles.

El modelo vive en `sentiment_model.json` y lo genera `tools/train_sentiment.py`, que también guarda
allí los aciertos medidos con titulares posteriores a los de entrenamiento.
"""

import html
import itertools
import json
import math
import re
from functools import lru_cache
from pathlib import Path

LABELS = ("negative", "neutral", "positive")
MODEL_PATH = Path(__file__).with_name("sentiment_model.json")
# Por debajo de esta probabilidad no se afirma que la noticia sea positiva o negativa.
MIN_CONFIDENCE = 0.5

_PUBLISHER = re.compile(r"\s[-–—|]\s[^-–—|]{2,40}$")
_NUMBER = re.compile(r"[$€£]?\d[\d.,]*\s?(?:%|percent\b|k\b|m\b|b\b|bn\b|million\b|billion\b|trillion\b)?")
_WORD = re.compile(r"#[a-z]+|[a-z][a-z']*")


def strip_publisher(title: str) -> str:
    """Quita el medio que algunos agregadores añaden al final: no debe influir en el resultado."""
    return _PUBLISHER.sub("", title)


def _number(m: re.Match) -> str:
    raw = m.group().strip()
    if raw.endswith(("%", "percent")):
        return " #pct "
    return " #money " if raw[0] in "$€£" else " #num "


def tokens(title: str) -> list[str]:
    text = html.unescape(title).lower().replace("’", "'").replace("‘", "'")
    words = [w.removesuffix("'s").strip("'") for w in _WORD.findall(_NUMBER.sub(_number, text))]
    return [w for w in words if w]


def features(title: str) -> set[str]:
    """Palabras sueltas y parejas seguidas. Cada una cuenta una sola vez."""
    words = tokens(title)
    return {*words, *(f"{a} {b}" for a, b in itertools.pairwise(words))}


class SentimentModel:
    def __init__(self, data: dict) -> None:
        self.meta: dict = data["meta"]
        self._bias: list[float] = data["bias"]
        self._weights: dict[str, list[float]] = data["weights"]

    def classify(self, title: str) -> dict:
        found = sorted(f for f in features(title) if f in self._weights)
        # Norma 1, igual que en el entrenamiento: un titular largo no pesa más por serlo.
        norm = 1 / math.sqrt(len(found)) if found else 0.0
        raw = [b + norm * sum(self._weights[f][k] for f in found) for k, b in enumerate(self._bias)]
        top = max(raw)
        exp = [math.exp(x - top) for x in raw]
        probs = [x / sum(exp) for x in exp]
        best = probs.index(max(probs))
        known = len(found) >= 2
        label = LABELS[best] if known and probs[best] >= MIN_CONFIDENCE else "neutral"
        lean = {f: norm * (self._weights[f][2] - self._weights[f][0]) for f in found}
        words = sorted(lean, key=lambda f: -abs(lean[f]))[:4]
        return {
            "label": label,
            "score": round(probs[2] - probs[0], 4) if known else 0.0,
            "confidence": round(probs[LABELS.index(label)], 4),
            "words": [{"text": w, "weight": round(lean[w], 3)} for w in words if abs(lean[w]) >= 0.05],
        }


@lru_cache
def model() -> SentimentModel:
    return SentimentModel(json.loads(MODEL_PATH.read_text(encoding="utf-8")))
