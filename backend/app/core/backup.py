"""Copias de seguridad de la base de datos SQLite.

Con PostgreSQL la copia se hace con pg_dump, como explica el README.
Desde la consola: `python -m app.core.backup` guarda una copia solo si hay una actualización de la base de datos pendiente.
"""

import asyncio
import re
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.clock import utcnow
from app.core.config import Settings, get_settings
from app.core.errors import Conflict, NotFound
from app.core.logging import get_logger

log = get_logger("backup")
KEEP = 14
EVERY = timedelta(hours=24)
NAME = re.compile(r"dartan-(\d{8}-\d{6})\.db")


class BackupService:
    def __init__(self, settings: Settings) -> None:
        url = make_url(settings.database_url)
        self._source = Path(url.database) if url.get_backend_name() == "sqlite" and url.database else None
        self._dir = Path(settings.backup_dir)
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self.error: str | None = None

    @property
    def supported(self) -> bool:
        return self._source is not None

    @property
    def folder(self) -> str:
        return str(self._dir.resolve())

    def items(self) -> list[dict]:
        found = []
        for f in self._dir.glob("dartan-*.db") if self._dir.is_dir() else ():
            if m := NAME.fullmatch(f.name):
                at = datetime.strptime(m[1], "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
                found.append({"name": f.name, "created_at": at.isoformat(), "size": f.stat().st_size})
        return sorted(found, key=lambda i: i["name"], reverse=True)

    def path(self, name: str) -> Path:
        # El nombre llega de fuera: solo vale uno con la forma exacta que genera la aplicación.
        if not NAME.fullmatch(name) or not (self._dir / name).is_file():
            raise NotFound("Esa copia no existe")
        return self._dir / name

    def _write(self) -> str:
        self._dir.mkdir(parents=True, exist_ok=True)
        name = f"dartan-{utcnow():%Y%m%d-%H%M%S}.db"
        temp = self._dir / f"{name}.parcial"
        temp.unlink(missing_ok=True)
        try:
            with closing(sqlite3.connect(self._source, timeout=30)) as db:
                db.execute("VACUUM INTO ?", (str(temp),))  # copia coherente aunque la aplicación esté escribiendo
            with closing(sqlite3.connect(temp)) as copy:
                if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("la copia no ha pasado la comprobación")
            temp.replace(self._dir / name)
        finally:
            temp.unlink(missing_ok=True)
        for old in self.items()[KEEP:]:
            (self._dir / old["name"]).unlink(missing_ok=True)
        return name

    async def create(self) -> str:
        if not self.supported:
            raise Conflict("Con PostgreSQL la copia se hace con pg_dump. El README explica cómo.")
        async with self._lock:
            try:
                name = await asyncio.to_thread(self._write)
            except (OSError, sqlite3.Error) as exc:
                self.error = str(exc)[:200]
                log.error("backup_failed", error=self.error)
                raise Conflict(f"No se ha podido guardar la copia: {self.error}") from exc
        self.error = None
        log.info("backup_saved", name=name)
        return name

    def due(self) -> bool:
        items = self.items()
        return not items or utcnow() - datetime.fromisoformat(items[0]["created_at"]) >= EVERY

    def start(self) -> None:
        if self.supported:
            self._task = asyncio.create_task(self._loop(), name="backup")

    async def _loop(self) -> None:
        await asyncio.sleep(60)  # deja arrancar primero a los precios
        while True:
            try:
                if self.due():
                    await self.create()
            except (Conflict, OSError) as exc:
                log.error("backup_loop", error=str(exc)[:200])
            await asyncio.sleep(1800)

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)


def before_update() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    service = BackupService(get_settings())
    if service._source is None or not service._source.is_file():
        return
    with closing(sqlite3.connect(service._source)) as db:
        try:
            row = db.execute("SELECT version_num FROM alembic_version").fetchone()
        except sqlite3.OperationalError:
            return
    if row and row[0] != ScriptDirectory.from_config(Config("alembic.ini")).get_current_head():
        print("Copia de seguridad guardada:", asyncio.run(service.create()))


if __name__ == "__main__":
    sys.exit(before_update())
