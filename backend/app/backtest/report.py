"""Informe autónomo en HTML: se abre sin conexión y se imprime o se guarda como PDF desde el navegador."""

from datetime import UTC, datetime
from html import escape

from app.db.models import Backtest

METHOD = {
    "fixed": "Parámetros fijos en todo el periodo",
    "oos": "Fuera de muestra: 70 % para elegir, 30 % para probar",
    "walk_forward": "Walk-forward en 6 tramos",
}
_CSS = """body{font:14px/1.5 system-ui,sans-serif;color:#17202c;max-width:60rem;margin:2rem auto;padding:0 1rem}
h1{font-size:1.5rem}h2{font-size:1.15rem;margin-top:2.5rem;border-top:1px solid #ccd5e0;padding-top:1rem}
table{border-collapse:collapse;width:100%;margin:1rem 0}td,th{border-bottom:1px solid #dde4ec;padding:.35rem .6rem;text-align:right}
td:first-child,th:first-child{text-align:left}.v{background:#eef3f9;padding:.7rem 1rem}svg{width:100%;height:auto}
.wrap{overflow-x:auto}small{color:#56657a}section{break-inside:avoid}"""


def _n(v: float | None, suffix: str = "", digits: int = 2) -> str:
    if v is None:
        return "–"
    return f"{v:,.{digits}f}".replace(",", "·").replace(".", ",").replace("·", ".") + suffix


def _day(t: int) -> str:
    return datetime.fromtimestamp(t, UTC).strftime("%d/%m/%Y")


def _svg(curve: list[list[float]]) -> str:
    values = [v for p in curve for v in p[1:]]
    lo, hi, t0, t1 = min(values), max(values), curve[0][0], curve[-1][0]
    x = lambda t: 5 + 790 * (t - t0) / ((t1 - t0) or 1)  # noqa: E731
    y = lambda v: 195 - 190 * (v - lo) / ((hi - lo) or 1)  # noqa: E731
    line = lambda k: " ".join(f"{x(p[0]):.1f},{y(p[k]):.1f}" for p in curve)  # noqa: E731
    return (
        '<svg viewBox="0 0 800 200" role="img" aria-label="Curva de capital">'
        f'<polyline points="{line(2)}" fill="none" stroke="#8492a6" stroke-width="1.5" stroke-dasharray="5 4"/>'
        f'<polyline points="{line(1)}" fill="none" stroke="#1f5fb8" stroke-width="2"/></svg>'
        f"<small>Línea continua: estrategia. Discontinua: comprar y mantener con la misma exposición máxima. "
        f"Escala de {_n(lo)} a {_n(hi)}.</small>"
    )


def _rows(items: list[tuple[str, str, str]]) -> str:
    return "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in items)


def _strategy(r: dict) -> str:
    m, h, v = r["metrics"], r["benchmark"], r["verdict"]
    shared = [
        ("Rentabilidad total", "total_return", " %"), ("Rentabilidad anualizada", "annual_return", " %"), ("Drawdown máximo", "max_drawdown", " %"),
        ("Sharpe", "sharpe", ""), ("Sortino", "sortino", ""),
    ]  # fmt: skip
    own = [
        ("Operaciones", "trades", ""), ("Tasa de acierto", "win_rate", " %"), ("Profit factor", "profit_factor", ""), ("Esperanza por operación", "expectancy", ""),
        ("Esperanza (R)", "expectancy_r", ""), ("Ganancia media", "avg_win", ""), ("Pérdida media", "avg_loss", ""), ("Comisiones", "fees", ""),
        ("Spread y deslizamiento", "slippage", ""), ("Resultado antes de costes", "gross_pnl", ""), ("Tiempo en mercado", "time_in_market", " %"),
    ]  # fmt: skip
    table = _rows(
        [(n, _n(m[k], s), _n(h[k], s)) for n, k, s in shared]
        + [(n, _n(m[k], s, 0 if k == "trades" else 2), "") for n, k, s in own]
    )
    folds = "".join(
        f"<tr><td>{_day(f['from'])} a {_day(f['to'])}</td><td>{_n(f['train_sharpe'])}</td><td>{_n(f['sharpe'])}</td><td>{_n(f['return'], ' %')}</td>"
        f"<td>{f['trades']}</td><td>{escape(_params(f['params']))}</td></tr>"
        for f in r["folds"]
    )
    if folds:
        folds = f'<div class="wrap"><table><tr><th>Tramo de prueba</th><th>Sharpe al elegir</th><th>Sharpe al probar</th><th>Resultado</th><th>Operaciones</th><th>Parámetros</th></tr>{folds}</table></div>'
    interval = (
        f" Media {_n(v['mean_r'])} R, intervalo de {_n(v['low'])} a {_n(v['high'])} R con {v['trials']} pruebas en este mercado."
        if v["low"] is not None
        else ""
    )
    return (
        f"<section><h2>{escape(r['name'])}</h2><p class=v><strong>{escape(v['title'])}.</strong> {escape(v['text'])}{interval}</p>"
        f"{_svg(r['curve'])}<table><tr><th></th><th>Estrategia</th><th>Comprar y mantener</th></tr>{table}</table>{folds}"
        f"<small>Parámetros finales: {escape(_params(r['params']))}</small></section>"
    )


def _params(p: dict) -> str:
    return ", ".join(f"{k}={v:g}" for k, v in p.items())


def render(row: Backtest) -> str:
    d, q = row.result["data"], row.request
    warning = (
        "<p class=v><strong>Datos simulados.</strong> No corresponden a ningún mercado real.</p>"
        if d["simulated"]
        else ""
    )
    c = q["costs"]
    return (
        f'<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>DARTAN TRADE, prueba {row.id}</title>'
        f"<style>{_CSS}</style><h1>DARTAN TRADE: prueba {row.id}</h1>{warning}"
        f"<p>{escape(d['market'])} en {row.timeframe}, datos de {escape(d['provider'])}, del {_day(d['from'])} al {_day(d['to'])}, {d['candles']} velas y {d['missing']} ausentes. "
        f"{METHOD[row.method]}. Capital inicial {_n(q['capital'])}. Por ejecución: comisión {_n(c['fee_pct'])} %, deslizamiento {_n(c['slippage_bps'], digits=1)} pb y la mitad de un spread de {_n(c['spread_bps'], digits=1)} pb. "
        f"Riesgo por operación {_n(q['limits']['risk_per_trade_pct'])} % y exposición máxima {_n(d['exposure_pct'])} %.</p>"
        f"{''.join(_strategy(r) for r in row.result['strategies'].values())}"
        "<p><small>Los resultados históricos no garantizan resultados futuros. No es asesoramiento financiero.</small></p></html>"
    )
