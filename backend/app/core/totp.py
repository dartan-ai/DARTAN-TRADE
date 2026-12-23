"""Códigos de un solo uso por tiempo (RFC 6238, SHA-1, 6 dígitos, 30 segundos) y códigos de recuperación."""

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote

STEP = 30
ISSUER = "DARTAN TRADE"


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), step.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return str((int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF) % 1_000_000).zfill(6)


def matching_step(secret: str, code: str, after: int = 0, now: float | None = None) -> int | None:
    """Intervalo al que corresponde el código. Admite uno de desfase y rechaza los ya usados (`after`)."""
    current = int(time.time() if now is None else now) // STEP
    for step in (current, current - 1, current + 1):
        if step > after and hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            return step
    return None


def uri(secret: str, username: str) -> str:
    issuer = quote(ISSUER)
    return f"otpauth://totp/{issuer}:{quote(username)}?secret={secret}&issuer={issuer}"


def recovery_codes(n: int = 8) -> list[str]:
    return [f"{(raw := secrets.token_hex(5))[:5]}-{raw[5:]}" for _ in range(n)]


def hash_recovery(code: str) -> str:
    """Son 40 bits al azar y los intentos están limitados: basta un hash rápido."""
    return hashlib.sha256(code.strip().lower().replace("-", "").encode()).hexdigest()
