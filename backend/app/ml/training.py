"""Repaso semanal de la IA del bot con todo el histórico disponible.

La IA del bot ya aprende de nuevo cada día con las velas que da Kraken. Aquí se comprueba, con datos que no había visto,
si aprender de más años o de todas las monedas a la vez la mejora. Nada se cambia solo: un candidato que gane aquí tiene
que superar además la prueba del bot, con comisiones.
"""

import asyncio
from datetime import timedelta

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import rules
from app.core.clock import utcnow
from app.core.errors import DartanError
from app.core.logging import get_logger
from app.db.models import Training
from app.market.history import HistoryService
from app.market.service import BACKGROUND
from app.ml.evaluation import compare

log = get_logger("training")
DAY, H = 86400, rules.HORIZON
START = 1483228800  # 01/01/2017: antes no hay velas diarias públicas en los proveedores que usa la aplicación
EVERY = timedelta(days=7)
TESTED = 365  # días finales con los que se examina
STEP = 30  # días entre reentrenamientos
USED = 720  # velas que da Kraken: con ellas aprende el bot
CANDIDATES = {
    "years3": "Aprender de los 3 últimos años",
    "all": "Aprender de toda su historia",
    "pooled": "Aprender de todas las monedas a la vez",
}
KEEP = 60


def fit(x: np.ndarray, y: np.ndarray) -> tuple[float, np.ndarray]:
    mx, my = x.mean(axis=0), y.mean()
    b = np.linalg.lstsq(x - mx, y - my, rcond=None)[0]
    return float(my - mx @ b), b


def study(series: dict[str, pd.DataFrame]) -> dict:
    """Error de cada forma de aprender en el último año, reentrenando cada mes solo con el pasado."""
    data = {}
    for base, df in series.items():
        x = rules._sizes(df["close"].reset_index(drop=True))
        y = np.full(len(x), np.nan)
        y[:-H] = x[H:, 0]
        t = df["time"].to_numpy(dtype=np.int64)
        ready = ~np.isnan(x).any(axis=1)
        data[base] = (t[ready], x[ready], y[ready])
    if not data:
        raise DartanError("No hay histórico para repasar la IA")
    end = max(int(t[-1]) for t, _, _ in data.values()) + DAY
    errors: dict[str, dict[int, list[float]]] = {k: {} for k in ("used", *CANDIDATES)}
    for a in range(end - TESTED * DAY, end, STEP * DAY):
        # El resultado de una semana se conoce siete días después: lo posterior no se puede usar para aprender.
        past = {b: (t <= a - (H + 1) * DAY) & ~np.isnan(y) for b, (t, _, y) in data.items()}
        px = np.concatenate([x[past[b]] for b, (_, x, _) in data.items()])
        py = np.concatenate([y[past[b]] for b, (_, _, y) in data.items()])
        if len(py) < rules.MIN_HISTORY:
            continue
        pooled = fit(px, py)
        for b, (t, x, y) in data.items():
            test = (t >= a) & (t < a + STEP * DAY) & ~np.isnan(y)
            if not test.any():
                continue
            models = {"pooled": pooled}
            # El bot recibe 720 velas y las 140 primeras solo sirven para calcular las medidas.
            for name, days in (("used", USED - 20 * H), ("years3", 3 * 365), ("all", 10**6)):
                known = past[b] & (t > a - days * DAY)
                if known.sum() >= rules.MIN_HISTORY:
                    models[name] = fit(x[known], y[known])
            if len(models) < len(errors):
                continue
            for name, (i, w) in models.items():
                for when, e in zip(t[test].tolist(), np.abs(y[test] - i - x[test] @ w).tolist(), strict=True):
                    errors[name].setdefault(when, []).append(e)
    days = sorted(errors["used"])
    if not days:
        raise DartanError("No hay histórico suficiente para repasar la IA")
    mean = {k: np.array([np.mean(v[t]) for t in days]) for k, v in errors.items()}
    pct = {k: float((np.exp(v.mean()) - 1) * 100) for k, v in mean.items()}
    rows = [
        {"key": k, "name": name, "error": pct[k], **{x: v for x, v in compare(mean["used"], mean[k], 2 * H, len(CANDIDATES)).items() if x in ("level", "relative")}}
        for k, name in CANDIDATES.items()
    ]
    better = [r for r in rows if r["level"] == "better"]
    return {
        "error": pct["used"], "candidates": rows, "winner": min(better, key=lambda r: r["error"])["key"] if better else None,
        "assets": len(data), "candles": int(sum(len(d) for d in series.values())), "from": min(int(d["time"].iloc[0]) for d in series.values()),
        "to": end, "tested_days": len(days),
    }  # fmt: skip


class TrainingService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], history: HistoryService, quote: str, disabled: str | None = None) -> None:
        self._sessions, self._history, self._quote, self.disabled = sessions, history, quote.upper(), disabled
        self._task: asyncio.Task | None = None
        self.running = False

    def start(self) -> None:
        if not self.disabled:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _loop(self) -> None:
        BACKGROUND.set(True)
        await asyncio.sleep(120)  # primero arrancan los precios
        while True:
            try:
                last = await self.last()
                if last is None or utcnow() - last.created_at >= EVERY:
                    await self.run()
            except (SQLAlchemyError, DartanError, OSError) as exc:
                log.warning("training_failed", error=str(exc)[:300])
            except Exception:
                log.exception("training_crash")
            await asyncio.sleep(3600)

    async def last(self) -> Training | None:
        async with self._sessions() as db:
            return await db.scalar(select(Training).order_by(Training.id.desc()).limit(1))

    async def run(self) -> dict:
        self.running = True
        try:
            end, series = int(utcnow().timestamp()) // DAY * DAY, {}
            for base in rules.BASES:
                try:
                    h = await self._history.load(f"{base}/{self._quote}", "1d", START, end)
                except DartanError as exc:
                    log.warning("training_skips", base=base, error=exc.message[:200])
                    continue
                series[base] = pd.DataFrame({"time": [int(r[0]) for r in h.rows], "close": [r[4] for r in h.rows]})
            result = await asyncio.to_thread(study, series)
            async with self._sessions() as db:
                db.add(Training(result=result))
                old = (await db.scalars(select(Training).order_by(Training.id.desc()).offset(KEEP))).all()
                for o in old:
                    await db.delete(o)
                await db.commit()
            log.info("trained", winner=result["winner"], candles=result["candles"])
            return result
        finally:
            self.running = False

    async def view(self) -> dict:
        async with self._sessions() as db:
            rows = (await db.scalars(select(Training).order_by(Training.id.desc()).limit(12))).all()
        return {
            "disabled": self.disabled, "running": self.running, "used": USED, "every_days": EVERY.days,
            "runs": [{**r.result, "at": r.created_at.isoformat()} for r in rows],
        }  # fmt: skip
