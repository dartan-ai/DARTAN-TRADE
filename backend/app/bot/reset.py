"""Reinicia los cinco bots con su dinero de salida. Conserva sus operaciones, su cuaderno y lo que han aprendido.

Se usa con la aplicación parada: `python -m app.bot.reset`. Solo toca los bots, nunca la cuenta de práctica.
"""

import asyncio
import json
import sys
from decimal import Decimal

from sqlalchemy import select

from app.bot.leverage import SLIPPAGE_BPS, LeverageService, _note, fee_of
from app.container import Container
from app.core.config import Settings
from app.core.errors import DartanError

START = Decimal(500)


async def _close(bot: LeverageService, user_id: int) -> int:
    """Cierra todo a precio de mercado y, si la bolsa está cerrada, al último precio conocido. Devuelve cuántas fueron así."""
    try:
        await bot.stop(user_id)
        return 0
    except DartanError as exc:
        print(f"  {exc.message}")
    left = [t for t in (await bot._load(user_id))[1] if t.status == "open"]
    for t in left:
        if not bot._shut(t.symbol):
            raise DartanError(f"No se ha podido cerrar {t.symbol}")
        if bot._market.cached_quote(t.symbol, t.provider) is None:
            raise DartanError(f"Falta el último precio de {t.symbol}")
        price = bot._mark(t)[0] * (1 - t.side * SLIPPAGE_BPS / 10_000)
        await bot._book(t.id, "manual", price, float(t.qty) * price * fee_of(t.symbol) / 100)
    c, _ = await bot._load(user_id)
    state = json.loads(json.dumps(c.state))
    _note(state, "sell", None, f"Cierra {len(left)} con la bolsa cerrada, al último precio conocido, para empezar de nuevo.")
    await bot._save(user_id, state)
    return len(left)


async def reset(ctx: Container) -> list[dict]:
    out = []
    for bot in (ctx.bot, ctx.leverage, ctx.practice, ctx.goal, ctx.fast):
        async with ctx.sessions() as db:
            users = list((await db.scalars(select(bot.Bot.user_id))).all())
        for user_id in users:
            c, trades = await bot._load(user_id)
            opened = [t for t in trades if t.status == "open"]
            await ctx.market.refresh_quotes(sorted({t.symbol for t in opened}))
            row = {"bot": bot.AUDIT, "run": c.run, "opened": len(opened)}
            row["last_price"] = await _close(bot, user_id) if opened else 0
            c, trades = await bot._load(user_id)
            row["final"] = round(bot._money(c, trades)["equity"], 2)
            if trades:
                await bot.restart(user_id)
            c, _ = await bot._load(user_id)
            if not c.enabled:
                if bot is ctx.goal:
                    await bot.switch(user_id, True)
                elif bot is ctx.fast:
                    await bot.switch(user_id, True, c.leverage)
                else:
                    await bot.configure(user_id, True, START, c.daily_loss_pct, c.leverage, c.minute, c.both)
            c, trades = await bot._load(user_id)
            row |= {"new_run": c.run, "enabled": c.enabled, "budget": float(c.budget), "equity": bot._money(c, trades)["equity"], "trades": len(trades), "way": c.state.get("way")}
            out.append(row)
    return out


async def main() -> None:
    ctx = Container(Settings())
    for p in ctx.providers:
        await p.start()
    try:
        for row in await reset(ctx):
            print(json.dumps(row, ensure_ascii=False))
    finally:
        await ctx.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
