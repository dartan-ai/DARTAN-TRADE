"""Lanza los análisis en segundo plano, uno cada vez, y guarda sus resultados."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.trend import HIGHER
from app.backtest.engine import Costs
from app.backtest.service import Job
from app.backtest.validation import Cancelled
from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import Conflict, DartanError, NotFound
from app.core.logging import get_logger
from app.db.models import Analysis
from app.market.history import History, HistoryService
from app.ml import anomalies, direction, features, patterns, regimes, signals, statistics, volatility
from app.ml.report import HOURS, write
from app.strategies.confluence import WINDOW

log = get_logger("ml")
DAYS = {"15m": 365, "1h": 3 * 365, "4h": 6 * 365, "1d": 10 * 365}
MIN_CANDLES = 1500
KEEP = 100
LIMITS = (
    "Los modelos aprenden de la primera parte del histórico y se miden en la siguiente, en cinco tramos. Entre ambas se descartan las velas cuyo resultado aún no se conocía.",
    "Una predicción solo se publica si mejora la referencia sencilla con un margen del 99 %, ajustado por el número de modelos comparados. Si analizas muchos activos, alguno puede superarlo por azar.",
    "Los ajustes de los modelos se fijaron de antemano. No se buscan los que mejor resultado dan.",
    "El histórico es de Binance cuando está disponible, porque Kraken solo publica 720 velas. El precio es muy parecido y el volumen no es el mismo.",
    "Los modelos no conocen las noticias. Un suceso inesperado puede sacar el precio de cualquier rango.",
    "Nada de esto es una recomendación ni garantiza resultados futuros.",
)


def compute(symbol: str, timeframe: str, history: History, higher: dict[str, list], costs: Costs, job: Job) -> dict:
    tf, horizon, rows = TF_SECONDS[timeframe], features.HORIZON[timeframe], history.rows
    if len(rows) < MIN_CANDLES:
        raise DartanError(f"Solo hay {len(rows)} velas de {symbol} en {timeframe} y hacen falta {MIN_CANDLES}. Prueba una temporalidad menor.")

    def step(share: float, phase: str | None = None) -> None:
        if job.stop.is_set():
            raise Cancelled
        job.progress = 0.2 + 0.8 * min(1.0, share)
        job.phase = phase or job.phase

    step(0, "Calculando variables")
    df = features.table(rows, timeframe)
    x = features.matrix(df, horizon)
    first = features.WARMUP
    step(0.03, "Separando regímenes y anomalías")
    found = {"regimes": regimes.study(df, horizon), "anomalies": anomalies.study(df, horizon)}
    step(0.12, "Midiendo la volatilidad y los patrones")
    found |= {
        "volatility": volatility.study(df, horizon), "patterns": patterns.study(df, horizon, first), "statistics": statistics.study(df, horizon, tf, first),
    }  # fmt: skip
    fits = len(direction.MODELS) * 5 + 1
    done = 0

    def tick() -> None:
        nonlocal done
        step(0.15 + 0.35 * done / fits, "Entrenando y probando modelos")
        done += 1

    found["direction"] = direction.study(x, df["close"].to_numpy(dtype=float), horizon, tick)
    step(0.5, "Clasificando las señales de las estrategias")
    found["signals"] = signals.study(rows, x, timeframe, higher, costs, first, lambda s: step(0.5 + 0.48 * s))
    end = int(rows[-1][0]) + tf
    out = {
        **found, "span": HOURS[timeframe], "horizon": horizon, "valid_until": end + horizon * tf, "limits": list(LIMITS), "fee_pct": costs.fee_pct,
        "data": {
            "provider": history.provider, "market": history.market, "simulated": history.simulated, "candles": len(rows), "from": int(rows[0][0]), "to": end,
            "missing": history.missing,
        },
    }  # fmt: skip
    return {**out, "report": write(out)}


class IntelligenceService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], history: HistoryService) -> None:
        self._sessions, self._history = sessions, history
        self._jobs: dict[int, Job] = {}
        self._creating = asyncio.Lock()

    async def close(self) -> None:
        tasks = []
        for j in self._jobs.values():
            j.stop.set()
            if j.task:
                j.task.cancel()
                tasks.append(j.task)
        await asyncio.gather(*tasks, return_exceptions=True)

    async def create(self, user_id: int, symbol: str, timeframe: str, costs: Costs) -> int:
        async with self._creating:
            if any(j.task and not j.task.done() for j in self._jobs.values()):
                raise Conflict("Ya hay un análisis en marcha. Espera a que termine o cancélalo.")
            async with self._sessions() as db:
                row = Analysis(user_id=user_id, symbol=symbol, timeframe=timeframe)
                db.add(row)
                await db.commit()
                old = (await db.scalars(select(Analysis).where(Analysis.user_id == user_id).order_by(Analysis.id.desc()).offset(KEEP))).all()
                for o in old:
                    await db.delete(o)
                await db.commit()
            job = Job()
            self._jobs = {row.id: job}
            job.task = asyncio.create_task(self._run(row.id, symbol, timeframe, costs, job))
            return row.id

    async def _run(self, run_id: int, symbol: str, timeframe: str, costs: Costs, job: Job) -> None:
        status, error, result = "failed", None, None
        try:
            job.phase = "Descargando histórico"
            tf = TF_SECONDS[timeframe]
            end = int(utcnow().timestamp()) // tf * tf
            start = end - DAYS[timeframe] * 86400

            def loading(share: float) -> None:
                job.progress = 0.2 * share

            history = await self._history.load(symbol, timeframe, start, end, loading)
            higher = {}
            for name in HIGHER[timeframe] if timeframe != "1d" else ():
                try:
                    h = await self._history.load(symbol, name, start - WINDOW * TF_SECONDS[name], end)
                except DartanError:
                    continue
                if h.provider == history.provider:
                    higher[name] = h.rows
            result = await asyncio.to_thread(compute, symbol, timeframe, history, higher, costs, job)
            status = "done"
        except Cancelled:
            status = "cancelled"
        except asyncio.CancelledError:
            job.stop.set()
            await asyncio.shield(self._finish(run_id, "cancelled", None, None))
            raise
        except DartanError as exc:
            error = exc.message
        except Exception as exc:
            log.exception("analysis_crash", run_id=run_id)
            error = f"Error interno ({type(exc).__name__}). Consulta los registros del servidor."
        await self._finish(run_id, status, error, result)

    async def _finish(self, run_id: int, status: str, error: str | None, result: dict | None) -> None:
        async with self._sessions() as db:
            row = await db.get(Analysis, run_id)
            row.status, row.error, row.result, row.finished_at = status, error, result, utcnow()
            await db.commit()

    async def get(self, user_id: int, run_id: int) -> Analysis:
        async with self._sessions() as db:
            row = await db.get(Analysis, run_id)
        if row is None or row.user_id != user_id:
            raise NotFound("El análisis no existe")
        return row

    async def cancel(self, user_id: int, run_id: int) -> None:
        await self.get(user_id, run_id)
        job = self._jobs.get(run_id)
        if job and job.task and not job.task.done():
            job.stop.set()
            if job.phase in ("Preparando", "Descargando histórico"):
                job.task.cancel()

    async def recent(self, user_id: int, limit: int = 50) -> list[dict]:
        a = Analysis
        cols = (a.id, a.symbol, a.timeframe, a.status, a.error, a.created_at, a.finished_at)
        async with self._sessions() as db:
            q = select(*cols).where(a.user_id == user_id).order_by(a.id.desc()).limit(limit)
            return [self.describe(r) for r in (await db.execute(q)).all()]

    def describe(self, row) -> dict:
        job, status, error = self._jobs.get(row.id), row.status, row.error
        running = bool(job and job.task and not job.task.done())
        if status == "running" and not running:
            status, error = "failed", "El análisis se interrumpió al parar el servidor."
        return {
            "id": row.id, "symbol": row.symbol, "timeframe": row.timeframe, "status": status, "error": error,
            "created_at": row.created_at.isoformat(), "finished_at": row.finished_at.isoformat() if row.finished_at else None,
            "progress": job.progress if status == "running" else None, "phase": job.phase if status == "running" else None,
        }  # fmt: skip
