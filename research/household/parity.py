import json
import tempfile
from pathlib import Path

import household as h
import numpy as np

# ---- Synthetic inputs: the browser version must give these same lives ----

PATHS = 25
OPENING = [12000.0, 0.0, 2000.0, 2000.0, 1000.0, 1000.0, 5000.0, 2000.0, 3000.0, 1000.0, 1000.0]
SPLIT = [0.64, 0.0, 0.08, 0.08, 0.10, 0.10, 0.0, 0.0]
SCENES = {
    "defaults": {},
    "only what is left": {"policy": 1},
    "sweep, raises kept": {"policy": 2, "save_share": 0.0, "spend_level": 1900.0},
    "ten percent raises, a jump": {"policy": 1, "raise_mode": 0, "jump_month": 30, "spend_now": 0},
    "out of work a year": {"policy": 1, "layoff": 0.0, "force_layoff_month": 8, "force_layoff_len": 12, "spend_level": 3200.0},
    "keeps the big stock": {"policy": 1, "big_sell": 0.0, "big_trim_at": 0.0, "infl_sd": 0.007, "real_ret_sd": 0.018},
    "a lump sum, more to the 401(k)": {"policy": 1, "lump_month": 18, "lump": 25000.0, "k401_pct": 0.2, "transfer_index": 0},
    "a crash, then a big bill": {"policy": 1, "crash_month": 20, "crash_pct": 0.4, "cost_month": 25, "cost": 20000.0},
}
NAMES = {
    "hit": "hit",
    "atGoal": "at35",
    "netAtGoal": "net35",
    "openAtGoal": "open35",
    "lockedAtGoal": "locked35",
    "carry": "carry_months",
    "interest": "interest",
    "sent": "sent35",
    "sold": "forced_sale",
    "laidOff": "laid_off35",
    "worst": "worst_dd",
    "peakCard": "peak_card",
    "grossAtGoal": "gross35",
}


def market(months=360):
    draws = np.array([h.hash01(5, i, 0, 1) for i in range(months)])
    return np.round(0.008 + 0.09 * (draws - 0.5), 4)


def weeks(count, stream):
    return [round(200 + 900 * h.hash01(6, i, 0, stream) ** 3, 2) for i in range(count)]


def made():
    inputs = {
        "values": {"gross": {"value": 95000.0}},
        "opening": OPENING,
        "split": SPLIT,
        "first_rent": [1300, 2100, 1500],
        "first_util": [150, 150, 120],
        "weekly_now": weeks(30, 1),
        "weekly_before": weeks(40, 2),
        "cases": {},
    }
    rows = ["month,total"] + [f"{1950 + i // 12}-{i % 12 + 1:02d},{r:.4f}" for i, r in enumerate(market())]
    with tempfile.TemporaryDirectory() as t:
        Path(t, "us_market_monthly.csv").write_text("\n".join(rows))
        Path(t, "inputs.json").write_text(json.dumps(inputs))
        d = h.load(t)
    data = {
        "us": d["us"].tolist(),
        "geo": d["geo"],
        "now": d["now"].tolist(),
        "old": d["old"].tolist(),
        "checks": h.CHECKS.tolist(),
        "opening": h.OPENING.tolist(),
        "split": h.SPLIT.tolist(),
        "beta": h.BETA.tolist(),
        "vol": h.VOL.tolist(),
        "first": h.FIRST.tolist(),
        "params": h.DEFAULTS,
        "mark": h.M35,
        "age_months": 342,
    }
    lives = {}
    for name, over in SCENES.items():
        out, _ = h.run(PATHS, **over)
        said = h.summary(out)
        lives[name] = {
            "over": over,
            "says": {"chance": said["p35"], "med_age": said["med_age"], "at_goal": said["at35"]},
            "rows": {k: [round(float(x), 4) for x in out[:, h.COL[c]]] for k, c in NAMES.items()},
        }
    return {"data": data, "paths": PATHS, "scenes": lives}


if __name__ == "__main__":
    Path(__file__).with_name("parity.json").write_text(json.dumps(made(), separators=(",", ":")) + "\n")
