"""Mide el bot con el histórico diario de Binance y guarda el resultado que muestra la aplicación.

Uso, desde backend: python tools/measure_bot.py [carpeta para guardar las velas]
Entra en la apertura del día siguiente, con comisión, spread y deslizamiento. Si el precio toca el stop, vende ahí o
en la apertura si abre por debajo. El tope diario solo frena compras, igual que en la aplicación.
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.analysis.indicators import frame
from app.bot import rules
from app.strategies.base import Table

DAY, BUDGET, FEE, SIDE, DAILY_LOSS = 86400, 200.0, 0.8, 7.5e-4, 2.0
URL = "https://data-api.binance.vision/api/v3/klines?symbol={}USDT&interval=1d&startTime={}&limit=1000"
OUT = Path(__file__).parents[1] / "app" / "bot" / "evidence.json"


def candles(base: str, folder: Path | None) -> pd.DataFrame:
    cached = folder / f"{base}_1d.npy" if folder else None
    if cached and cached.exists():
        return frame(np.load(cached).tolist())
    rows, start = [], int(time.time() - 10 * 365.25 * DAY) // DAY * DAY
    while start < time.time():
        with urllib.request.urlopen(URL.format(base, start * 1000), timeout=30) as r:  # noqa: S310
            page = [[x[0] // 1000, *map(float, x[1:6])] for x in json.load(r)]
        if not page:
            break
        rows += page
        start = page[-1][0] + DAY
    rows = [r for r in rows if r[0] + DAY <= time.time()]
    if cached:
        np.save(cached, np.array(rows))
    return frame(rows)


def prepare(df: pd.DataFrame) -> dict[int, tuple]:
    t = Table(df)
    c = t.close
    cols = (df["open"], df["low"], c, rules.conditions(t).sum(axis=1), rules.forecast(c, every=30), c / c.shift(rules.MOMENTUM) - 1)
    return dict(zip(df["time"].tolist(), zip(*(np.asarray(x, dtype=float).tolist() for x in cols), strict=True), strict=True))


def simulate(data: dict[str, dict], start: int, end: int, budget: float = BUDGET) -> tuple[pd.Series, list[float]]:
    fee, cash, held, results, curve = FEE / 100, BUDGET, {}, [], {}
    last, prev, paused = {}, None, False

    def equity() -> float:
        return cash + sum(q * last[a] for a, (q, *_) in held.items())

    def sell(a: str, price: float) -> None:
        nonlocal cash
        q, entry, _ = held.pop(a)
        cash += q * price * (1 - SIDE) * (1 - fee)
        results.append(q * (price * (1 - SIDE) * (1 - fee) - entry * (1 + fee)))

    for t in sorted({t for d in data.values() for t in d if start <= t < end}):
        now = {a: d[t] for a, d in data.items() if t in d}
        seen = {a: d[prev] for a, d in data.items() if prev in d and a in now} if prev else {}
        for a in [a for a in held if a in seen and seen[a][3] <= rules.LEAVE]:
            sell(a, now[a][0])
        for a in [a for a in held if a in seen]:
            q, entry, stop = held[a]
            if part := rules.excess(q * seen[a][2], curve[prev]):
                held[a] = (q * part, entry, stop)
                sell(a, now[a][0])
                held[a] = (q * (1 - part), entry, stop)
        if not paused and rules.LEADER in seen and seen[rules.LEADER][3] >= rules.LEADER_MIN:
            for a in sorted((a for a in seen if a not in held and seen[a][3] >= rules.ENTER), key=lambda a: (-seen[a][3], -seen[a][5])):
                far = rules.stop_distance(seen[a][4])
                if len(held) >= rules.MAX_POSITIONS or np.isnan(far):
                    continue
                total = equity()
                value, _ = rules.order_value(total, budget, total - cash, far, FEE)
                if value:
                    entry = now[a][0] * (1 + SIDE)
                    held[a], last[a] = (value / entry, entry, entry * (1 - far)), now[a][0]
                    cash -= value * (1 + fee)
        for a in [a for a in held if a in now]:
            if now[a][1] <= held[a][2]:
                sell(a, min(now[a][0], held[a][2]))
            else:
                last[a] = now[a][2]
        before = curve.get(prev, BUDGET)
        curve[t] = equity()
        paused = curve[t] <= before * (1 - DAILY_LOSS / 100)
        prev = t
    return pd.Series(curve), results


def summary(name: str, data: dict[str, dict], start: int, end: int) -> dict:
    curve, results = simulate(data, start, end)
    path = np.concatenate([[BUDGET], curve.to_numpy()])
    daily = np.diff(path) / path[:-1]
    coins = [d[max(t for t in d if t < end)][2] / d[min(t for t in d if t >= start)][0] - 1 for d in data.values()]
    months = len(curve) / 30.44
    return {
        "name": name, "from": int(curve.index[0]), "to": int(curve.index[-1]) + DAY, "budget": BUDGET, "final": round(float(path[-1]), 2),
        "return_pct": round(float(path[-1] / BUDGET - 1) * 100, 1), "annual_pct": round(float((path[-1] / BUDGET) ** (365.25 / len(curve)) - 1) * 100, 1),
        "drawdown_pct": round(float((1 - path / np.maximum.accumulate(path)).max()) * 100, 1), "worst_day_pct": round(float(daily.min()) * 100, 1),
        "per_day": round(float(path[-1] - BUDGET) / len(curve), 3), "trades": len(results), "trades_month": round(len(results) / months, 1),
        "win_rate": round(float(np.mean([r > 0 for r in results])) * 100) if results else None,
        "coins_pct": round(float(np.mean(coins)) * 100), "coins": len(coins),
    }  # fmt: skip


def luck(curve: pd.Series, block: int = 30, times: int = 5000) -> dict:
    """Rehace el periodo barajando sus meses (bootstrap por bloques) para ver cuánto pudo influir la suerte."""
    path = np.concatenate([[BUDGET], curve.to_numpy()])
    r, rng = np.diff(np.log(path)), np.random.default_rng(7)
    starts = rng.integers(0, len(r), (times, len(r) // block + 1))
    picked = (starts[:, :, None] + np.arange(block)).reshape(times, -1)[:, : len(r)] % len(r)
    end = np.exp(r[picked].sum(axis=1))
    low, mid, high = np.percentile(end, [5, 50, 95])
    return {"low": round(BUDGET * float(low)), "mid": round(BUDGET * float(mid)), "high": round(BUDGET * float(high)), "lose_pct": round(float((end < 1).mean()) * 100)}


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    raw = {b: candles(b, folder) for b in rules.BASES}
    data = {b: prepare(df) for b, df in raw.items()}
    end = min(int(df["time"].iloc[-1]) for df in raw.values()) + DAY
    year = end - 365 * DAY
    at = lambda d: int(pd.Timestamp(d, tz="UTC").timestamp())  # noqa: E731
    out = {
        "fee_pct": FEE, "daily_loss_pct": DAILY_LOSS, "bases": list(rules.BASES),
        "periods": [summary("Último año", data, year, end), summary("De 2022 a 2025", data, at("2022-01-01"), year)],
    }  # fmt: skip
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    for name, start, stop in (("último año", year, end), ("2022 a 2025", at("2022-01-01"), year)):
        print("Suerte,", name, luck(simulate(data, start, stop)[0]))
    # Riesgo fijo del 2 %, para comparar con el que baja al ganar.
    print("Riesgo fijo:", [round(float(simulate(data, s, e, 1e12)[0].iloc[-1]), 2) for s, e in ((year, end), (at("2022-01-01"), year))])
    # No se muestra en la aplicación: casi toda la ganancia sale de unas pocas compras de 2020 y 2021.
    print("Desde 2019:", summary("2019", data, at("2019-01-01"), year))
    gains = sorted(simulate(data, at("2019-01-01"), year)[1], reverse=True)
    print("Las tres mejores operaciones suman", round(sum(gains[:3])), "de", round(sum(gains)))
