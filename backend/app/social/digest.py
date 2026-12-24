"""Conclusiones del día en lenguaje sencillo. Funciones puras: reciben hechos ya contados y devuelven frases.

Cada frase sale de una cifra. No predicen el precio: lo que se midió con el pasado está en docs/REDES-E-HISTORIA.md.
"""

import itertools

from app.analysis.trend import _n

MIN_POSTS = 30  # con menos comentarios válidos no se saca un balance
MIN_STORIES = 5
LEAN = 0.10  # diferencia entre optimistas y pesimistas para decir que un lado predomina
FLAT = 1.0  # % de movimiento diario de Bitcoin por debajo del cual se dice que apenas se movió
MIN_USUAL = 5  # días anteriores para comparar con lo habitual
MIN_TRACK = 30


def side(balance: float | None, lean: float = LEAN) -> int | None:
    return None if balance is None else 1 if balance > lean else -1 if balance < -lean else 0


def _move(x: float) -> str:
    return "apenas se movió" if abs(x) < FLAT else f"{'subió' if x > 0 else 'bajó'} un {_n(abs(x), 1)} %"


def _share(n: int, total: int) -> str:
    return f"{round(100 * n / total)} %"


def _when(seconds: float) -> str:
    days = seconds / 86400
    return f"en {max(1, round(seconds / 3600))} h" if days < 2 else f"en {round(days)} días"


def conclude(f: dict, usual: list[dict]) -> list[dict]:
    """`f` son los hechos del día y `usual` los de los días anteriores, del más reciente al más antiguo."""
    out: list[dict] = []

    def say(kind: str, title: str, text: str) -> None:
        out.append({"kind": kind, "title": title, "text": text})

    s, n, btc, fear = f["social"], f["news"], f["btc_pct"], f["fear"]
    total, mood = s["posts"], side(s["balance"])
    if total:
        text = f"Comentarios válidos: {total}. Descartados por ser publicidad, repetidos o de cuentas que publican sin parar: {s['discarded']}."
        before = [u["social"]["posts"] for u in usual if u["social"]["posts"] and u["complete"]]
        if f["complete"] and len(before) >= MIN_USUAL:
            ratio = total / (sum(before) / len(before))
            text += " Se habla bastante más de lo habitual." if ratio >= 1.5 else " Se habla bastante menos de lo habitual." if ratio <= 0.67 else " Es una cantidad normal."
        if s["assets"]:
            text += " Lo más nombrado: " + ", ".join(f"{a['asset']} ({_share(a['posts'], total)})" for a in s["assets"][:3]) + "."
        say("talk", "De qué se habla", text)
    if mood is None:
        say("mood", "Ánimo de la gente", f"Hay pocos comentarios para sacar una conclusión: hacen falta {MIN_POSTS} y hay {total}.")
    else:
        head = {1: "Predomina el optimismo", 0: "Las opiniones están repartidas", -1: "Predomina el pesimismo"}[mood]
        say("mood", "Ánimo de la gente", f"{head}: {_share(s['positive'], total)} optimistas, {_share(s['negative'], total)} pesimistas y el resto sin opinión clara.")
        if btc is not None:
            moved = 0 if abs(btc) < FLAT else 1 if btc > 0 else -1
            text = f"Bitcoin {_move(btc)}."
            if moved and mood:
                text += (
                    " Los comentarios van en el mismo sentido que el precio."
                    if moved == mood
                    else " Los comentarios van en sentido contrario al precio. Eso no indica cuál de los dos tiene razón."
                )
            say("price", "Comentarios y precio", text)
    feel = side(n["balance"], 0.15)
    if feel is not None:
        text = {1: "Predominan las noticias positivas", 0: "Las noticias están equilibradas", -1: "Predominan las noticias negativas"}[feel]
        text += f" (positivas: {n['positive']}, negativas: {n['negative']})."
        if mood is not None and mood * feel < 0:
            text += " La gente y la prensa no coinciden."
        say("news", "Lo que dice la prensa", text + " La prensa suele contar lo que el precio ya ha hecho, no lo que hará.")
    if n["events"]:
        say("events", "Sucesos que pueden mover el precio", " · ".join(f"{e['kind']}: «{e['title']}»" for e in n["events"][:3]))
    if fear:
        text = f"El índice marca {fear['value']} de 100: {fear['name'].lower()}."
        old = next((u["fear"]["value"] for u in usual if u["fear"]), None)
        if old is not None and abs(fear["value"] - old) >= 5:
            text += f" {'Sube' if fear['value'] > old else 'Baja'} desde {old}."
        say("fear", "Miedo y codicia", text + " Fuente: alternative.me.")
    if f.get("growing"):
        names = {"asset": "{}", "word": "«{}»"}
        text = ", ".join(f"{names[g['kind']].format(g['name'])} ({_n(g['times'], 1)} veces más de lo normal)" for g in f["growing"][:4])
        say("growing", "Empieza a comentarse", f"{text}. Que se hable más no dice hacia dónde irá el precio.")
    if f.get("agenda"):
        soon = [f"{e['title']} ({_when(e['at'] - f['until'])}{'' if e['sure'] else ', fecha sin confirmar'})" for e in f["agenda"][:3]]
        say("agenda", "Qué viene", " · ".join(soon) + ".")
    if s["campaigns"]:
        names = ", ".join(s["campaigns"][:3])
        say("campaign", "Posible campaña", f"Muchos mensajes casi iguales sobre {names}. Puede ser un intento de inflar su precio: desconfía de quien te anime a comprarla.")
    return out


def track(days: list[dict], flat: float = FLAT) -> dict:
    """¿Acertó el ánimo de un periodo el sentido de Bitcoin en el siguiente? `days` va del más antiguo al más reciente."""
    hits = total = 0
    for a, b in itertools.pairwise(days):
        mood, move = side(a["social"]["balance"]), b["btc_pct"]
        if a["next"] != b["day"] or not a["complete"] or not mood or move is None or abs(move) < flat:
            continue
        total += 1
        hits += (move > 0) == (mood > 0)
    return {"days": total, "hits": hits, "enough": total >= MIN_TRACK, "needed": MIN_TRACK}
