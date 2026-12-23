"""Motor de riesgo. Funciones puras: decide sobre datos ya reunidos y no conoce la base de datos.

Cualquier orden, simulada ahora o real en el futuro, tiene que pasar por `check_order`.
"""

from dataclasses import asdict, dataclass, field
from decimal import ROUND_DOWN, Decimal

D = Decimal
QTY_STEP = D("0.00000001")


@dataclass(frozen=True)
class Limits:
    risk_per_trade_pct: float
    max_open_positions: int
    max_total_exposure_pct: float
    max_asset_exposure_pct: float
    max_correlated_exposure_pct: float
    correlation_threshold: float
    daily_loss_limit_pct: float
    max_drawdown_pct: float


@dataclass(frozen=True)
class Held:
    symbol: str
    value: Decimal
    correlation: float | None = None  # con el activo de la orden; None = desconocida


@dataclass(frozen=True)
class State:
    equity: Decimal
    cash: Decimal
    day_start_equity: Decimal
    peak_equity: Decimal
    positions: list[Held] = field(default_factory=list)
    kill_switch: bool = False
    breaker_reason: str | None = None
    prices_reliable: bool = True
    trading: bool = True  # False en el modo «solo análisis»

    @property
    def daily_loss_pct(self) -> float:
        return float(max(D(0), (self.day_start_equity - self.equity) / self.day_start_equity * 100))

    @property
    def drawdown_pct(self) -> float:
        return float(max(D(0), (self.peak_equity - self.equity) / self.peak_equity * 100))

    @property
    def exposure(self) -> Decimal:
        return sum((p.value for p in self.positions), D(0))


@dataclass(frozen=True)
class Order:
    symbol: str
    qty: Decimal
    entry: Decimal
    stop: Decimal
    target: Decimal | None
    fee_pct: float
    slippage_bps: float = 0


@dataclass(frozen=True)
class Check:
    code: str
    label: str
    ok: bool
    detail: str

    def as_dict(self) -> dict:
        return asdict(self)


def loss_per_unit(entry: Decimal, stop: Decimal, fee_pct: float, slippage_bps: float = 0) -> Decimal:
    """Pérdida por unidad si salta el stop, con comisión de entrada y salida y deslizamiento de salida."""
    fee, slip = D(str(fee_pct)) / 100, D(str(slippage_bps)) / 10_000
    out = stop * (1 - slip)
    return (entry - out) + entry * fee + out * fee


def breakeven(entry: Decimal, fee_pct: float, slippage_bps: float = 0) -> Decimal:
    """Precio de venta desde el que se recuperan las dos comisiones y el deslizamiento de salida."""
    fee, slip = D(str(fee_pct)) / 100, D(str(slippage_bps)) / 10_000
    return entry * (1 + fee) / ((1 - slip) * (1 - fee))


def position_size(
    state: State, limits: Limits, symbol: str, entry: Decimal, stop: Decimal, fee_pct: float, slippage_bps: float = 0
) -> tuple[Decimal, str]:
    """Cantidad máxima permitida y qué límite la determina."""
    if stop >= entry or entry <= 0:
        return D(0), "El stop debe quedar por debajo de la entrada"
    pct = lambda v: state.equity * D(str(v)) / 100  # noqa: E731
    asset = sum((p.value for p in state.positions if p.symbol == symbol), D(0))
    correlated = sum((p.value for p in state.positions if _correlated(p, limits)), D(0))
    # Un 0,1 % de margen absorbe el movimiento del precio entre el cálculo y la ejecución.
    room = lambda v: v * D("0.999") / entry  # noqa: E731
    options = [
        (
            pct(limits.risk_per_trade_pct) * D("0.995") / loss_per_unit(entry, stop, fee_pct, slippage_bps),
            "riesgo por operación",
        ),
        (room(pct(limits.max_asset_exposure_pct) - asset), "exposición por activo"),
        (room(pct(limits.max_total_exposure_pct) - state.exposure), "exposición total"),
        (room(pct(limits.max_correlated_exposure_pct) - correlated), "exposición correlacionada"),
        (room(state.cash / (1 + D(str(fee_pct)) / 100)), "efectivo disponible"),
    ]
    qty, reason = min(options, key=lambda o: o[0])
    return max(D(0), qty).quantize(QTY_STEP, rounding=ROUND_DOWN), reason


def _correlated(p: Held, limits: Limits) -> bool:
    """Sin datos de correlación se asume que existe: es el supuesto prudente."""
    return p.correlation is None or p.correlation >= limits.correlation_threshold


def _pct(x) -> str:
    return f"{float(x):.2f}".replace(".", ",") + " %"


def check_order(state: State, limits: Limits, o: Order) -> list[Check]:
    checks: list[Check] = []

    def add(code: str, label: str, ok: bool, detail: str) -> None:
        checks.append(Check(code, label, bool(ok), detail))

    if not state.trading:
        add("mode", "Modo de trabajo", False, "Está en «Solo análisis»: no se admiten compras. Se cambia en Trading real")
    add("kill_switch", "Parada de emergencia", not state.kill_switch, "Activada" if state.kill_switch else "Inactiva")
    add("breaker", "Circuit breaker", not state.breaker_reason, state.breaker_reason or "Sin bloqueos")
    add(
        "prices",
        "Precios recientes",
        state.prices_reliable,
        "Todos los precios son recientes" if state.prices_reliable else "Falta el precio actual de alguna posición",
    )
    valid_stop = D(0) < o.stop < o.entry
    add(
        "stop",
        "Stop-loss",
        valid_stop,
        "Por debajo de la entrada" if valid_stop else "Obligatorio y por debajo del precio de entrada",
    )
    if o.target is not None:
        add(
            "target",
            "Take-profit",
            o.target > o.entry,
            "Por encima de la entrada" if o.target > o.entry else "Debe superar la entrada",
        )
    add("qty", "Cantidad", o.qty > 0, "Válida" if o.qty > 0 else "Debe ser mayor que cero")

    eq, notional = state.equity, o.qty * o.entry
    if eq <= 0:
        add("equity", "Capital", False, "La cuenta no tiene capital")
        return checks
    risk = o.qty * loss_per_unit(o.entry, o.stop, o.fee_pct, o.slippage_bps) / eq * 100 if valid_stop else D(0)
    add(
        "risk",
        "Riesgo de la operación",
        valid_stop and risk <= D(str(limits.risk_per_trade_pct)),
        f"{_pct(risk)} del capital, límite {_pct(limits.risk_per_trade_pct)}",
    )
    count = len(state.positions)
    add(
        "positions",
        "Posiciones abiertas",
        count < limits.max_open_positions,
        f"{count} de {limits.max_open_positions}",
    )
    dup = any(p.symbol == o.symbol for p in state.positions)
    add(
        "duplicate",
        "Posición duplicada",
        not dup,
        f"Ya hay una posición en {o.symbol}" if dup else "Sin posición previa en este activo",
    )
    asset = (notional + sum((p.value for p in state.positions if p.symbol == o.symbol), D(0))) / eq * 100
    add(
        "asset",
        "Exposición por activo",
        asset <= D(str(limits.max_asset_exposure_pct)),
        f"{_pct(asset)}, límite {_pct(limits.max_asset_exposure_pct)}",
    )
    total = (notional + state.exposure) / eq * 100
    add(
        "exposure",
        "Exposición total",
        total <= D(str(limits.max_total_exposure_pct)),
        f"{_pct(total)}, límite {_pct(limits.max_total_exposure_pct)}",
    )
    group = [p for p in state.positions if _correlated(p, limits)]
    corr = (notional + sum((p.value for p in group), D(0))) / eq * 100
    add(
        "correlation",
        "Exposición correlacionada",
        corr <= D(str(limits.max_correlated_exposure_pct)),
        f"{_pct(corr)}, límite {_pct(limits.max_correlated_exposure_pct)}"
        + (f" (con {', '.join(p.symbol for p in group)})" if group else ""),
    )
    need = notional * (1 + D(str(o.fee_pct)) / 100)
    add(
        "cash",
        "Efectivo",
        need <= state.cash,
        "Suficiente" if need <= state.cash else "No alcanza para la compra y su comisión",
    )
    add(
        "daily",
        "Pérdida diaria",
        state.daily_loss_pct < limits.daily_loss_limit_pct,
        f"{_pct(state.daily_loss_pct)}, límite {_pct(limits.daily_loss_limit_pct)}",
    )
    add(
        "drawdown",
        "Drawdown",
        state.drawdown_pct < limits.max_drawdown_pct,
        f"{_pct(state.drawdown_pct)}, límite {_pct(limits.max_drawdown_pct)}",
    )
    return checks


def breaker_for(state: State, limits: Limits) -> tuple[str, bool] | None:
    """(motivo, rearme_manual) si las pérdidas alcanzan un límite. El drawdown exige rearme manual."""
    if state.drawdown_pct >= limits.max_drawdown_pct:
        return f"Drawdown del {_pct(state.drawdown_pct)}: alcanza el máximo del {_pct(limits.max_drawdown_pct)}", True
    if state.daily_loss_pct >= limits.daily_loss_limit_pct:
        return (
            f"Pérdida diaria del {_pct(state.daily_loss_pct)}: alcanza el límite del {_pct(limits.daily_loss_limit_pct)}",
            False,
        )
    return None
