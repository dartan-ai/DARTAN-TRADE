"""Tono de un comentario en inglés sobre criptomonedas: optimista, neutral o pesimista.

Mismo método que los titulares, con palabras aprendidas de comentarios: el clasificador de titulares apenas los entiende.
"""

import json
from functools import lru_cache
from pathlib import Path

from app.news.sentiment import SentimentModel

PATH = Path(__file__).with_name("tone_model.json")


@lru_cache
def model() -> SentimentModel:
    return SentimentModel(json.loads(PATH.read_text(encoding="utf-8")))
