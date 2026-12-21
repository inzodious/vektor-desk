import json
import re

from desk.config import Config
from desk.db import connect
from desk.engine import fi, fiplan
from desk.engine.fi import add_months
from desk.engine.market import et_day

MIN_MONTHS = 120
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
LEVERS = ("monthly", "raise_pct", "raise_saved_pct", "jump_pct", "jump_date")
NO_NUMBERS = "The flight plan does not carry its target, birth date or return cases as numbers yet."


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def month_number(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 12:
        return value
    word = str(value or "").strip().lower()
    return next((i for i, name in enumerate(MONTHS, 1) if len(word) >= 3 and name.startswith(word)), None)


# ---- The parts ----


def market(history: list[tuple[str, float, float]], inflation_pct: float, since: str | None) -> dict | None:
    rows = [(d[:7], total) for d, total, _ in history if not since or d[:7] >= since]
    if len(rows) < MIN_MONTHS:
        return None
    deflate = (1 + inflation_pct / 100) ** (1 / 12)
    return {"from": rows[0][0], "to": rows[-1][0], "months": [round((1 + r) / deflate - 1, 5) for _, r in rows]}


def levers(raw: object) -> dict | None:
    found = _dict(raw)
    if not found:
        return None
    numbers = {k: fiplan._num(found.get(k)) for k in LEVERS if k != "jump_date"}
    return {k: numbers.get(k) if k != "jump_date" else fiplan._day(found.get("jump_date")) for k in LEVERS}


def deposits(plan: dict) -> dict:
    sim, money_in = _dict(plan.get("simulation")), _dict(plan.get("new_money"))
    amount, begins, words = fiplan._num(sim.get("savings_redirect_usd")), fiplan._day(sim.get("savings_redirect_from")), sim.get("savings_redirect")
    return {
        "monthly": fiplan._num(money_in.get("per_month")),
        "from": fiplan._day(money_in.get("starts")),
        "payroll_monthly": fiplan._num(sim.get("payroll_monthly_usd")),
        "later": {"monthly": amount, "from": begins, "note": words} if amount is not None or words else None,
        "first_months": money_in.get("first_months") if isinstance(money_in.get("first_months"), list) else None,
    }


def says(raw: object) -> dict:
    found = _dict(raw)
    out = {k: v for k, v in found.items() if re.fullmatch(r"p\d+|med_age|age_p\d+", k) and fiplan._num(v) is not None}
    return {k: round(v, 4) for k, v in out.items()}


def _balance(cfg: Config) -> dict | None:
    conn = connect(cfg.desk_db, readonly=True)
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='engine_views'").fetchone() is None:
            return None
        row = conn.execute("SELECT body FROM engine_views WHERE name=?", (fiplan.NAME,)).fetchone()
    finally:
        conn.close()
    bal = _dict(_dict(json.loads(row[0])).get("balance")) if row else {}
    return {"date": bal["date"], "value": bal["value"]} if bal.get("date") and fiplan._num(bal.get("value")) is not None else None


def _history(cfg: Config) -> list[tuple[str, float, float]]:
    conn = connect(cfg.desk_db, readonly=True)
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='factors_daily'").fetchone() is None:
            return []
        return fi.monthly_history(conn)
    finally:
        conn.close()


# ---- The view ----


def build(plan: dict | None, balance: dict | None, history: list[tuple[str, float, float]], today: str) -> dict:
    out = {"status": "not_ready", "note": None, "as_of": today, "missing": []}
    if not plan:
        return out | {"note": fiplan.NO_PLAN}
    sim = fiplan.settings(plan)
    if not sim["target"] or not sim["born"] or not sim["goal_age"] or not sim["returns"] or sim["inflation_pct"] is None:
        return out | {"note": NO_NUMBERS}
    months = market(history, sim["inflation_pct"], sim["history_from"])
    if months is None:
        return out | {"note": fiplan.NO_HISTORY}
    raw = _dict(plan.get("simulation"))
    opened = {"date": sim["start_date"], "value": sim["start_usd"]} if sim["start_date"] and sim["start_usd"] is not None else None
    start = balance or opened
    if start is None:
        return out | {"note": fiplan.NO_HOLDINGS}
    ordered = [c for c in fiplan.CASES if c in sim["returns"]] + sorted(c for c in sim["returns"] if c not in fiplan.CASES)
    presets = [
        {
            "key": str(s["key"]),
            "name": s.get("name"),
            "base": str(s["key"]) == sim["base"],
            "levers": levers(s.get("levers")),
            "plan_says": {c: says(_dict(s.get("results")).get(c)) for c in ordered if c in _dict(s.get("results"))},
        }
        for s in plan.get("scenarios") or []
        if isinstance(s, dict) and s.get("key")
    ]
    base = next((p["levers"] for p in presets if p["base"]), None)
    pay = {
        "gross_year": fiplan._num(raw.get("gross_pay_usd")),
        "keep_on_raises": fiplan._num(raw.get("tax_keep_on_raises")),
        "raise_month": month_number(raw.get("raise_month")),
    }
    money_in = deposits(plan)
    missing = [f"pay.{k}" for k, v in pay.items() if v is None]
    missing += [f"deposits.{k}" for k in ("monthly", "from", "payroll_monthly") if money_in[k] is None]
    missing += [f"deposits.later.{k}" for k in ("monthly", "from") if money_in["later"] and money_in["later"][k] is None]
    missing += [f"presets.{p['key']}.levers" for p in presets if p["levers"] is None]
    return out | {
        "status": "ok",
        "note": f"The plan does not carry these as numbers yet: {', '.join(missing)}." if missing else None,
        "missing": missing,
        "plan": {"name": plan.get("plan"), "written": plan.get("written")},
        "start": start | {"from": "holdings" if balance else "plan"},
        "plan_start": opened,
        "target": sim["target"],
        "goal_age": sim["goal_age"],
        "goal_date": add_months(sim["born"], int(sim["goal_age"] * 12)),
        "born": sim["born"],
        "inflation_pct": sim["inflation_pct"],
        "block": fiplan.BLOCK,
        "cases": [{"key": c, "name": fiplan.CASE_SAY.get(c, c), "real_return_pct": sim["returns"][c]} for c in ordered],
        "case": ordered[0],
        "market": months,
        "deposits": money_in,
        "pay": pay,
        "levers": base,
        "presets": presets,
    }


def view(cfg: Config, *, today: str | None = None) -> dict:
    from desk.engine import flight

    plan = flight.plan(cfg)
    day = today or et_day()
    if not cfg.desk_db.exists():
        return build(plan, None, [], day)
    return build(plan, _balance(cfg), _history(cfg), day)
