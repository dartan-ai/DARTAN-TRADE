from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import __version__
from app.api import (
    alerts,
    auth,
    backtests,
    bot,
    intelligence,
    market,
    moves,
    news,
    paper,
    plans,
    risk,
    social,
    strategies,
    system,
)
from app.container import Container
from app.core.config import Settings, get_settings
from app.core.errors import DartanError
from app.core.logging import configure_logging, get_logger
from app.providers.base import MarketDataProvider

log = get_logger("http")
REQUESTS_PER_MINUTE = 600
LOGOS = "/api/market/logos/"  # una tabla puede pedir cien a la vez: cuentan aparte y el navegador los guarda


def create_app(settings: Settings | None = None, providers: list[MarketDataProvider] | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)
    if errors := settings.startup_errors():
        raise RuntimeError("Configuración no válida: " + "; ".join(errors))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        ctx = Container(settings, providers)
        app.state.container = ctx
        await ctx.load_telegram()
        if settings.enable_background_tasks:
            ctx.live.start()
            ctx.news.start()
            ctx.social.start()
            ctx.training.start()
            ctx.logos.start()
            ctx.backups.start()
        log.info(
            "started", providers=[p.name for p in ctx.providers], database=ctx.engine.dialect.name, store=ctx.store.kind
        )
        try:
            yield
        finally:
            await ctx.close()

    docs = settings.environment != "production"
    app = FastAPI(
        title="DARTAN TRADE",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs" if docs else None,
        openapi_url="/api/openapi.json" if docs else None,
        redoc_url=None,
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin.rstrip("/") not in settings.origins:
                return JSONResponse({"code": "bad_origin", "message": "Origen no permitido"}, 403)
        if request.url.path != "/api/health":
            who = request.client.host if request.client else "-"
            kind = "logos" if request.url.path.startswith(LOGOS) else "rate"
            if await request.app.state.container.store.incr(f"{kind}:{who}", 60) > REQUESTS_PER_MINUTE:
                return JSONResponse(
                    {"code": "rate_limited", "message": "Demasiadas peticiones. Espera un minuto."}, 429
                )
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(DartanError)
    async def domain_error(_: Request, exc: DartanError) -> JSONResponse:
        return JSONResponse(
            jsonable_encoder({"code": exc.code, "message": exc.message, "details": exc.details}), exc.status
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        # No se devuelve el valor recibido: podría ser una contraseña.
        items = [
            {"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")}
            for e in exc.errors()
        ]
        text = "; ".join(f"{i['field']}: {i['message']}" if i["field"] else i["message"] for i in items)
        return JSONResponse({"code": "invalid", "message": f"Datos no válidos. {text}", "details": items}, 422)

    @app.exception_handler(Exception)
    async def crash(request: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled", path=request.url.path, error=type(exc).__name__, exc_info=exc)
        return JSONResponse({"code": "internal", "message": "Error interno. Consulta los registros del servidor."}, 500)

    for r in (system.router, auth.router, market.router, paper.router, plans.router, risk.router, alerts.router, strategies.router, bot.router, backtests.router, intelligence.router, moves.router, news.router, social.router):
        app.include_router(r, prefix="/api")
    return app
