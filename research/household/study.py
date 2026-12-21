import json
import sys
import time
from pathlib import Path

import household as h
import numpy as np

SPEND, INCOME = {}, {}
POLICY = {"fixed": 0, "guarded": 1, "sweep": 2}
HELD = {"sold as planned": {}, "holds it all": dict(big_sell=0.0, big_trim_at=0.0), "holds it all, trims at 15%": dict(big_sell=0.0)}
EXTRA = {"cushion": 2500.0}
N = 40000


CASES = {"base 3.5%": dict(real_ret=0.035), "good 6.5%": dict(real_ret=0.065)}
DOUBT = dict(real_ret=0.04, real_ret_sd=0.018, infl_sd=0.007)


def grid():
    rows = []
    for ck, c in CASES.items():
        for sk, s in SPEND.items():
            for ik, i in INCOME.items():
                for pk, p in POLICY.items():
                    out, _ = h.run(N, **c, **s, **i, policy=p)
                    rows.append({"market": ck, "spending": sk, "income": ik, "transfer": pk} | h.summary(out))
    return rows


def mixes():
    rows, geo = [], {"us": 3.8, "intl": 5.0, "tech": 3.0, "bonds": 2.3}
    traits = {"us": (1.0, 0.167), "intl": (0.82, 0.163), "tech": (1.35, 0.24), "bonds": (0.06, 0.042), "us2x": (2.0, 0.335)}

    def arith(g, v):
        return g / 100 + v * v / 2

    todo = {
        "80 US / 10 intl / 10 tech": dict(us=0.8, intl=0.1, tech=0.1),
        "100 US": dict(us=1.0),
        "80 US / 20 intl": dict(us=0.8, intl=0.2),
        "60 US / 40 intl": dict(us=0.6, intl=0.4),
        "80 US / 20 bonds": dict(us=0.8, bonds=0.2),
        "2x US the whole way": dict(us2x=1.0),
    }
    total = float(h.OPENING.sum())
    for say, forecast in (("strategy thread's forecasts", True), ("every fund earns the market's average", False)):
        for name, mix in todo.items():
            beta, vol, alpha = np.ones(11), np.full(11, 0.167), np.zeros(11)
            opening, split = np.zeros(11), np.zeros(8)
            opening[8], opening[10] = h.OPENING[8] + h.OPENING[9], h.OPENING[10]
            for slot, (kind, w) in zip((0, 3, 2, 1), mix.items(), strict=False):
                b, v = traits[kind]
                beta[slot], vol[slot], split[slot] = b, v, w
                opening[slot] = w * (total - opening[8] - opening[10])
                base = arith(geo["us"], 0.167)
                if kind == "us2x":
                    alpha[slot] = (base - 0.011) - 0.013
                elif forecast:
                    alpha[slot] = arith(geo[kind], v) - base
                elif kind == "bonds":
                    alpha[slot] = arith(2.3, v) - base
            out, _ = h.run(
                N,
                opening=opening,
                split=split,
                beta=beta,
                vol=vol,
                alpha=alpha,
                **SPEND["level_2025"],
                **INCOME["typical"],
                policy=1,
                real_ret=0.038,
                big_sell=0.0,
                big_trim_at=0.0,
            )
            s = h.summary(out)
            rows.append({"returns": say, "mix": name} | {k: s[k] for k in ("med_age", "age_p25", "age_p75", "p35", "p37", "p40", "at35", "worst_dd")})
    return rows


def deferral():
    rows = []
    for sk in ("halfway", "level_2025"):
        for name, pct in (("3% (match only)", 0.03), ("9% (now)", 0.09), ("15%", 0.15), ("the yearly limit", 0.204)):
            out, _ = h.run(N, **SPEND[sk], **INCOME["typical"], policy=1, k401_pct=pct)
            s = h.summary(out)
            o, locked = out[:, h.COL["open35"]], out[:, h.COL["locked35"]]
            rows.append(
                {
                    "spending": sk,
                    "deferral": name,
                    "med_age_on_paper": s["med_age"],
                    "p35": s["p35"],
                    "open35": float(np.median(o)),
                    "locked35": float(np.median(locked)),
                    "locked35_after_tax_22": float(np.median(locked) * 0.74),
                    "open_plus_locked_after_tax": float(np.median(o + 0.74 * locked)),
                    "sent_month": s["sent_month"],
                }
            )
    return rows


def income_check():
    rows = {}
    for ik in ("stay_put", "typical", "active", "active_strong"):
        out, _ = h.run(N, **INCOME[ik])
        g = out[:, h.COL["gross35"]]
        yearly = (g / h.DEFAULTS["gross"]) ** (12 / 79) - 1
        rows[ik] = {
            "growth": [round(float(x) * 100, 1) for x in np.percentile(yearly, (10, 50, 90))],
            "gross": [round(float(x), -3) for x in np.percentile(g, (10, 50, 90))],
            "p_avg_10": float((yearly >= 0.10).mean()),
            "p_doubled": float((g >= 2 * h.DEFAULTS["gross"]).mean()),
            "p_laid": float((out[:, h.COL["laid_off35"]] > 0).mean()),
        }
    return rows


def held():
    rows = []
    for ck, c in CASES.items():
        for sk, s in SPEND.items():
            for ik, i in INCOME.items():
                for name, over in HELD.items():
                    out, _ = h.run(N, **c, **s, **i, policy=1, **over)
                    rows.append({"market": ck, "spending": sk, "income": ik, "big_stock": name} | h.summary(out))
    return rows


def largest_transfer(paths=20000, months=6):
    rows = []
    for sk, s in SPEND.items():
        for cushion in (0.0, EXTRA["cushion"]):
            for sure in (0.5, 0.8, 0.95):
                over = dict(**s, **INCOME["typical"], cash_start=h.DEFAULTS["cash_start"] + cushion, layoff=0.0)

                def ok(amount, over=over):
                    return float((h.run(paths, transfer=amount, **over)[0][:, h.COL["carry_months"]] <= months).mean())

                lo, hi, start = 0.0, 6000.0, ok(0.0)
                for _ in range(9):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if ok(mid) >= sure else (lo, mid)
                rows.append(
                    {"spending": sk, "cushion": cushion, "sure": sure, "largest": round(lo / 50) * 50 if start >= sure else None, "sure_at_zero": start}
                )
    return rows


def job_loss():
    rows = []
    for sk in ("today", "halfway", "level_2025"):
        for ik in ("typical", "active"):
            base = None
            for label, over in (
                ("no job loss", dict(layoff=0.0)),
                ("3 months out from Sep 2027", dict(layoff=0.0, force_layoff_month=8, force_layoff_len=3)),
                ("6 months out from Sep 2027", dict(layoff=0.0, force_layoff_month=8, force_layoff_len=6)),
                ("12 months out from Sep 2027", dict(layoff=0.0, force_layoff_month=8, force_layoff_len=12)),
                ("6 months out from Jan 2030", dict(layoff=0.0, force_layoff_month=36, force_layoff_len=6)),
                ("odds as measured (6% a year)", {}),
                ("odds doubled (12% a year)", dict(layoff=0.12)),
            ):
                out, _ = h.run(N, **SPEND[sk], **INCOME[ik], policy=1, **over)
                s = h.summary(out)
                base = base or s
                rows.append(
                    {
                        "spending": sk,
                        "income": ik,
                        "case": label,
                        "med_age": s["med_age"],
                        "years_later": None if s["med_age"] is None or base["med_age"] is None else round(s["med_age"] - base["med_age"], 2),
                        "p35": s["p35"],
                        "forced_sale": s["forced_sale"],
                        "sold_median": float(np.median(out[:, h.COL["forced_sale"]])),
                        "peak_card": s["peak_card"],
                        "at35": s["at35"],
                    }
                )
    return rows


def sobol(over, n=60000):
    def col(out):
        return np.log(np.maximum(1.0, out[:, h.COL["at35"]]))

    def raw(out):
        return (out[:, h.COL["hit"]] <= h.M35).astype(float)

    a, b = np.full(6, 101), np.full(6, 202)
    over = {**DOUBT, **over}
    ya, yb = h.run(n, seeds=a, **over)[0], h.run(n, seeds=b, **over)[0]
    rows = {}
    for f_name, f in (("value at 35 (log)", col), ("reached by 35", raw)):
        fa, fb = f(ya), f(yb)
        var = np.concatenate([fa, fb]).var()
        rows[f_name] = {"sd": float(np.sqrt(var)), "groups": {}}
    for g, name in enumerate(h.GROUPS):
        s = a.copy()
        s[g] = 202
        yg = h.run(n, seeds=s, **over)[0]
        for f_name, f in (("value at 35 (log)", col), ("reached by 35", raw)):
            fa, fb, fg = f(ya), f(yb), f(yg)
            var = np.concatenate([fa, fb]).var()
            first = float(((fb - fb.mean()) * (fg - fg.mean())).mean() / var) if var else 0.0
            total = float(0.5 * ((fa - fg) ** 2).mean() / var) if var else 0.0
            rows[f_name]["groups"][name] = {"alone": round(first, 3), "with_overlap": round(total, 3)}
    return rows


def levers():
    base = {**SPEND["halfway"], **INCOME["typical"], "policy": 1}
    todo = {
        "base": {},
        "spending at today's level": SPEND["today"],
        "spending at the 2025 level": SPEND["level_2025"],
        "stay in this job": INCOME["stay_put"],
        "active job moves": INCOME["active"],
        "active moves, bigger asks": INCOME["active_strong"],
        "pay doubles July 2029": dict(jump_month=30),
        "sweep everything left": dict(policy=2),
        "save half of raises": dict(save_share=0.5),
        "401(k) at 15%": dict(k401_pct=0.15),
        "401(k) at the match only (3%)": dict(k401_pct=0.03),
        "keep all the big stock, no trim": dict(big_sell=0.0, big_trim_at=0.0),
        "keep all the big stock, trim rule on": dict(big_sell=0.0),
        "sell all the big stock": dict(big_sell=1.0),
        "the big stock goes to zero": dict(big_dead=1.0),
        "markets 3.5% real": dict(real_ret=0.035),
        "markets 6.5% real": dict(real_ret=0.065),
        "no job-loss risk": dict(layoff=0.0),
        "job-loss risk doubled": dict(layoff=0.12),
        "rent $600 a month higher": dict(rent=h.DEFAULTS["rent"] + 600),
        "card rate 10 points lower": dict(apr=h.DEFAULTS["apr"] - 0.10),
        "inflation 4.5%": dict(infl=0.045),
        "one-time $25K in 2028": dict(lump_month=18, lump=25000.0),
    }
    rows, ref = [], None
    for name, over in todo.items():
        out, _ = h.run(N, **{**base, **over})
        s = h.summary(out)
        ref = ref or s
        rows.append(
            {
                "lever": name,
                "med_age": s["med_age"],
                "years": round(s["med_age"] - ref["med_age"], 2) if s["med_age"] and ref["med_age"] else None,
                "p35": s["p35"],
                "p37": s["p37"],
                "p40": s["p40"],
                "at35": s["at35"][1],
                "sent_month": s["sent_month"],
            }
        )
    return rows


JOBS = {
    "grid": grid,
    "held": held,
    "mixes": mixes,
    "deferral": deferral,
    "income_check": income_check,
    "largest_transfer": largest_transfer,
    "job_loss": job_loss,
    "levers": levers,
    "attribution": lambda: {
        f"{s} / {i}": sobol({**SPEND[s], **INCOME[i], "policy": 1}) for s in ("today", "halfway", "level_2025") for i in ("typical", "active")
    },
}

if __name__ == "__main__":
    folder, dest, names = sys.argv[1], Path(sys.argv[2]), sys.argv[3:] or list(JOBS)
    cases = h.load(folder)["cases"]
    for have, given in ((SPEND, cases["spending"]), (INCOME, cases["income"])):
        have.update({k: {a: b for a, b in case.items() if a != "name"} for k, case in given.items()})
    EXTRA.update(cases.get("extra", {}))
    dest.mkdir(parents=True, exist_ok=True)
    for name in names:
        t = time.time()
        dest.joinpath(f"{name}.json").write_text(json.dumps(JOBS[name](), indent=1))
        print(name, round(time.time() - t, 1), "s", flush=True)
