"""Lo que comparten las pruebas de los bots: una IA que opina lo que se le diga y un reloj que se mueve a mano."""

import pytest
from conftest import set_price

from app.bot.live import HOLD, Now, Snap
from app.bot.rules import CHECKS

HOUR = 3600
WEDNESDAY = 1_800_144_000 // 86400 * 86400 + 15 * HOUR
while WEDNESDAY // 86400 % 7 != 6:  # el 1/1/1970 fue jueves
    WEDNESDAY += 86400


def opinion(price: float, expected: float, side: int = 1, hours: int = HOLD, over: int = 0, move: float = 0.04) -> Now:
    """`over`: dirección en la que el movimiento se ha acabado."""
    up, down = (list(CHECKS)[:3], []) if side > 0 else ([], list(CHECKS)[:3])
    return Now(Snap(price, up, down, move, 0.1, 0.01, 0.05), side, expected, hours, expected > 0, {1: over == 1, -1: over == -1})


@pytest.fixture
def ai(ctx, provider, monkeypatch):
    now = [float(WEDNESDAY)]
    monkeypatch.setattr(ctx.market, "_clock", lambda: now[0])

    async def turn(name: str, hours: float = 1, **said) -> None:
        """Pasan `hours`, la IA opina `said` (moneda: argumentos de `opinion` sin el precio) y el bot decide."""
        now[0] += hours * HOUR
        for s in provider.prices:
            await set_price(ctx, provider, s, provider.prices[s])
        said = {"BTC": (-0.01,)} | said
        ctx.sight.now = {f"{b}/USD": opinion(provider.prices[f"{b}/USD"], *(a if isinstance(a, tuple) else (a,))) for b, a in said.items()}
        ctx.sight.at = now[0]
        await ctx.bots[name].tick()
        await ctx.bots[name].step()

    turn.now = now
    return turn


def balance(b: dict) -> None:
    """El dinero cuadra con la suma de sus operaciones."""
    assert b["equity"] == pytest.approx(b["budget"] + sum(t["pnl"] for t in (*b["open"], *b["closed"])))
