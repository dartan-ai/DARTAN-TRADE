"""Entrena y mide el clasificador de titulares. Solo hace falta para regenerar el modelo.

    pip install pyarrow
    python tools/train_sentiment.py titulares.parquet

Datos: https://huggingface.co/datasets/HiyawErtiro/bitcoin-news-sentiments-latest (licencia MIT),
archivo actual_news_headlines/train-00000-of-00001.parquet. Las etiquetas las puso un modelo de
lenguaje según el efecto esperado en el precio: medir el acierto es medir el acuerdo con él.
"""

import json
import sys

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.preprocessing import normalize

from app.news.sentiment import LABELS, MODEL_PATH, SentimentModel, features, strip_publisher

VALID_FROM, TEST_FROM = "2025-01-01", "2026-01-01"
GRID = [(terms, alpha) for terms in (6_000, 12_000) for alpha in (1.0, 0.3, 0.1)]


def fit(df: pd.DataFrame, terms: int, alpha: float) -> SentimentModel:
    # Primero se cuentan los términos y después se normaliza sobre los que quedan, como al clasificar.
    vec = CountVectorizer(analyzer=features, max_features=terms, min_df=5, binary=True)
    x = normalize(vec.fit_transform(df["title"]).astype(float))
    lr = LogisticRegression(alpha=alpha, max_iter=2000).fit(x, df["label"])
    order = [list(lr.classes_).index(k) for k in LABELS]
    names = vec.get_feature_names_out()
    weights = {str(n): [round(float(w), 3) for w in lr.coef_[order, i]] for i, n in enumerate(names)}
    return SentimentModel({"meta": {}, "bias": [round(float(b), 4) for b in lr.intercept_[order]], "weights": weights})


def score(m: SentimentModel, df: pd.DataFrame) -> dict:
    guess = [m.classify(t)["label"] for t in df["title"]]
    table = confusion_matrix(df["label"], guess, labels=LABELS)
    opposite = int(table[0, 2] + table[2, 0])
    return {
        "headlines": len(df),
        "accuracy": round(float(accuracy_score(df["label"], guess)), 4),
        "f1_macro": round(float(f1_score(df["label"], guess, average="macro")), 4),
        "baseline_accuracy": round(float(df["label"].value_counts(normalize=True).max()), 4),
        "opposite": round(opposite / len(df), 4),
        "precision": {k: round(float(table[i, i] / max(1, table[:, i].sum())), 4) for i, k in enumerate(LABELS)},
        "recall": {k: round(float(table[i, i] / max(1, table[i].sum())), 4) for i, k in enumerate(LABELS)},
    }


def main(path: str) -> None:
    raw = pd.read_parquet(path)
    df = pd.DataFrame({"date": raw["Date"].str[:10], "title": raw["Headlines"].map(strip_publisher), "label": raw["Sentiment"]})
    # Un titular repetido se queda en su primera fecha: así nunca está a la vez en entrenamiento y prueba.
    df["key"] = df["title"].str.lower().str.replace(r"\W+", " ", regex=True).str.strip()
    df = df.sort_values("date", kind="stable").drop_duplicates("key")
    train, valid, test = df[df.date < VALID_FROM], df[(df.date >= VALID_FROM) & (df.date < TEST_FROM)], df[df.date >= TEST_FROM]
    tried = Parallel(n_jobs=-1)(delayed(lambda t, a: score(fit(train, t, a), valid)["f1_macro"])(t, a) for t, a in GRID)
    results = dict(zip(GRID, tried, strict=True))
    for k, v in results.items():
        print(k, v)
    # A igualdad de acierto se prefiere más regularización: da probabilidades menos exageradas.
    terms, alpha = max(results, key=lambda k: (round(results[k], 2), k[1]))
    final = fit(pd.concat([train, valid]), terms, alpha)
    meta = {
        "source": "HiyawErtiro/bitcoin-news-sentiments-latest", "license": "MIT", "labels_by": "DeepSeek V4 Flash",
        "train_headlines": len(train) + len(valid), "train_until": "2025-12-31", "test_from": TEST_FROM, "test_until": str(test.date.max()),
        "terms": terms, "alpha": alpha, "test": score(final, test),
    }  # fmt: skip
    print(json.dumps(meta, indent=1))
    MODEL_PATH.write_text(
        json.dumps({"meta": meta, "bias": final._bias, "weights": final._weights}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    lean = {k: w[2] - w[0] for k, w in final._weights.items()}
    order = sorted(lean, key=lean.get)
    print("Más negativas:", order[:25], "\nMás positivas:", order[-25:], "\nTamaño:", MODEL_PATH.stat().st_size // 1024, "kB")


if __name__ == "__main__":
    np.random.seed(0)
    main(sys.argv[1])
