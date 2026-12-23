"""Lanza pruebas en segundo plano, una cada vez, y guarda sus resultados."""

import asyncio
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.indicators import atr, frame
from app.analysis.trend import HIGHER
from app.backtest.engine import Bars, Costs
from app.backtest.validation import FOLDS, METHODS, Cancelled, Setup, evaluate
from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import Conflict, DartanError, NotFound
from app.core.logging import get_logger
from app.db.models import Backtest
from app.market.history import History, HistoryService
from app.risk.engine import Limits
from app.strategies.base import Params, Table
from app.strategies.confluence import WINDOW, long_signals
from app.strategies.library import STRATEGIES

log = get_logger("backtest")
WARMUP = 600
MAX_BARS = 60_000
MIN_BARS = 400
SUMMARY = (
    "total_return",
    "annual_return",
    "sharpe",
    "sortino",
    "max_drawdown",
    "trades",
    "win_rate",
    "profit_factor",
    "expectancy_r",
    "fees",
)


@dataclass
class Job:
    progress: float = 0.0
    phase: str = "Preparando"
    stop: threading.Event = field(default_factory=threading.Event)
    task: asyncio.Task | None = None


def trial_keys(request: dict) -> set[str]:
    """Identifica cada prueba distinta: repetir exactamente la misma no cuenta dos veces."""
    return {
        json.dumps([k, request["method"], p, request["start"], request["end"]], sort_keys=True)
        for k, p in request["strategies"].items()
    }


def tables(rows: list) -> tuple[Table, Bars]:
    df = frame(rows)
    return Table(df), Bars(
        df["time"].to_numpy(), *(df[c].to_numpy(dtype=float) for c in ("open", "high", "low", "close")),
        np.nan_to_num(atr(df).to_numpy(dtype=float)),
    )  # fmt: skip


def compute(request: dict, history: History, higher: dict[str, list], trials: int, job: Job) -> dict:
    """Parte de cálculo, en un hilo aparte. Los pasos se cuentan para poder informar del avance."""
    tf = TF_SECONDS[request["timeframe"]]
    table, bars = tables(history.rows)
    first = int(np.searchsorted(bars.time, request["start"]))
    if len(bars) - first < MIN_BARS:
        raise DartanError(
            f"Solo hay {len(bars) - first} velas en ese periodo y hacen falta {MIN_BARS}. Amplía las fechas o usa una temporalidad menor."
        )
    costs, limits = Costs(**request["costs"]), Limits(**request["limits"])
    exposure = min(limits.max_asset_exposure_pct, limits.max_total_exposure_pct, limits.max_correlated_exposure_pct)
    results, keys = {}, list(request["strategies"])
    for n, key in enumerate(keys):
        strategy, params = STRATEGIES[key], request["strategies"][key]
        variants = strategy.variants(params)
        steps = {"fixed": 1, "oos": len(variants), "walk_forward": len(variants) * FOLDS}[request["method"]]
        done = 0

        def report(share: float, n: int = n) -> None:
            if job.stop.is_set():
                raise Cancelled
            job.progress = 0.25 + 0.75 * (n + min(1.0, share)) / len(keys)

        def tick(report=report, steps=steps) -> None:
            nonlocal done
            report(done / steps)
            done += 1

        job.phase = f"Probando {strategy.name}"
        report(0)
        signals = signal_source(key, table, history.rows, request, higher, first, report)
        setup = Setup(bars, first, signals, params, variants, costs, limits, request["capital"], tf, exposure, tick)
        results[key] = {"name": strategy.name, "requested": params, **evaluate(setup, request["method"], trials)}
    price = bars.close[-1] / bars.open[first] - 1
    return {
        "strategies": results,
        "data": {
            "provider": history.provider, "market": history.market, "simulated": history.simulated, "candles": len(bars) - first,
            "from": int(bars.time[first]), "to": int(bars.time[-1]) + tf, "missing": history.missing, "limited": int(bars.time[first]) > request["start"] + 5 * tf,
            "price_change": float(price * 100), "exposure_pct": exposure,
        },
    }  # fmt: skip


def signal_source(
    key: str,
    table: Table,
    rows: list,
    request: dict,
    higher: dict[str, list],
    first: int,
    report: Callable[[float], None],
) -> Callable[[Params], tuple[np.ndarray, np.ndarray]]:
    strategy = STRATEGIES[key]
    memo: dict[tuple, tuple[np.ndarray, np.ndarray]] = {}
    if strategy.rules is None:
        entries = long_signals(rows, request["timeframe"], higher, first - 1, request["costs"]["fee_pct"], report)
        both = entries, np.zeros(len(entries), dtype=bool)
        return lambda _: both

    def get(p: Params) -> tuple[np.ndarray, np.ndarray]:
        k = tuple(p.items())
        if k not in memo:
            memo[k] = strategy.signals(table, p)
        return memo[k]

    return get


class BacktestService:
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

    async def create(self, user_id: int, request: dict) -> Backtest:
        tf = TF_SECONDS[request["timeframe"]]
        candles = (request["end"] - request["start"]) // tf
        if candles > MAX_BARS:
            days = MAX_BARS * tf // 86400
            raise DartanError(
                f"Ese periodo tiene {candles} velas y el máximo es {MAX_BARS}: unos {days} días en {request['timeframe']}."
            )
        if candles < MIN_BARS:
            raise DartanError(f"Ese periodo tiene {candles} velas y hacen falta al menos {MIN_BARS}.")
        if request["method"] not in METHODS:
            raise DartanError("Método de prueba desconocido")
        for key in request["strategies"]:
            if request["timeframe"] not in STRATEGIES[key].timeframes:
                raise DartanError(f"{STRATEGIES[key].name} no admite la temporalidad {request['timeframe']}")
        async with self._creating:
            return await self._launch(user_id, request)

    async def _launch(self, user_id: int, request: dict) -> Backtest:
        if any(j.task and not j.task.done() for j in self._jobs.values()):
            raise Conflict("Ya hay una prueba en marcha. Espera a que termine o cancélala.")
        job = Job()
        async with self._sessions() as db:
            row = Backtest(
                user_id=user_id,
                symbol=request["symbol"],
                timeframe=request["timeframe"],
                method=request["method"],
                request=request,
            )
            db.add(row)
            await db.commit()
        self._jobs = {row.id: job}
        job.task = asyncio.create_task(self._run(row.id, user_id, request, job))
        return row

    async def _trials(self, user_id: int, request: dict) -> int:
        """Pruebas distintas hechas sobre el mismo mercado y temporalidad, incluida esta."""
        q = select(Backtest.request).where(
            Backtest.user_id == user_id, Backtest.symbol == request["symbol"], Backtest.timeframe == request["timeframe"],
            Backtest.status == "done",
        )  # fmt: skip
        async with self._sessions() as db:
            past = (await db.scalars(q)).all()
        return len(set().union(trial_keys(request), *(trial_keys(r) for r in past)))

    async def _run(self, run_id: int, user_id: int, request: dict, job: Job) -> None:
        status, error, result = "failed", None, None
        try:
            symbol, timeframe, start, end = (request[k] for k in ("symbol", "timeframe", "start", "end"))
            job.phase = "Descargando histórico"

            def loading(share: float) -> None:
                job.progress = 0.2 * share

            history = await self._history.load(symbol, timeframe, start - WARMUP * TF_SECONDS[timeframe], end, loading)
            higher = {}
            if "confluence" in request["strategies"]:
                for tf in HIGHER[timeframe]:
                    try:
                        h = await self._history.load(symbol, tf, start - WINDOW * TF_SECONDS[tf], end)
                    except DartanError:
                        continue  # sin esa temporalidad la señal la trata como desconocida, igual que en directo
                    if h.provider == history.provider:
                        higher[tf] = h.rows
            trials = await self._trials(user_id, request)
            result = await asyncio.to_thread(compute, request, history, higher, trials, job)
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
            log.exception("backtest_crash", run_id=run_id)
            error = f"Error interno ({type(exc).__name__}). Consulta los registros del servidor."
        await self._finish(run_id, status, error, result)

    async def _finish(self, run_id: int, status: str, error: str | None, result: dict | None) -> None:
        async with self._sessions() as db:
            row = await db.get(Backtest, run_id)
            row.status, row.error, row.result, row.finished_at = status, error, result, utcnow()
            if result:
                row.summary = {
                    k: {
                        "name": r["name"], "params": r["params"], "level": r["verdict"]["level"], "title": r["verdict"]["title"],
                        "benchmark": r["benchmark"]["total_return"], **{m: r["metrics"][m] for m in SUMMARY},
                    }
                    for k, r in result["strategies"].items()
                }  # fmt: skip
            await db.commit()

    async def cancel(self, user_id: int, run_id: int) -> None:
        await self.get(user_id, run_id)
        job = self._jobs.get(run_id)
        if job and job.task and not job.task.done():
            job.stop.set()
            if job.phase in ("Preparando", "Descargando histórico"):
                job.task.cancel()

    async def get(self, user_id: int, run_id: int) -> Backtest:
        async with self._sessions() as db:
            row = await db.get(Backtest, run_id)
        if row is None or row.user_id != user_id:
            raise NotFound("La prueba no existe")
        return row

    async def recent(self, user_id: int, limit: int) -> list[dict]:
        b = Backtest
        cols = (
            b.id,
            b.symbol,
            b.timeframe,
            b.method,
            b.status,
            b.error,
            b.request,
            b.summary,
            b.created_at,
            b.finished_at,
        )
        async with self._sessions() as db:
            q = select(*cols).where(b.user_id == user_id).order_by(b.id.desc()).limit(limit)
            return [self.describe(r) for r in (await db.execute(q)).all()]

    def describe(self, row) -> dict:
        job, status, error = self._jobs.get(row.id), row.status, row.error
        if status == "running" and (job is None or job.task is None or job.task.done()):
            status, error = "failed", "La prueba se interrumpió al parar el servidor."
        return {
            "id": row.id, "symbol": row.symbol, "timeframe": row.timeframe, "method": row.method, "status": status, "error": error,
            "request": row.request, "summary": row.summary, "created_at": row.created_at.isoformat(),
            "finished_at": row.finished_at.isoformat() if row.finished_at else None,
            "progress": job.progress if job and status == "running" else None, "phase": job.phase if job and status == "running" else None,
        }  # fmt: skip
