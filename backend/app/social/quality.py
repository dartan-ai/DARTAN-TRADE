"""Qué comentarios no cuentan: publicidad, cadenas repetidas y cuentas que publican sin parar.

Son reglas sencillas y visibles. Quitan lo evidente; una campaña bien hecha puede colarse.
"""

import re

PROMO = re.compile(
    r"\bair ?drops?\b|\bgive ?aways?\b|\bpre-?sales?\b|\bwhitelist\b|\b\d{2,}\s?x\b|\bguaranteed\b|\brisk[- ]free\b|\bsignals? (?:group|channel)\b"
    r"|\b(?:join|follow) (?:us|me|our|my|now)\b|\bdm (?:me|for|us|now)\b|\bt\.me/|\bwhats ?app\b|\btelegram (?:group|channel)\b|\bdouble your\b"
    r"|\b(?:sign up|register) (?:now|today|here)\b|\breferral\b|\bpromo ?code\b|\bfree (?:crypto|btc|bitcoin|tokens?|coins?|usdt)\b|\bto the moon\b|\bnext gem\b",
    re.I,
)
TAG = re.compile(r"[#$][A-Za-z]\w*")
WORD = re.compile(r"[a-z]{3,}")
MAX_TAGS = 4
MAX_LINKS = 2
PER_AUTHOR = 3  # comentarios al día que cuentan de una misma cuenta
REASONS = {"promo": "Publicidad", "repeated": "Mensaje repetido", "flood": "Cuenta que publica demasiado", "short": "Sin contenido"}


def fingerprint(text: str) -> str:
    """Mismo mensaje aunque cambien enlaces, números, emojis o mayúsculas."""
    clean = re.sub(r"https?://\S+|@\S+", " ", text.lower())
    return " ".join(WORD.findall(clean))[:200]


def reject(text: str, links: int) -> str | None:
    if PROMO.search(text) or len(TAG.findall(text)) > MAX_TAGS or links > MAX_LINKS:
        return "promo"
    return "short" if len(WORD.findall(text.lower())) < 4 else None
