import asyncio

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select, text

from app import __version__
from app.api.deps import COOKIE, Ctx, CurrentUser, Db, user_from_token
from app.db.models import AuditLog

router = APIRouter(tags=["system"])


@router.get("/health")
async def health(ctx: Ctx, db: Db) -> dict:
    """Pública y sin detalles internos: la usan Docker y el balanceador."""
    await db.execute(text("SELECT 1"))
    await ctx.store.ping()
    return {"status": "ok"}


@router.get("/status")
async def status(ctx: Ctx, _: CurrentUser) -> dict:
    s = ctx.settings
    return {
        "version": __version__,
        "environment": s.environment,
        "mode": "PAPER",
        "live_trading": False,
        "simulated": ctx.market.simulated,
        "quote_currency": s.quote_currency.upper(),
        "connected": ctx.live.connected,
        "last_scan": ctx.live.last_scan,
        "scan_timeframes": s.scan_tfs,
        "providers": [
            {
                "name": p.name,
                "label": p.label,
                "simulated": p.simulated,
                "ok": ctx.market.health[p.name].ok,
                "error": ctx.market.health[p.name].error,
                "last_success": ctx.market.health[p.name].last_success,
                "streaming": ctx.live.streaming.get(p.name, False),
                "priority": i + 1,
            }
            for i, p in enumerate(ctx.market.providers)
        ],
        "database": ctx.engine.dialect.name,
        "store": ctx.store.kind,
        "telegram_configured": ctx.telegram.configured,
        "mobile_url": s.mobile_url or None,
    }


@router.get("/audit")
async def audit_log(user: CurrentUser, db: Db, limit: int = Query(100, ge=1, le=500)) -> list[dict]:
    found = (
        await db.scalars(select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.id.desc()).limit(limit))
    ).all()
    return [{"id": a.id, "action": a.action, "detail": a.detail, "created_at": a.created_at.isoformat()} for a in found]


@router.websocket("/ws")
async def stream(ws: WebSocket) -> None:
    ctx = ws.app.state.container
    # Los navegadores no aplican CORS a WebSocket: el origen se comprueba aquí.
    if ws.headers.get("origin", "").rstrip("/") not in ctx.settings.origins:
        await ws.close(code=4403)
        return
    token = ws.cookies.get(COOKIE)
    async with ctx.sessions() as db:
        user = await user_from_token(db, token)
    if user is None:
        await ws.close(code=4401)
        return
    await ws.accept()

    async def sender() -> None:
        async with ctx.bus.subscribe() as queue:
            await ws.send_json({"topic": "quotes", "data": [q.as_dict() for q in ctx.market.quotes.values()]})
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=20)
                except TimeoutError:
                    async with ctx.sessions() as db:
                        if await user_from_token(db, token) is None:
                            await ws.close(code=4401)
                            return
                    msg = {"topic": "ping", "data": None}
                owner = msg["data"].get("user_id") if isinstance(msg["data"], dict) else None
                if owner is None or owner == user.id:
                    await ws.send_json(msg)

    async def receiver() -> None:
        while True:
            await ws.receive_text()  # solo detecta el cierre; el cliente no envía órdenes por aquí

    tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in tasks:
            t.cancel()
        for r in await asyncio.gather(*tasks, return_exceptions=True):
            if isinstance(r, Exception) and not isinstance(r, WebSocketDisconnect | RuntimeError):
                raise r
