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
    "policy": (0.0, 3.0),
    "transfer": (0.0, 4500.0),
    "rent": (900.0, 1800.0),
    "tech_share": (0.0, 0.4),
}
WORLD = {"real_ret": (0.0, 0.08), "infl": (0.015, 0.05), "layoff": (0.02, 0.14), "out_median": (2.0, 7.0), "apr": (0.24, 0.32)}
DIMS = CHOICES | WORLD
KEYS = ["p35", "p36", "p37", "p38", "p40", "med_hit", "at35_p10", "at35_p50", "at35_p90", "net35_p50", "carry_mean", "interest_mean", "sold_share", "dd_p90"]


def draw(n, seed=7):
    from scipy.stats import qmc

    return qmc.scale(qmc.Sobol(len(DIMS), seed=seed).random(n), [a for a, _ in DIMS.values()], [b for _, b in DIMS.values()])


def one(row, paths):
    x = dict(zip(DIMS, row, strict=True))
    split = np.array([0.8 * (1 - x["tech_share"]), 0.0, x["tech_share"], 0.1 * (1 - x["tech_share"]), 0.1 * (1 - x["tech_share"]), 0.0, 0.0, 0.0])
    out, _ = h.run(
        paths,
        split=split / split.sum(),
        policy=min(2, int(x["policy"])),
        jump_month=round(x["double_month"]) if x["double"] > 0.5 else -1,
        move_floor=0.0,
        **{k: x[k] for k in DIMS if k not in ("policy", "double_month", "double", "tech_share")},
    )

    def c(name):
        return out[:, h.COL[name]]

    hit = c("hit")
    return [
        (hit <= 78).mean(),
        (hit <= 90).mean(),
        (hit <= 102).mean(),
        (hit <= 114).mean(),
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
    at, col = {n: i for i, n in enumerate(DIMS)}, {n: i for i, n in enumerate(KEYS)}
    near = np.abs(x[:, at["real_ret"]] - 0.035) < 0.012

    def pick(m):
        if not m.any():
            return {"n": 0}
        odds = {k: round(float(y[m, col[k]].mean()), 4) for k in ("p35", "p36", "p37", "p38")}
        return {"n": int(m.sum()), **odds, "median_age": round(float(28 + (6.5 + np.median(y[m, col["med_hit"]])) / 12), 2)}

    spend, doubles, moves = x[:, at["spend_level"]], x[:, at["double"]] > 0.5, x[:, at["move_rate"]] > 0.3
    policy, transfer = np.minimum(2, x[:, at["policy"]].astype(int)), x[:, at["transfer"]]
    cells, cards = {}, {}
    for lo, hi in ((2000, 2600), (2600, 3400), (3400, 4600)):
        band = (spend >= lo) & (spend < hi)
        for d in (False, True):
            for m in (False, True):
                name = f"spending {lo} to {hi}, {'doubles' if d else 'no doubling'}, {'moves often' if m else 'moves rarely'}"
                cells[name] = pick(near & band & (doubles == d) & (moves == m))
        for k, rule in enumerate(("fixed", "guarded", "sweep")):
            for a, b in ((0, 1500), (1500, 3000), (3000, 4500)):
                m = band & (policy == k) & (transfer >= a) & (transfer < b)
                if m.any():
                    seen = {n: round(float(np.median(y[m, col[n]])), 1) for n in ("carry_mean", "interest_mean", "net35_p50")}
                    cards[f"spending {lo} to {hi}, {rule}, {a} to {b} a month"] = {"n": int(m.sum()), **seen}
    keep = x[:, at["big_sell"]]
    return {
        "scenarios": len(x),
        "p35_importance": importance(x, y[:, col["p35"]]),
        "age_importance": importance(x, 28 + (6.5 + y[:, col["med_hit"]]) / 12),
        "carry_importance": importance(x, y[:, col["carry_mean"]]),
        "cells_near_base_market": cells,
        "card_by_transfer": cards,
        "big_stock_near_base_market": {"keeps 80% or more": pick(near & (keep < 0.2)), "sells 80% or more": pick(near & (keep > 0.8))},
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
