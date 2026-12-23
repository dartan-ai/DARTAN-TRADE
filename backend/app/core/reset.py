"""Código de un solo uso para poner otra contraseña cuando se ha olvidado la actual.

Solo se crea desde el equipo donde está instalada la aplicación (`python -m app.core.reset`), nunca desde la web.
En el archivo queda el resumen del código, no el código.
"""

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from app.core.config import get_settings

LIFE = 60 * 60
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin letras y cifras que se confunden


def _digest(code: str) -> str:
    return hashlib.sha256("".join(c for c in code.upper() if c.isalnum()).encode()).hexdigest()


def create(path: Path) -> str:
    """Crea un código y anula el anterior."""
    code = "".join(secrets.choice(ALPHABET) for _ in range(8))
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as f:
        json.dump({"code": _digest(code), "expires": time.time() + LIFE}, f)
    return f"{code[:4]}-{code[4:]}"


def matches(path: Path, code: str) -> bool:
    try:
        saved = json.loads(path.read_text(encoding="ascii"))
        return time.time() < saved["expires"] and hmac.compare_digest(saved["code"], _digest(code))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def spend(path: Path) -> bool:
    """Borra el código. False si otra petición lo ha usado antes: solo entra una."""
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


if __name__ == "__main__":
    print(create(Path(get_settings().reset_file)))
