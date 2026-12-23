"""Informe en lenguaje llano a partir de los resultados. Cada frase sale de un número medido."""

from datetime import UTC, datetime
from html import escape

from app.analysis.trend import _n, price_text
from app.db.models import Analysis

HOURS = {"15m": "24 horas", "1h": "24 horas", "4h": "24 horas", "1d": "7 días"}


def _pct(x: float, d: int = 1) -> str:
    return f"{_n(x, d)} %"


def _names(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " y " + items[-1]


def write(result: dict) -> list[dict]:
    """Apartados del informe: título, conclusión y detalle."""
    span, out = result["span"], []

    def add(key: str, title: str, text: str) -> None:
        out.append({"key": key, "title": title, "text": text})

    v = result["volatility"]
    if v["available"]:
        g = v["range"]
        text = (
            f"En las próximas {span}, el precio debería quedar entre {price_text(g['low'])} y {price_text(g['high'])} ocho de cada diez veces. "
            f"En el periodo de prueba, este tipo de rango contuvo el precio el {_pct(g['measured'])} de las veces."
        )
        text += (
            f" El modelo reduce el error un {_pct(v['relative'])} frente a suponer que la volatilidad sigue como antes."
            if v["publish"]
            else " El modelo no mejora con claridad una estimación sencilla, así que se usa la sencilla."
        )
        add("volatility", "Cuánto puede moverse", text)
    r = result["regimes"]
    if r["available"]:
        c = r["current"]
        mine = next(g for g in r["groups"] if g["id"] == c["id"])
        text = f"El mercado está en el régimen «{c['name']}» desde hace {c['age']} {'vela' if c['age'] == 1 else 'velas'}. Este régimen ocupa el {_pct(mine['share'])} del periodo de prueba."
        if mine["move"] is not None:
            text += f" Tras velas así, el movimiento típico en {span} fue del {_pct(mine['move'], 2)}, frente al {_pct(r['usual_move'], 2)} habitual."
        add("regimes", "Régimen de mercado", text)
    d = result["direction"]
    if d["available"]:
        name = next(m["name"] for m in d["models"] if m["key"] == d["best"])
        if d["prediction"]:
            p = d["prediction"]
            text = f"{name} mejora la referencia en las pruebas y da un {_pct(p['probability_up'])} de probabilidad de que el precio esté más alto dentro de {span}."
            if p["similar"]:
                text += f" Cuando dio probabilidades parecidas, subió el {_pct(p['similar']['observed'])} de las veces."
            text += " La mejora es estadística: no incluye comisiones ni garantiza ganancias."
        elif d["publish"]:
            text = f"{name} mejora la referencia en las pruebas, pero falta algún dato de la última vela para dar una predicción."
        else:
            text = (
                f"No se publica ninguna predicción. Ninguno de los {len(d['models'])} modelos supera con claridad a repetir la frecuencia histórica de subidas "
                f"({_pct(d['reference']['up_share'])} en la prueba). Con estos datos, la dirección no se puede anticipar."
            )
        add("direction", "Hacia dónde", text)
    s = result["signals"]
    if s["available"]:
        text = f"Las estrategias ganaron en el {_pct(s['win_rate'])} de {s['tested']} operaciones de prueba, después de costes. "
        text += (
            f"El clasificador distingue las mejores: el tercio con más probabilidad dio {_n(s['top_r'])} R de media y el resto {_n(s['rest_r'])} R."
            if s["publish"]
            else "El clasificador no distingue con claridad cuáles acabarán en ganancia, así que no se puntúan las señales."
        )
        if s["publish"] and s["top_r"] <= 0:
            text += " Aun así, incluso las mejores pierden de media."
        add("signals", "Calidad de las señales", text)
    a = result["anomalies"]
    if a["available"]:
        text = "La última vela es anómala. " if a["now"] else "La última vela entra en lo normal. "
        text += f"Se marcó el {_pct(a['measured_rate'], 2)} de las velas de prueba."
        if a["move_after"] is not None:
            text += f" Después de una anomalía, el movimiento típico en {span} fue del {_pct(a['move_after'], 2)}, frente al {_pct(a['usual_move'], 2)} habitual."
        add("anomalies", "Anomalías", text)
    found = [p for p in result["patterns"]["rows"] if p["level"] in ("higher", "lower")]
    enough = [p for p in result["patterns"]["rows"] if p["level"] != "insufficient"]
    if found:
        text = f"{_names([p['name'] for p in found])}: el rendimiento posterior se aparta del habitual con margen suficiente. Es una descripción del pasado, sin costes."
    elif enough:
        text = f"Ninguno de los {len(enough)} patrones con datos suficientes cambia de forma medible lo que hace el precio después."
    else:
        text = "Ningún patrón aparece lo suficiente para sacar conclusiones."
    add("patterns", "Patrones de velas", text)
    return out


_CSS = """body{font:15px/1.6 system-ui,sans-serif;color:#17202c;max-width:46rem;margin:2rem auto;padding:0 1rem}
h1{font-size:1.5rem}h2{font-size:1.1rem;margin-top:1.8rem}table{border-collapse:collapse;width:100%;margin:1rem 0}
td,th{border-bottom:1px solid #dde4ec;padding:.35rem .6rem;text-align:right}td:first-child,th:first-child{text-align:left}.n{color:#56657a;font-size:.9rem}"""
LEVELS = {"better": "Mejora", "worse": "Empeora", "inconclusive": "Sin mejora clara", "insufficient": "Datos insuficientes"}


def render(row: Analysis) -> str:
    """Documento autónomo: se abre sin conexión y se guarda como PDF desde el navegador."""
    r, d = row.result, row.result["data"]
    when = lambda t: datetime.fromtimestamp(t, UTC).strftime("%d/%m/%Y %H:%M UTC")  # noqa: E731
    parts = [f"<h2>{escape(s['title'])}</h2><p>{escape(s['text'])}</p>" for s in r["report"]]
    models = "".join(
        f"<tr><td>{escape(m['name'])}</td><td>{_n(m['log_loss'], 4)}</td><td>{_n(m['auc'], 3) if m['auc'] is not None else '–'}</td><td>{LEVELS[m['level']]}</td></tr>"
        for m in r["direction"]["models"]
    )
    if models:
        ref = _n(r["direction"]["reference"]["log_loss"], 4)
        parts.append(
            "<h2>Modelos de dirección</h2><table><tr><th>Modelo</th><th>Error (log loss)</th><th>AUC</th><th>Frente a la referencia</th></tr>"
            f"<tr><td>Referencia</td><td>{ref}</td><td>0,500</td><td></td></tr>{models}</table>"
        )
    limits = "".join(f"<li>{escape(t)}</li>" for t in r["limits"])
    kind = "<p><strong>DATOS SIMULADOS.</strong> No corresponden a ningún mercado real.</p>" if d["simulated"] else ""
    return (
        f"<!doctype html><html lang=es><meta charset=utf-8><title>DARTAN TRADE: {escape(row.symbol)}</title><style>{_CSS}</style>"
        f"<h1>{escape(row.symbol)} en {escape(row.timeframe)}</h1><p class=n>{d['candles']} velas de {escape(d['market'])} ({escape(d['provider'])}), "
        f"del {when(d['from'])} al {when(d['to'])}. Las conclusiones valen hasta el {when(r['valid_until'])}.</p>{kind}{''.join(parts)}"
        f"<h2>Método y límites</h2><ul>{limits}</ul></html>"
    )
