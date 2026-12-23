"""Bot automático en la cuenta simulada: revisa el mercado una vez al día y explica cada decisión.

Toda compra pasa además por el motor de riesgo de la cuenta. No existe ninguna vía hacia dinero real.
"""

import asyncio
import json
import math
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.alerts.service import AlertService
from app.analysis.trend import _n, price_text
from app.bot import rules
from app.bot.eye import Eye, explained
from app.core.clock import TF_SECONDS, utcnow
from app.core.errors import Conflict, DartanError, RiskRejected
from app.core.logging import get_logger
from app.db.audit import audit
from app.db.models import AlertRule, BotConfig, PaperAccount, PaperPosition
from app.market.service import MarketService
from app.paper.service import OrderRequest, PaperService

log = get_logger("bot")
KEY, DAY = "bot", TF_SECONDS["1d"]
EVERY = 60  # segundos entre intentos cuando falta algún dato
DIARY = 60
EVIDENCE = json.loads((Path(__file__).parent / "evidence.json").read_text(encoding="utf-8"))
D = Decimal
MINUTE_ON = "Ahora puede comprar en cualquier minuto del día, en cuanto se cumplan las condiciones."
MINUTE_OFF = "Ahora solo compra una vez al día, con el precio de cierre."


def _pct(x: float, d: int = 1) -> str:
    return f"{_n(x, d)} %"


def _many(n: int) -> str:
    return f"{n} de {len(rules.CHECKS)} condiciones"


class BotService:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        market: MarketService,
        paper: PaperService,
        alerts: AlertService,
        eye: Eye,
        currency: str,
    ) -> None:
        self._sessions, self._market, self._paper, self._alerts = sessions, market, paper, alerts
        self._eye, self._currency = eye, currency
        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._tried: dict[int, float] = {}
        self._acted: dict[int, float] = {}  # la última mirada con la que ya intentó comprar

    # ---- lectura ------------------------------------------------------------------
    async def _load(self, user_id: int) -> tuple[BotConfig, PaperAccount, list[PaperPosition]]:
        async with self._sessions() as db:
            c = await db.get(BotConfig, user_id)
            if c is None:
                c = BotConfig(user_id=user_id, enabled=False, budget=D(200), daily_loss_pct=2.0, minute=False, state={}, updated_at=utcnow())
            a = await db.get(PaperAccount, user_id)
            q = select(PaperPosition).where(
                PaperPosition.user_id == user_id, PaperPosition.generation == a.generation, PaperPosition.strategy == KEY
            )
            return c, a, list((await db.scalars(q.order_by(PaperPosition.id))).all())

    def _money(self, c: BotConfig, positions: list[PaperPosition]) -> dict:
        """El capital del bot es su presupuesto más lo ganado o perdido por sus propias operaciones."""
        items = [self._paper.position_dict(p) for p in positions]
        opened = [i for i in items if i["status"] == "open"]
        pnl = sum(i["pnl"] for i in items)
        return {
            "budget": float(c.budget), "equity": float(c.budget) + pnl, "pnl": pnl, "invested": sum(i["value"] for i in opened),
            "fresh": all(i["mark_fresh"] for i in opened), "open": opened, "closed": [i for i in items if i["status"] != "open"],
        }  # fmt: skip

    @staticmethod
    def _current(c: BotConfig, a: PaperAccount) -> dict:
        """El diario de una cuenta reiniciada no vale para la nueva."""
        return c.state if c.state.get("generation") == a.generation else {"generation": a.generation}

    async def view(self, user_id: int) -> dict:
        c, a, positions = await self._load(user_id)
        state, m = self._current(c, a), self._money(c, positions)
        why = state.get("why", {})
        for p in (*m["open"], *m["closed"]):
            p["why"] = why.get(str(p["id"]))
        today = state.get("day") == self._today()
        base = state.get("base") if today else None
        return {
            "enabled": c.enabled, "daily_loss_pct": c.daily_loss_pct, "minute": c.minute, "now": self._eye.view(), "currency": self._currency,
            **{k: m[k] for k in ("budget", "equity", "pnl", "invested", "open")}, "closed": m["closed"][::-1][:50],
            "day_pnl": m["equity"] - base if base else 0.0, "paused": bool(today and state.get("paused")),
            "checked_at": state.get("checked_at"), "next_check": (int(self._market._clock()) // DAY + 1) * DAY,
            "headline": state.get("headline"), "readings": list(state.get("readings", {}).values()), "diary": state.get("diary", []),
            "names": {k: v[0] for k, v in rules.CHECKS.items()}, "needed": rules.ENTER,
            "risk_pct": rules.risk_pct(m["equity"], m["budget"]), "limits": {"max_positions": rules.MAX_POSITIONS, "min_order": rules.MIN_ORDER}, "evidence": EVIDENCE, "fee_pct": a.fee_pct,
        }  # fmt: skip

    def _today(self) -> int:
        return int(self._market._clock()) // DAY

    # ---- configuración ---------------------------------------------------------------
    async def configure(self, user_id: int, enabled: bool, budget: Decimal, daily_loss_pct: float, minute: bool | None = None) -> dict:
        async with self._locks[user_id]:
            _, a, positions = await self._load(user_id)
            if budget > a.cash + sum((p.qty * p.entry_price for p in positions if p.status == "open"), D(0)):
                raise DartanError(f"Tu cuenta de práctica no tiene {_n(float(budget))} {self._currency} libres para el bot")
            async with self._sessions() as db:
                row = await db.get(BotConfig, user_id)
                if row is None:
                    row = BotConfig(user_id=user_id, state={})
                    db.add(row)
                state = dict(self._current(row, a))
                if row.budget is not None and row.budget != budget and state.get("base"):
                    state["base"] += float(budget - row.budget)  # cambiar el presupuesto no es ganar ni perder
                if enabled and not row.enabled:
                    state.pop("seen", None)  # al encender revisa el mercado en el momento
                    self._note(state, "on", None, f"Bot encendido con {_n(float(budget))} {self._currency} ficticios.")
                    if await db.scalar(select(AlertRule.id).where(AlertRule.user_id == user_id, AlertRule.kind == KEY)) is None:
                        db.add(AlertRule(user_id=user_id, kind=KEY, cooldown_minutes=0))
                elif row.enabled and not enabled:
                    self._note(state, "off", None, "Bot apagado. No compra nada más; lo que ya tiene conserva su límite de pérdida.")
                if minute is not None and minute != bool(row.minute):
                    row.minute = minute
                    self._note(state, "on", None, MINUTE_ON if minute else MINUTE_OFF)
                row.enabled, row.budget, row.daily_loss_pct, row.state, row.updated_at = enabled, budget, daily_loss_pct, state, utcnow()
                audit(db, user_id, "bot.saved", enabled=enabled, budget=str(budget), daily_loss_pct=daily_loss_pct)
                await db.commit()
            self._tried.pop(user_id, None)
        return await self.view(user_id)

    async def stop(self, user_id: int) -> dict:
        """Apaga el bot y vende todo lo que compró. No toca las demás posiciones de la cuenta."""
        async with self._locks[user_id]:
            c, a, positions = await self._load(user_id)
            state = dict(self._current(c, a))
            self._note(state, "off", None, "Bot apagado a mano.")
            await self._save(user_id, state, enabled=False)  # primero deja de comprar, después vende
            failed = []
            for p in (p for p in positions if p.status == "open"):
                try:
                    done = await self._paper.close(user_id, p.id, "bot_stop")
                    self._note(state, "sell", p.symbol, f"Vende {p.symbol} porque has pulsado «Vender todo y apagar». {self._result(done)}")
                except Conflict:
                    continue  # la cerró su límite de pérdida entretanto
                except DartanError as exc:
                    failed.append(f"{p.symbol}: {exc.message}")
            await self._save(user_id, state)
        if failed:
            raise DartanError("El bot está apagado, pero no se ha podido vender " + "; ".join(failed))
        return await self.view(user_id)

    async def _save(self, user_id: int, state: dict, enabled: bool | None = None) -> None:
        async with self._sessions() as db:
            row = await db.get(BotConfig, user_id)
            if row is None:
                return
            row.state = json.loads(json.dumps(state))  # copia: SQLAlchemy solo guarda objetos nuevos
            if enabled is not None:
                row.enabled = enabled
            await db.commit()

    @staticmethod
    def _note(state: dict, kind: str, symbol: str | None, text: str) -> None:
        entry = {"at": utcnow().isoformat(), "kind": kind, "symbol": symbol, "text": text}
        state["diary"] = [entry, *state.get("diary", [])][:DIARY]

    def _result(self, p: PaperPosition) -> str:
        pnl = float(p.realized_pnl)
        return f"{'Gana' if pnl > 0 else 'Pierde'} {_n(abs(pnl))} {self._currency}, comisiones incluidas."

    # ---- trabajo ------------------------------------------------------------------------
    async def enabled(self) -> bool:
        async with self._sessions() as db:
            return await db.scalar(select(BotConfig.user_id).where(BotConfig.enabled).limit(1)) is not None

    async def step(self) -> None:
        async with self._sessions() as db:
            users = list((await db.scalars(select(BotConfig.user_id))).all())
        for user_id in users:
            async with self._locks[user_id]:
                await self._step(user_id)

    async def _step(self, user_id: int) -> None:
        c, a, positions = await self._load(user_id)
        holding = [p for p in positions if p.status == "open"]
        if not c.enabled and not holding and not c.state.get("holding"):
            return
        before = self._current(c, a)
        state = json.loads(json.dumps(before))
        news: list[tuple[str, str | None, str]] = []
        self._closed_elsewhere(state, positions, news)
        self._daily_limit(state, c, positions, news)
        clock = self._market._clock()
        candle = (self._today() - 1) * DAY  # última vela diaria cerrada
        if state.get("seen") != candle and clock - self._tried.get(user_id, 0) >= EVERY and clock % DAY >= 5:
            self._tried[user_id] = clock
            await self._review(user_id, c, a, holding, state, candle, news)
        if c.enabled and c.minute and state.get("seen") == candle and self._acted.get(user_id) != self._eye.at:
            self._acted[user_id] = self._eye.at
            await self._minute(user_id, c, a, state, candle, news)
        if state != before:
            for kind, symbol, text in news:
                self._note(state, kind, symbol, text)
            await self._save(user_id, state)
        for kind, symbol, text in news:
            await self._alerts.system(
                KEY, f"Bot: {text}"[:500], user_id=user_id, symbol=symbol, severity="warning" if kind == "pause" else "info"
            )

    def _closed_elsewhere(self, state: dict, positions: list[PaperPosition], news: list) -> None:
        """El límite de pérdida lo vigila la cuenta cada 2 segundos: aquí solo se cuenta lo que pasó."""
        waiting = state.setdefault("holding", [])
        for p in positions:
            if p.id in waiting and p.status != "open":
                waiting.remove(p.id)
                reason = {
                    "stop_loss": f"Vende {p.symbol} porque el precio ha llegado a su límite de pérdida.",
                    "emergency": f"Vende {p.symbol} por la parada de emergencia.",
                    "manual": f"Has cerrado a mano la operación de {p.symbol}.",
                }.get(p.exit_reason or "")
                if reason:
                    news.append(("sell", p.symbol, f"{reason} {self._result(p)}"))

    def _daily_limit(self, state: dict, c: BotConfig, positions: list[PaperPosition], news: list) -> None:
        m = self._money(c, positions)
        if not m["fresh"]:
            return
        if state.get("day") != self._today():
            state.update(day=self._today(), base=round(m["equity"], 4), paused=False)
        lost = state["base"] - m["equity"]
        if c.enabled and not state["paused"] and lost > 0 and lost >= state["base"] * c.daily_loss_pct / 100:
            state["paused"] = True
            news.append(
                ("pause", None, f"Hoy pierde {_n(lost)} {self._currency} y llega a tu tope del {_pct(c.daily_loss_pct)}. No comprará más hasta mañana.")
            )

    async def _review(self, user_id: int, c: BotConfig, a: PaperAccount, holding: list[PaperPosition], state: dict, candle: int, news: list) -> None:
        found, failed = await self._eye.closed()
        held = {p.symbol: p for p in holding}
        leader = self._eye.leader
        if leader in failed or any(s in failed for s in held) or not found:
            return  # sin Bitcoin o sin lo que ya tiene no se decide nada: se reintenta en un minuto
        said: dict[str, tuple[str, str]] = {}
        for symbol, p in list(held.items()):
            r = found.get(symbol)
            if r is None:
                continue
            if r.score > rules.LEAVE:
                said[symbol] = await self._trim(user_id, p, r, state, news)
                continue
            try:
                done = await self._paper.close(user_id, p.id, KEY)
            except Conflict:
                continue
            state["holding"] = [i for i in state["holding"] if i != p.id]
            del held[symbol]
            text = f"Vende {symbol} porque la subida se ha acabado: solo cumple {_many(r.score)}. {self._result(done)}"
            said[symbol] = ("sell", text)
            news.append(("sell", symbol, text))
        top = found.get(leader)
        calm = top is not None and top.score >= rules.LEADER_MIN
        order = sorted((s for s, r in found.items() if r and s not in said), key=lambda s: (-found[s].score, -found[s].momentum))
        for symbol in order:
            r = found[symbol]
            if r.score < rules.ENTER:
                said[symbol] = ("wait", f"No compra: cumple {_many(r.score)} y hacen falta {rules.ENTER}.")
            elif not calm:
                said[symbol] = ("wait", f"No compra: cumple {_many(r.score)}, pero Bitcoin está cayendo y suele arrastrar a las demás.")
            elif not c.enabled:
                said[symbol] = ("wait", "No compra: el bot está apagado.")
            elif state.get("paused"):
                said[symbol] = ("wait", "No compra: hoy ya ha llegado a tu tope de pérdida.")
            elif len(held) >= rules.MAX_POSITIONS:
                said[symbol] = ("wait", f"No compra: ya tiene {rules.MAX_POSITIONS} operaciones abiertas, su máximo.")
            else:
                said[symbol] = await self._buy(user_id, c, a, symbol, r, state, candle, held, news)
        bought = [s for s, (k, _) in said.items() if k == "buy"]
        state["readings"] = {
            s: {
                "symbol": s, "score": r.score if r else None, "checks": explained(r), "move_pct": r.move * 100 if r else None,
                "action": said[s][0] if s in said else "none", "text": said[s][1] if s in said else "Aún no tiene historia suficiente para que el bot la valore.",
            }
            for s, r in found.items()
        }  # fmt: skip
        state["headline"] = self._headline(bought, held, calm, top, [s for s, (k, t) in said.items() if k == "wait"], found)
        state["checked_at"] = utcnow().isoformat()
        if not failed:
            state["seen"] = candle  # si faltó algún activo se vuelve a mirar, sin repetir compras: el identificador es único por vela
        if not bought and not failed and not any(n[0] in ("buy", "sell") for n in news):
            self._note(state, "wait", None, state["headline"])

    async def _minute(self, user_id: int, c: BotConfig, a: PaperAccount, state: dict, candle: int, news: list) -> None:
        """Compra durante el día lo que ya cumple las condiciones, sin esperar al cierre. No vende: eso lo hace el cierre."""
        found = self._eye.current()
        top = found.get(self._eye.leader)
        if state.get("paused") or not top or top.score < rules.LEADER_MIN:
            return
        _, _, positions = await self._load(user_id)
        held = {p.symbol: p for p in positions if p.status == "open"}
        for symbol in sorted((s for s, r in found.items() if r.score >= rules.ENTER and s not in held), key=lambda s: (-found[s].score, -found[s].momentum)):
            if len(held) >= rules.MAX_POSITIONS:
                return
            action, text = await self._buy(user_id, c, a, symbol, found[symbol], state, candle, held, news)
            if symbol in state.get("readings", {}):
                state["readings"][symbol] |= {"action": action, "text": text}
            if action == "buy":
                state["headline"] = f"Hoy ha comprado {symbol} en cuanto ha cumplido las condiciones."

    async def _trim(self, user_id: int, p: PaperPosition, r: rules.Reading, state: dict, news: list) -> tuple[str, str]:
        """Mantiene la operación y, si ha crecido tanto que pesa demasiado, vende lo que sobra."""
        keep = f"La tiene comprada y la mantiene: cumple {_many(r.score)}."
        c, _, positions = await self._load(user_id)
        m = self._money(c, positions)
        value = next((i["value"] for i in m["open"] if i["id"] == p.id), 0.0)
        part = rules.excess(value, m["equity"]) if m["fresh"] else 0.0
        if not part:
            return "hold", keep
        try:
            done = await self._paper.close(user_id, p.id, "bot_trim", qty=D(str(round(float(p.qty) * part, 8))))
        except DartanError:
            return "hold", keep  # la cerró su límite de pérdida o no hay precio: se vuelve a mirar mañana
        text = (
            f"Vende una parte de {p.symbol} porque ha subido tanto que ya era el {_pct(value / m['equity'] * 100, 0)} de su dinero. "
            f"La deja en el {_pct(rules.ASSET_PCT, 0)} para no depender de una sola. {self._result(done)}"
        )
        news.append(("sell", p.symbol, text))
        state["why"] = dict(list({**state.get("why", {}), str(done.id): text}.items())[-DIARY:])
        return "sell", text

    @staticmethod
    def _headline(bought: list[str], held: dict, calm: bool, top: rules.Reading | None, waiting: list[str], found: dict) -> str:
        if bought:
            return f"Hoy ha comprado {', '.join(bought)}."
        kept = f"Mantiene {len(held)} {'operación abierta' if len(held) == 1 else 'operaciones abiertas'}. " if held else ""
        if not calm and top:
            return f"{kept}Hoy no compra: Bitcoin cumple {_many(top.score)} de subida y hacen falta {rules.LEADER_MIN}. Cuando cae, suele arrastrar a las demás."
        ready = sum(1 for s in waiting if found[s] and found[s].score >= rules.ENTER)
        if ready:
            return f"{kept}Hoy no compra más. En la lista tienes el motivo de cada una."
        return f"{kept}Hoy no compra: ninguna criptomoneda cumple las {rules.ENTER} condiciones que pide."

    async def _buy(
        self, user_id: int, c: BotConfig, a: PaperAccount, symbol: str, r: rules.Reading, state: dict, candle: int, held: dict, news: list
    ) -> tuple[str, str]:
        no = lambda why: ("wait", f"No compra: {why}.")  # noqa: E731
        try:
            q = self._market.cached_quote(symbol)
            if not q or not self._market.fresh(q):
                q = (await self._market.refresh_quotes([symbol])).get(symbol)
            if not q:
                return no("no llega un precio reciente")
            price = q.ask or q.last
            usual = r.move / math.sqrt(rules.HORIZON)
            if abs(price / r.close - 1) > usual:
                return no(f"desde el cierre de ayer el precio ya se ha movido más de lo que espera en un día ({_pct(usual * 100)})")
            _, _, positions = await self._load(user_id)
            m, far = self._money(c, positions), rules.stop_distance(r.move)
            value, reason = rules.order_value(m["equity"], m["budget"], m["invested"], far, a.fee_pct)
            if reason:
                return no(reason)
            stop = price * (1 - far)
            p = await self._paper.place(
                user_id,
                OrderRequest(
                    client_order_id=f"bot-{symbol.replace('/', '-')}-{a.generation}-{candle}", symbol=symbol, strategy=KEY,
                    stop_loss=D(str(round(stop, 10))), qty=D(str(round(value / price, 8))),
                ),
            )  # fmt: skip
        except RiskRejected as exc:
            return no(f"lo impiden tus límites de riesgo ({exc.message})")
        except DartanError as exc:
            return no(exc.message[:1].lower() + exc.message[1:])
        if p.status != "open":
            return no("hoy ya la compró y la vendió")
        text = (
            f"Compra {_n(float(p.qty * p.entry_price))} {self._currency} de {symbol} porque cumple {_many(r.score)} de subida. "
            f"La IA calcula que en una semana puede moverse un {_pct(r.move * 100)} hacia cualquier lado, así que venderá si baja a "
            f"{price_text(stop)}, un {_pct(far * 100)} menos. En ese caso perdería unos {_n(float(p.initial_risk))} {self._currency}."
        )
        if p.id not in state["holding"]:
            state["holding"].append(p.id)
            news.append(("buy", symbol, text))
            state["why"] = dict(list({**state.get("why", {}), str(p.id): text}.items())[-DIARY:])
        held[symbol] = p
        return "buy", text


