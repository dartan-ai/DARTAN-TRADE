from collections import defaultdict
from decimal import Decimal

from app.db.models import PaperPosition
from app.strategies.library import STRATEGIES


def _ratio(a: Decimal, b: Decimal) -> float | None:
    return float(a / b) if b else None


def trade_stats(trades: list[PaperPosition]) -> dict:
    """Estadísticas de operaciones cerradas. Los valores no calculables son None, nunca cero."""
    pnl = [t.realized_pnl or Decimal(0) for t in trades]
    wins, losses = [p for p in pnl if p > 0], [p for p in pnl if p < 0]
    n, zero = len(trades), Decimal(0)

    def grouped(key) -> list[dict]:
        groups: dict[str, list[Decimal]] = defaultdict(list)
        for t in trades:
            groups[key(t)].append(t.realized_pnl or zero)
        return [
            {"key": k, "trades": len(v), "pnl": float(sum(v)), "win_rate": sum(p > 0 for p in v) / len(v) * 100}
            for k, v in sorted(groups.items())
        ]

    fees = sum(((t.entry_fee or zero) + (t.exit_fee or zero) for t in trades), zero)
    slip = sum(
        (
            ((t.entry_price - t.entry_reference) + ((t.exit_reference or zero) - (t.exit_price or zero))) * t.qty
            for t in trades
        ),
        zero,
    )
    return {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "net_pnl": float(sum(pnl, zero)),
        "win_rate": len(wins) / n * 100 if n else None,
        "profit_factor": _ratio(sum(wins, zero), -sum(losses, zero)),
        "expectancy": float(sum(pnl, zero) / n) if n else None,
        "avg_win": float(sum(wins, zero) / len(wins)) if wins else None,
        "avg_loss": float(sum(losses, zero) / len(losses)) if losses else None,
        "fees": float(fees),
        "execution_cost": float(slip),
        "by_symbol": grouped(lambda t: t.symbol),
        "by_strategy": grouped(lambda t: STRATEGIES[t.strategy].name if t.strategy in STRATEGIES else "Bot automático" if t.strategy == "bot" else "Manual"),
        "by_reason": grouped(lambda t: t.exit_reason or "manual"),
        "by_day": grouped(lambda t: t.closed_at.strftime("%Y-%m-%d")),
        "by_week": grouped(lambda t: t.closed_at.strftime("%G-S%V")),
        "by_month": grouped(lambda t: t.closed_at.strftime("%Y-%m")),
    }


def max_drawdown(equity: list[float]) -> float | None:
    if not equity:
        return None
    peak, worst = equity[0], 0.0
    for e in equity:
        peak = max(peak, e)
        worst = max(worst, (peak - e) / peak * 100 if peak > 0 else 0)
    return worst
