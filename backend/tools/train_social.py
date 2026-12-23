"""Entrena y mide el clasificador de comentarios. Solo hace falta para regenerar el modelo.

    pip install pyarrow
    python tools/train_social.py comentarios.parquet

El archivo tiene tres columnas: `month` (AAAA-MM), `text` (hasta 380 letras alrededor de la mención) y `outlook`
(de 0, muy pesimista, a 4, muy optimista). Sale de unir por `id` dos copias públicas de Hacker News, licencia ODC-By:
https://huggingface.co/datasets/adhikasp/hackernews (textos) y .../hackernews-annotation (valoraciones, columna
`tech_outlook`, solo comentarios de tema `finance_crypto`). Las valoraciones las puso una IA, no personas.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.social.tone import PATH
from tools.train_sentiment import fit, score

TEST_FROM = "2025-01"
LOW, HIGH = 1.5, 2.3  # por debajo, pesimista; desde ahí, optimista. Deja cerca de la cuarta parte a cada lado
TERMS, ALPHA = 12_000, 0.3  # los mismos que el clasificador de titulares: no se han buscado otros


def main(path: str) -> None:
    df = pd.read_parquet(path).drop_duplicates("text")
    df["title"] = df["text"]
    df["label"] = np.select([df["outlook"] < LOW, df["outlook"] >= HIGH], ["negative", "positive"], "neutral")
    train, test = df[df["month"] < TEST_FROM], df[df["month"] >= TEST_FROM]
    # El mismo número de cada clase: con más pesimistas que optimistas, aprendería a contestar «pesimista».
    n = train["label"].value_counts().min()
    m = fit(train.groupby("label").sample(n, random_state=0), TERMS, ALPHA)
    meta = {
        "source": "adhikasp/hackernews-annotation", "license": "ODC-By", "labels_by": "pplx-decider-v1.3", "train_comments": 3 * int(n),
        "train_until": str(train["month"].max()), "test_from": TEST_FROM, "test_until": str(test["month"].max()), "test": score(m, test),
    }  # fmt: skip
    print(json.dumps(meta, indent=1))
    PATH.write_text(json.dumps({"meta": meta, "bias": m._bias, "weights": m._weights}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
