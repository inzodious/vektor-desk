import json
import sys
import time
from pathlib import Path

import household as h
import numpy as np

# ---- What varies: his choices first, then the world ----

CHOICES = {
    "spend_level": (2000.0, 4600.0),
    "move_rate": (0.05, 0.50),
    "move_raise": (0.05, 0.16),
    "double_month": (6.0, 78.0),
    "double": (0.0, 1.0),
    "save_share": (0.0, 1.0),
    "k401_pct": (0.03, 0.204),
    "big_sell": (0.0, 1.0),
    "sweep": (0.0, 1.0),
    "rent": (900.0, 1800.0),
    "tech_share": (0.0, 0.4),
}
WORLD = {"real_ret": (0.0, 0.08), "infl": (0.015, 0.05), "layoff": (0.02, 0.14), "out_median": (2.0, 7.0), "apr": (0.18, 0.29)}
DIMS = CHOICES | WORLD
KEYS = ["p35", "p36", "p37", "p40", "med_hit", "at35_p10", "at35_p50", "at35_p90", "net35_p50", "carry_mean", "interest_mean", "sold_share", "dd_p90"]


def draw(n, seed=7):
    from scipy.stats import qmc

    return qmc.scale(qmc.Sobol(len(DIMS), seed=seed).random(n), [a for a, _ in DIMS.values()], [b for _, b in DIMS.values()])


def one(row, paths):
    x = dict(zip(DIMS, row, strict=True))
    split = np.array([0.8 * (1 - x["tech_share"]), 0.0, x["tech_share"], 0.1 * (1 - x["tech_share"]), 0.1 * (1 - x["tech_share"]), 0.0, 0.0, 0.0])
    out, _ = h.run(
        paths,
        split=split / split.sum(),
        policy=2 if x["sweep"] > 0.5 else 1,
        jump_month=round(x["double_month"]) if x["double"] > 0.5 else -1,
        move_floor=0.0,
        **{
            k: x[k]
            for k in ("spend_level", "move_rate", "move_raise", "save_share", "k401_pct", "big_sell", "rent", "real_ret", "infl", "layoff", "out_median", "apr")
        },
    )

    def c(name):
        return out[:, h.COL[name]]

    hit = c("hit")
    return [
        (hit <= 78).mean(),
        (hit <= 90).mean(),
        (hit <= 102).mean(),
        (hit <= 138).mean(),
        np.median(hit),
        *np.percentile(c("at35"), (10, 50, 90)),
        np.median(c("net35")),
        c("carry_months").mean(),
        c("interest").mean(),
        (c("forced_sale") > 0).mean(),
        np.percentile(c("worst_dd"), 90),
    ]


def importance(x, y, bins=24):
    var, out = y.var(), {}
    for i, k in enumerate(DIMS):
        edges = np.quantile(x[:, i], np.linspace(0, 1, bins + 1))
        at = np.clip(np.searchsorted(edges, x[:, i], side="right") - 1, 0, bins - 1)
        means = np.array([y[at == b].mean() for b in range(bins)])
        out[k] = {
            "share": round(float(((means - y.mean()) ** 2).mean() / var), 4),
            "low": round(float(means[0]), 4),
            "high": round(float(means[-1]), 4),
            "curve": [[round(float(edges[b] + edges[b + 1]) / 2, 4), round(float(means[b]), 4)] for b in range(0, bins, 3)],
        }
    return out


def summary(x, y):
    p35, hit = y[:, 0], y[:, 4]
    named = {n: i for i, n in enumerate(DIMS)}
    real = np.abs(x[:, named["real_ret"]] - 0.035) < 0.012

    def pick(m):
        if not m.any():
            return {"n": 0}
        return {"n": int(m.sum()), "p35": round(float(p35[m].mean()), 4), "median_age": round(float(28 + (6.5 + np.median(hit[m])) / 12), 2)}

    s, d, r = x[:, named["spend_level"]], x[:, named["double"]] > 0.5, x[:, named["move_rate"]]
    cells = {}
    for lo, hi in ((2000, 2600), (2600, 3400), (3400, 4600)):
        for doubles in (False, True):
            for moves in (False, True):
                name = f"spending {lo} to {hi}, {'doubles' if doubles else 'no doubling'}, {'moves often' if moves else 'moves rarely'}"
                cells[name] = pick(real & (s >= lo) & (s < hi) & (d == doubles) & ((r > 0.3) == moves))
    return {
        "scenarios": len(x),
        "p35_importance": importance(x, p35),
        "age_importance": importance(x, 28 + (6.5 + hit) / 12),
        "carry_importance": importance(x, y[:, 9]),
        "cells_near_base_market": cells,
    }


if __name__ == "__main__":
    folder, dest, n, paths = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    dest.mkdir(parents=True, exist_ok=True)
    h.load(folder)
    x, store = draw(n), dest / "sweep.npy"
    y = np.load(store) if store.exists() else np.full((n, len(KEYS)), np.nan)
    t, done = time.time(), int(np.isfinite(y[:, 0]).sum())
    for i in range(done, n):
        y[i] = one(x[i], paths)
        if (i + 1) % 1000 == 0 or i + 1 == n:
            np.save(store, y)
            (dest / "sweep.json").write_text(json.dumps(summary(x[: i + 1], y[: i + 1]), indent=1))
            print(i + 1, "of", n, round(time.time() - t), "s", flush=True)
