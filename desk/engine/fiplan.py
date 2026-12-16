import os
import re
from datetime import date, timedelta

from desk.engine.fi import add_months
from desk.engine.scoring import Rng

NAME = "fi_plan"
CASES = ("hist", "fcst")
CASE_SAY = {"hist": "history case", "fcst": "forecast case"}
PATHS = 10_000
SEED = 0xF17E5
BLOCK = 12
MAX_AGE = 60
MIN_DAYS = 28
RATE_DAYS = 365
TIE_PCT = 1.0
LINE_MAX = 80
PAY_GAP = 14
MONTH = 30.4375
NO_PLAN = "No flight plan is loaded yet, so there are no lines to track."
NO_PATHS = "The flight plan carries no scenario paths."
NO_HOLDINGS = "No holdings yet. The lines appear after the first engine run."
NO_CASES = "The flight plan does not carry its return cases yet, so there is nothing to re-run."
NO_HISTORY = "The re-run needs the monthly market history; the engine's monthly job fetches it."


def _day(value: object) -> str | None:
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def _num(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _norm(text: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def money(v: float) -> str:
    sign, v = ("-" if v < 0 else ""), abs(v)
    if v >= 999_500:
        return f"{sign}${v / 1e6:.2f}M"
    return f"{sign}${v / 1e3:.1f}K" if v >= 1000 else f"{sign}${v:,.0f}"


def age_on(born: str | None, day: str) -> float | None:
    if not born:
        return None
    return round((date.fromisoformat(day) - date.fromisoformat(born)).days / 365.2425, 2)


# ---- What the plan says about its own simulation ----


def settings(plan: dict) -> dict:
    sim = plan.get("simulation") if isinstance(plan.get("simulation"), dict) else {}
    notes = plan.get("scenario_notes") if isinstance(plan.get("scenario_notes"), dict) else {}
    horizon = plan.get("horizon") if isinstance(plan.get("horizon"), dict) else {}
    person = plan.get("person") if isinstance(plan.get("person"), dict) else {}
    keys = [str(s.get("key")) for s in plan.get("scenarios") or [] if isinstance(s, dict) and s.get("key")]
    base = str(sim.get("base") or notes.get("base_case") or "")
    rates = sim.get("returns_real_pct") if isinstance(sim.get("returns_real_pct"), dict) else {}
    accounts = sim.get("accounts")
    return {
        "start_date": _day(sim.get("start_date")) or _day(horizon.get("from")) or _day(plan.get("written")),
        "start_usd": _num(sim.get("start_usd")),
        "first_point": _day(sim.get("first_point")) or _day(horizon.get("to")),
        "step_months": int(_num(sim.get("step_months")) or 12),
        "inflation_pct": _num(sim.get("inflation_pct")),
        "returns": {c: float(v) for c, v in rates.items() if _num(v) is not None},
        "history_from": str(sim["history_from"])[:7] if sim.get("history_from") else None,
        "accounts": [str(a) for a in accounts] if isinstance(accounts, list) else None,
        "base": base if base in keys else (keys[0] if keys else None),
        "target": _num(notes.get("target")) or _num(person.get("fi_target")),
        "born": _day(person.get("born")),
        "goal_age": _num(person.get("fi_goal_age")),
    }


def _points(sim: dict, raw: dict, name: str) -> list[tuple[str, float]]:
    out = []
    if sim["start_usd"] is not None and sim["start_date"] and isinstance(raw.get("monthly"), list):
        out.append((sim["start_date"], sim["start_usd"]))
        for p in raw["monthly"]:
            day, v = (_day(p.get("date")), _num(p.get(name))) if isinstance(p, dict) else (None, None)
            if day and v is not None and day > sim["start_date"]:
                out.append((day, v))
    yearly = raw.get({"p50": "median_path_k", "p10": "p10_path_k", "p90": "p90_path_k"}[name])
    if sim["first_point"] and isinstance(yearly, list):
        for i, v in enumerate(yearly):
            day = add_months(sim["first_point"], i * sim["step_months"])
            if _num(v) is not None and (not out or day > out[-1][0]):
                out.append((day, float(v)))
    return sorted(out)


def lines(plan: dict, sim: dict, case: str) -> dict[str, dict[str, list[tuple[str, float]]]]:
    out = {}
    for s in plan.get("scenarios") or []:
        raw = (s.get("results") or {}).get(case) if isinstance(s, dict) else None
        if isinstance(raw, dict) and s.get("key"):
            found = {name: _points(sim, raw, name) for name in ("p10", "p50", "p90")}
            if found["p50"]:
                out[str(s["key"])] = found
    return out


def at(series: list[tuple[str, float]], day: str) -> float | None:
    if not series or day < series[0][0] or day > series[-1][0]:
        return None
    for (d0, v0), (d1, v1) in zip(series, series[1:], strict=False):
        if d0 <= day <= d1:
            span = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
            return v0 + (v1 - v0) * (date.fromisoformat(day) - date.fromisoformat(d0)).days / span if span else v1
    return series[-1][1]


# ---- His balance, counted the way the plan counts it ----


def paydays(plan: dict, after: str, to: str) -> int:
    person = plan.get("person") if isinstance(plan.get("person"), dict) else {}
    listed = sorted(d for d in (_day(x) for x in person.get("paydays") or []) if d)
    if not listed:
        return 0
    days = list(listed)
    if str(person.get("pay_cadence") or "").lower().startswith("biweekly"):
        nxt = date.fromisoformat(days[-1]) + timedelta(days=PAY_GAP)
        while nxt.isoformat() <= to:
            days.append(nxt.isoformat())
            nxt += timedelta(days=PAY_GAP)
    return sum(1 for d in days if after < d <= to)


def _counts(sim: dict):
    want = [_norm(a) for a in sim["accounts"] or []]
    return lambda account: not want or any(w and (w in _norm(account) or _norm(account) in w) for w in want)


def _unseen(plan: dict, accounts: list[str]) -> dict[str, float]:
    person = plan.get("person") if isinstance(plan.get("person"), dict) else {}
    payroll = person.get("payroll_investing_per_check") if isinstance(person.get("payroll_investing_per_check"), dict) else {}
    seen = [_norm(a) for a in accounts]
    out = {}
    for name, amount in payroll.items():
        token = _norm(str(name).split("_")[0])
        if _num(amount) and token and not any(token in a for a in seen):
            out[str(name)] = float(amount)
    return out


def balance(holdings: dict[str, list[dict]], plan: dict, sim: dict) -> dict | None:
    days = sorted(holdings)
    start = sim["start_date"]
    if not days or not start:
        return None
    counts = _counts(sim)

    def seen(day: str) -> float:
        return sum(r["value"] for r in holdings[day] if counts(r["account"]))

    today = days[-1]
    accounts = sorted({r["account"] for r in holdings[today] if counts(r["account"])})
    anchor = max((d for d in days if d <= start), default=days[0])
    base = seen(anchor)
    opened = sim["start_usd"] if sim["start_usd"] is not None else base
    unseen = _unseen(plan, accounts)

    def assumed(day: str) -> float:
        return sum(unseen.values()) * paydays(plan, start, day)

    def value(day: str) -> float:
        return opened + seen(day) - base + assumed(day)

    checks = paydays(plan, start, today)
    weekly = [d for d in days if d >= anchor and (date.fromisoformat(d).weekday() == 4 or d == today)]
    notes = []
    if anchor > start:
        notes.append(f"The desk's first day of holdings is {anchor}, after the plan's start on {start}; changes are counted from {anchor}.")
    if sim["start_usd"] is None:
        notes.append("The plan file gives no start value, so the line starts from what the desk held that day.")
    for name, amount in unseen.items():
        said = name.split("_")[0]
        notes.append(f"The desk sees no {said} account, so it is counted at the plan's ${amount:,.2f} a paycheck with no market moves.")
    return {
        "date": today,
        "value": round(value(today), 2),
        "start_date": start,
        "start_value": round(opened, 2),
        "counted_from": anchor,
        "accounts": accounts,
        "assumed": [{"name": n, "per_check": a, "checks": checks, "usd": round(a * checks, 2)} for n, a in unseen.items()],
        "notes": notes,
        "history": [{"date": d, "value": round(value(d), 2)} for d in weekly],
    }


# ---- Which line ----


def tracking(v: float, day: str, found: dict, sim: dict) -> dict | None:
    now = {k: at(s["p50"], day) for k, s in found.items()}
    now = {k: x for k, x in now.items() if x is not None}
    base = sim["base"]
    if not now or base not in now:
        return None
    nearest = min(now, key=lambda k: (abs(v - now[k]), k != base, k))
    room = TIE_PCT / 100 * max(now[nearest], 1.0)
    group = sorted(k for k in now if abs(now[k] - now[nearest]) <= room)
    key = base if base in group else nearest
    band = {name: at(found[base][name], day) for name in ("p10", "p50", "p90")}
    in_band = None if band["p10"] is None or band["p90"] is None else band["p10"] <= v <= band["p90"]
    grid = sorted({d for s in found.values() for d, _ in s["p50"]})
    clear = None
    for d in grid:
        mids = [x for x in (at(s["p50"], d) for s in found.values()) if x is not None]
        low, high = at(found[base]["p10"], d), at(found[base]["p90"], d)
        if len(mids) > 1 and low is not None and high is not None and max(mids) - min(mids) > high - low:
            clear = d
            break
    together = len(group) == len(now) and len(now) > 1
    names = sorted(now)
    if together:
        word = "On the plan's line"
        if in_band is False:
            word = "Below the plan's line" if v < now[key] else "Ahead of the plan's line"
        line = f"{word}, {money(v)} vs {money(now[key])}. Too early to tell {names[0]} to {names[-1]} apart"
    else:
        word = "Tracking"
        if v < min(now.values()) - room:
            key, word = min(now, key=lambda k: (now[k], k)), "Below"
        elif v > max(now.values()) + room:
            key, word = max(now, key=lambda k: (now[k], k == base, k)), "Ahead of"
        line = f"{word} scenario {key} line, {money(v)} vs {money(now[key])}"
    return {
        "key": key,
        "word": word,
        "expected": round(now[key], 2),
        "gap_usd": round(v - now[key], 2),
        "gap_pct": round((v / now[key] - 1) * 100, 2) if now[key] else None,
        "same_line": group,
        "in_band": in_band,
        "band_now": {k: round(x, 2) if x is not None else None for k, x in band.items()},
        "lines_now": {k: round(x, 2) for k, x in sorted(now.items())},
        "too_early": clear is None or day < clear,
        "clear_from": clear,
        "line": line[:LINE_MAX],
    }


# ---- The monthly re-run at his real savings rate ----


def centred(monthly: list[float], real_pct: float, inflation_pct: float) -> list[float]:
    deflate = (1 + inflation_pct / 100) ** (1 / 12)
    real = [(1 + r) / deflate - 1 for r in monthly]
    want = (1 + real_pct / 100) ** (len(real) / 12)

    def grown(shift: float) -> float:
        total = 1.0
        for r in real:
            total *= max(1e-9, 1 + r + shift)
        return total

    lo, hi = -0.05, 0.05
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if grown(mid) < want else (lo, mid)
    return [r + hi for r in real]


def ages(
    rets: list[float], *, start: float, deposit: float, target: float, inflation_pct: float, months: int, paths: int, seed: int = SEED
) -> list[int | None]:
    n = len(rets)
    rng = Rng(seed)
    deflate = (1 + inflation_pct / 100) ** (1 / 12)
    goals, goal = [], target
    for _ in range(months + 1):
        goals.append(goal)
        goal /= deflate
    hit: list[int | None] = []
    for _ in range(paths):
        v, k, i, first = start, 0, 0, None
        for m in range(1, months + 1):
            if k == 0:
                i = rng.below(n)
            v = v * (1 + rets[(i + k) % n]) + deposit
            k = (k + 1) % BLOCK
            if v >= goals[m]:
                first = m
                break
        hit.append(first)
    return hit


def _pick(hit: list[int | None], p: float) -> int | None:
    reached = sorted(m for m in hit if m is not None)
    idx = int(p * (len(hit) - 1))
    return reached[idx] if idx < len(reached) else None


def savings(flows: list[dict], sim: dict, bal: dict, plan: dict) -> dict:
    counts = _counts(sim)
    today = bal["date"]
    since = max(bal["counted_from"], (date.fromisoformat(today) - timedelta(days=RATE_DAYS)).isoformat())
    days = (date.fromisoformat(today) - date.fromisoformat(since)).days
    net = sum(f["amount"] for f in flows if f.get("external_portfolio") and counts(f["account"]) and since < str(f["date"])[:10] <= today)
    assumed = sum(a["per_check"] for a in bal["assumed"]) * paydays(plan, since, today)
    monthly = (net + assumed) / (days / MONTH) if days >= MIN_DAYS else None
    return {
        "since": since,
        "days": days,
        "deposits": round(net, 2),
        "assumed": round(assumed, 2),
        "monthly": round(monthly, 2) if monthly is not None else None,
    }


def rerun(plan: dict, sim: dict, bal: dict, rate: dict, history: list[tuple[str, float, float]], previous: dict | None) -> dict:
    today = bal["date"]
    out = {"month": today[:7], "plan_written": plan.get("written"), "savings": rate, "start_value": bal["value"], "cases": {}, "line": None, "note": None}
    if not sim["returns"] or sim["inflation_pct"] is None or not sim["target"] or not sim["born"]:
        return out | {"status": "not_ready", "note": NO_CASES}
    if rate["monthly"] is None:
        first = (date.fromisoformat(rate["since"]) + timedelta(days=MIN_DAYS)).isoformat()
        return out | {"status": "waiting", "note": f"The first re-run is on {first}, once four weeks of deposits are in."}
    old = (previous or {}).get("rerun") or {}
    if old.get("status") == "ok" and old.get("month") == out["month"] and old.get("plan_written") == out["plan_written"]:
        return old
    market = [total for d, total, _ in history if not sim["history_from"] or d[:7] >= sim["history_from"]]
    if len(market) < 120:
        return out | {"status": "not_ready", "note": NO_HISTORY}
    paths = max(100, int(os.environ.get("DESK_MC_PATHS", PATHS) or PATHS))
    age_now = age_on(sim["born"], today) or 0.0
    months = max(12, int((MAX_AGE - age_now) * 12))
    deposit = max(0.0, rate["monthly"])
    marks = sorted({int(k[1:]) for s in plan.get("scenarios") or [] for r in (s.get("results") or {}).values() for k in r if re.fullmatch(r"p\d+", k)})
    for case in [c for c in CASES if c in sim["returns"]] + sorted(c for c in sim["returns"] if c not in CASES):
        rets = centred(market, sim["returns"][case], sim["inflation_pct"])
        hit = ages(rets, start=bal["value"], deposit=deposit, target=sim["target"], inflation_pct=sim["inflation_pct"], months=months, paths=paths)
        mid, early, late = (_pick(hit, p) for p in (0.5, 0.25, 0.75))
        said = {str(s["key"]): _num(((s.get("results") or {}).get(case) or {}).get("med_age")) for s in plan.get("scenarios") or [] if s.get("key")}
        said = {k: round(v, 2) for k, v in said.items() if v is not None}
        median = round(age_now + mid / 12, 2) if mid is not None else None
        out["cases"][case] = {
            "real_return_pct": sim["returns"][case],
            "median_age": median,
            "age_p25": round(age_now + early / 12, 2) if early is not None else None,
            "age_p75": round(age_now + late / 12, 2) if late is not None else None,
            "chance_by": {str(a): round(sum(1 for m in hit if m is not None and age_now + m / 12 <= a) / len(hit), 4) for a in marks},
            "plan_median_age": said,
            "nearest": min(said, key=lambda k: (abs(said[k] - median), k)) if said and median is not None else None,
        }
    lead = next(iter(out["cases"].values()))
    first_case = next(iter(out["cases"]))
    where = f"age {lead['median_age']:.1f}" if lead["median_age"] is not None else f"past age {MAX_AGE}"
    line = f"At {money(deposit)} a month held steady: {money(sim['target'])} at {where} ({CASE_SAY.get(first_case, first_case)})"
    money_in = plan.get("new_money") if isinstance(plan.get("new_money"), dict) else {}
    starts = _day(money_in.get("starts"))
    note = None
    if starts and today < starts:
        note = f"The plan's own deposits start on {starts}, so this run reads behind by design until then."
    method = f"Block bootstrap of {BLOCK}-month blocks of US market months, re-centred to each case's real return, {paths} paths, fixed seed"
    return out | {"status": "ok", "paths": paths, "line": line, "note": note, "method": method}


# ---- The view ----


def _row(day: str, born: str | None, **values) -> dict:
    return {"date": day, "age": age_on(born, day)} | {k: round(v, 2) if v is not None else None for k, v in values.items()}


def run(plan: dict | None, holdings: dict[str, list[dict]], flows: list[dict], history: list[tuple[str, float, float]], previous: dict | None = None) -> dict:
    days = sorted(holdings)
    view = {"as_of": days[-1] if days else None, "status": "not_ready", "note": None, "line": None}
    if not plan:
        return view | {"note": NO_PLAN}
    sim = settings(plan)
    found = {case: lines(plan, sim, case) for case in CASES}
    found = {case: f for case, f in found.items() if f}
    if not found or not sim["base"]:
        return view | {"note": NO_PATHS}
    bal = balance(holdings, plan, sim)
    if bal is None:
        return view | {"note": NO_HOLDINGS}
    born = sim["born"]
    case = next(iter(found))
    scenarios = []
    for s in plan.get("scenarios") or []:
        key = str(s.get("key") or "")
        if not any(key in f for f in found.values()):
            continue
        results = {
            c: {
                "median_age": _num(raw.get("med_age")),
                "age_p25": _num(raw.get("age_p25")),
                "age_p75": _num(raw.get("age_p75")),
                "chance_by": {k[1:]: raw[k] for k in sorted(raw) if re.fullmatch(r"p\d+", k) and _num(raw[k]) is not None},
            }
            for c, raw in (s.get("results") or {}).items()
            if c in found and isinstance(raw, dict)
        }
        paths = {c: [_row(d, born, p50=v) for d, v in f[key]["p50"]] for c, f in found.items() if key in f}
        scenarios.append({"key": key, "name": s.get("name"), "what": s.get("what"), "base": key == sim["base"], "lines": paths, "results": results})
    band = {}
    for c, f in found.items():
        if sim["base"] in f:
            mid, low, high = (dict(f[sim["base"]][n]) for n in ("p50", "p10", "p90"))
            band[c] = [_row(d, born, p10=low.get(d), p50=mid[d], p90=high.get(d)) for d in sorted(mid)]
    track = {c: tracking(bal["value"], bal["date"], f, sim) for c, f in found.items()}
    rate = savings(flows, sim, bal, plan)
    history_rows = bal.pop("history")
    caveats = [
        "The lines are the plan's own simulation, in what the accounts read. They are not a forecast of his accounts.",
        "The whole portfolio is modelled as the market, so single-company risk is not in the lines or the band.",
    ]
    first = min((f[sim["base"]]["p50"][0][0] for f in found.values() if sim["base"] in f), default=None)
    note = None
    if track[case] is None and first and bal["date"] < first:
        note = f"The plan's lines start on {first}. Until then there is a balance but no line to hold it against."
    return view | {
        "status": "ok",
        "note": note,
        "plan": {"name": plan.get("plan"), "written": plan.get("written")},
        "target": sim["target"],
        "goal_age": sim["goal_age"],
        "goal_date": add_months(born, int(sim["goal_age"] * 12)) if born and sim["goal_age"] else None,
        "progress_pct": round(bal["value"] / sim["target"] * 100, 2) if sim["target"] else None,
        "base": sim["base"],
        "case": case,
        "cases": list(found),
        "balance": bal,
        "history": history_rows,
        "scenarios": scenarios,
        "band": {"key": sim["base"], "cases": band},
        "tracking": track,
        "line": track[case]["line"] if track[case] else None,
        "rerun": rerun(plan, sim, bal, rate, history, previous),
        "caveats": caveats + bal["notes"],
    }
