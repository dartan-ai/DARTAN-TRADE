"""Velas fuera de lo normal: Isolation Forest, con la causa medida variable a variable."""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from app.ml.features import returns

WINDOW = 200
RATE = 0.005
CAUSES = {"move": "Movimiento", "range": "Amplitud de la vela", "volume": "Volumen"}


def scores(df: pd.DataFrame) -> pd.DataFrame:
    """Desviaciones robustas respecto a las 200 velas ANTERIORES: la vela analizada no se incluye."""
    raw = pd.DataFrame(
        {
            "move": returns(df).abs(),
            "range": np.log((df["high"] / df["low"]).clip(lower=1 + 1e-9)),
            "volume": np.log(df["volume"].clip(lower=1e-9)),
        }
    )
    middle = raw.rolling(WINDOW).median().shift()
    spread = (raw - middle).abs().rolling(WINDOW).median().shift() * 1.4826
    return ((raw - middle) / spread.where(spread > 0)).replace([np.inf, -np.inf], np.nan).clip(-50, 50)


def study(df: pd.DataFrame, horizon: int, latest: int = 12) -> dict:
    z = scores(df)
    known = np.flatnonzero(~z.isna().any(axis=1))
    half = len(known) // 2
    if half < 300:
        return {"available": False, "reason": "No hay velas suficientes para saber qué es normal."}
    # Quedarse muy por debajo de lo normal no es una alarma: solo cuentan las desviaciones hacia arriba.
    x = np.log1p(z.to_numpy()[known].clip(0))
    forest = IsolationForest(n_estimators=200, max_samples=min(1024, half), random_state=7).fit(x[:half])
    level = -forest.score_samples(x)
    limit = float(np.quantile(level[:half], 1 - RATE))
    strange = (level > limit) & (z.to_numpy()[known].max(axis=1) >= 3)
    close = df["close"].to_numpy(dtype=float)
    ahead = np.full(len(close), np.nan)
    ahead[:-horizon] = np.abs(np.log(close[horizon:] / close[:-horizon]))
    second = np.arange(half, len(known))
    after, usual = ahead[known[second[strange[second]]]], ahead[known[second]]
    after = after[~np.isnan(after)]
    rows = []
    for i in np.flatnonzero(strange)[::-1][:latest]:
        k = known[i]
        causes = sorted(((float(z[c].iloc[k]), n) for c, n in CAUSES.items()), reverse=True)
        rows.append(
            {
                "time": int(df["time"].iloc[k]), "change_pct": float((close[k] / close[k - 1] - 1) * 100),
                "causes": [{"name": n, "z": v} for v, n in causes if v >= 3],
            }
        )  # fmt: skip
    now = {n: float(z[c].iloc[-1]) for c, n in CAUSES.items() if not np.isnan(z[c].iloc[-1])}
    return {
        "available": True, "now": bool(strange[-1]) and known[-1] == len(df) - 1, "readings": now, "latest": rows,
        "expected_rate": RATE * 100, "measured_rate": float(strange[second].mean() * 100), "count": int(strange[second].sum()),
        "move_after": float(np.median(after) * 100) if len(after) >= 20 else None, "usual_move": float(np.nanmedian(usual) * 100),
    }  # fmt: skip
