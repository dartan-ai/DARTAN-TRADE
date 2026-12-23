"""Cifrado de credenciales guardadas en la base de datos.

La clave vive fuera de ella: en DARTAN_SECRET_KEY o en un archivo del servidor. Una copia de la base de datos
sin esa clave no permite leer los secretos.
"""

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.errors import DartanError
from app.core.logging import get_logger

log = get_logger("vault")


class Vault:
    def __init__(self, key: str, path: str) -> None:
        self._given, self._path, self._fernet = key, Path(path), None

    def _cipher(self) -> Fernet:
        if self._fernet is None:
            try:
                self._fernet = Fernet((self._given or self._file_key()).encode())
            except (OSError, ValueError) as exc:
                log.error("vault_key", error=type(exc).__name__)
                raise DartanError(
                    "No se puede usar la clave de cifrado del servidor. Define DARTAN_SECRET_KEY en el archivo .env."
                ) from exc
        return self._fernet

    def _file_key(self) -> str:
        """La primera vez crea el archivo. Nunca lo sustituye: se perdería lo ya cifrado."""
        if not self._path.exists():
            fd = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(Fernet.generate_key())
        return self._path.read_text(encoding="ascii").strip()

    def seal(self, text: str) -> str:
        return self._cipher().encrypt(text.encode()).decode()

    def open(self, sealed: str) -> str | None:
        """None si la clave no es la que lo cifró."""
        try:
            return self._cipher().decrypt(sealed.encode()).decode()
        except (InvalidToken, DartanError):
            log.error("vault_unreadable")
            return None
