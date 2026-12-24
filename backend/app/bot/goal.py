"""Bot «objetivo grande»: intenta pasar de 500 a 4.000 ficticios con la IA y moviendo 3 veces lo que tiene.

Al llegar a 4.000 para. Si se queda casi sin nada empieza otro intento. En las pruebas llegó pocas veces en un año, y
la mitad de las cuentas empezadas entre 2021 y 2025 acabó perdiendo. No existe ninguna vía hacia dinero real.
"""

import json

from app.bot.ai import AiService
from app.db.models import GoalBot, GoalTrade

GOAL = 4000


class GoalService(AiService):
    Bot, Trade, ID, NAME = GoalBot, GoalTrade, "goal", "Bot «objetivo grande»"
    LEVELS = (3,)

    async def view(self, user_id: int) -> dict:
        out = await super().view(user_id)
        c, _ = await self._load(user_id)
        return out | {"goal": GOAL, "reached": bool(c.state.get("reached")), "best": max(c.state.get("best", 0), out["budget"], out["equity"])}

    def _headline(self, c: GoalBot, m: dict) -> str:
        return f"Ha llegado a su objetivo con {m['equity']:.0f} {self._currency}." if c.state.get("reached") else super()._headline(c, m)

    def _won(self, equity: float) -> bool:
        return equity >= GOAL

    async def _watch(self, user_id: int) -> None:
        await super()._watch(user_id)
        c, trades = await self._load(user_id)
        m = self._money(c, trades)
        if m["fresh"] and m["equity"] > c.state.get("best", m["budget"]) * 1.001:
            await self._save(user_id, json.loads(json.dumps(c.state)) | {"best": round(m["equity"], 2)})
