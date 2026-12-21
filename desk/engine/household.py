import json
import math
import sqlite3
from datetime import UTC, date, datetime, timedelta

from desk.config import Config
from desk.db import connect
from desk.engine import fi, fiplan, whatif
from desk.engine.market import et_day

TABLE = "household_inputs"
KEEP = 10
MAX_BYTES = 256 * 1024
MONTHS = 360
SINCE = "1950-01"
OLD_DAYS = 45
SLEEVES = 11
OPEN_SLEEVES = 8
KEYS = tuple(
    """
infl infl_sd real_ret real_ret_sd cash_only gross raise_mode raise_fixed jump_month jump_pct merit_mean merit_zero merit_sd promo_rate promo_raise
promo_sd move_rate move_raise move_sd move_floor layoff out_median out_logsd reemp_mean reemp_sd crash_link force_layoff_month force_layoff_len
ui_week ui_weeks cobra k401_pct match_pct k401_cap hsa_ee hsa_er hsa_cap other_check nc fund_check fund_target fund_start spend_now spend_level
spend_logsd spend_block rent util rent_growth policy transfer transfer_index save_share buffer apr card_limit cash_start card_start big_sell
big_trim_at big_trim_to big_dead big_plan big_sold_cost loss_cf big_basis_x cg drag beta_big vol_big beta_theme vol_theme beta_co vol_co mkt_vol goal
lump_month lump
""".split()
)
EVENTS = {"crash_month": -1.0, "crash_pct": 0.35, "cost_month": -1.0, "cost": 0.0}
LISTS = {"opening": SLEEVES, "beta": SLEEVES, "vol": SLEEVES, "split": OPEN_SLEEVES, "first_rent": 3, "first_util": 3}
WEEKS = ("weekly_now", "weekly_before")
MIN_WEEKS = 8
KINDS = ("spending", "income")
NOT_LOADED = "Your income, spending and card numbers are not loaded on the desk yet."
NO_GOAL = "The flight plan does not carry a birth date and a goal age yet."
NO_HISTORY = "The market history is not loaded yet. It comes with the nightly run."
OLD = "These numbers are from {day}. A fresh set makes the answer current."


class HouseholdError(ValueError):
    pass


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise HouseholdError(f"{where} must be a number.")
    return float(value)


def _numbers(body: dict, key: str, count: int | None = None, least: int = 1) -> list[float]:
    found = body.get(key)
    if not isinstance(found, list) or (len(found) != count if count else len(found) < least):
        raise HouseholdError(f"{key} must be a list of {count or f'at least {least}'} numbers.")
    return [_number(v, key) for v in found]


def _day(value: object, where: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise HouseholdError(f"{where} must be a date like 2027-01-15.") from None


# ---- The file ----


def check(body: object) -> dict:
    if not isinstance(body, dict):
        raise HouseholdError("The file must be one JSON object.")
    if _day(body.get("first_check"), "first_check")[5:7] != "01":
        raise HouseholdError("first_check must be the first payday of a January. The model's year starts there.")
    values = body.get("values") if isinstance(body.get("values"), dict) else {}
    lacks = [k for k in KEYS if k not in values]
    if lacks:
        raise HouseholdError(f"values lacks {', '.join(lacks)}.")
    plain = {k: _number(values[k].get("value") if isinstance(values[k], dict) else values[k], f"values.{k}") for k in KEYS}
    out = {"written": _day(body.get("written"), "written"), "first_check": _day(body.get("first_check"), "first_check"), "values": EVENTS | plain}
    out |= {k: _numbers(body, k, n) for k, n in LISTS.items()} | {k: _numbers(body, k, least=MIN_WEEKS) for k in WEEKS}
    if abs(sum(out["split"]) - 1) > 0.001 or min(out["split"]) < 0:
        raise HouseholdError("split must add up to 1.")
    if any(min(out[k]) < 0 or sum(out[k]) <= 0 for k in WEEKS):
        raise HouseholdError("The weekly spending lists must hold amounts above zero.")
    cases = body.get("cases") if isinstance(body.get("cases"), dict) else {}
    out["cases"] = {kind: _cases(cases.get(kind), kind) for kind in KINDS}
    return out


def _cases(raw: object, kind: str) -> list[dict]:
    out = []
    for key, case in (raw if isinstance(raw, dict) else {}).items():
        if not isinstance(case, dict):
            raise HouseholdError(f"cases.{kind}.{key} must be an object.")
        name = case.get("name") if isinstance(case.get("name"), str) else str(key).replace("_", " ")
        odd = [k for k in case if k != "name" and k not in KEYS and k not in EVENTS]
        if odd:
            raise HouseholdError(f"cases.{kind}.{key} has unknown values: {', '.join(odd)}.")
        out.append({"key": str(key), "name": name[:80], "over": {k: _number(v, f"cases.{kind}.{key}.{k}") for k, v in case.items() if k != "name"}})
    return out


def save(cfg: Config, body: object, *, now: datetime | None = None) -> dict:
    if len(json.dumps(body)) > MAX_BYTES:
        raise HouseholdError("The file is too large.")
    clean = check(body)
    stamp = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    cfg.desk_db.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(cfg.desk_db)
    try:
        with conn:
            conn.execute(f"CREATE TABLE IF NOT EXISTS {TABLE} (version INTEGER PRIMARY KEY, saved_at TEXT NOT NULL, body TEXT NOT NULL)")
            version = conn.execute(f"INSERT INTO {TABLE} (saved_at, body) VALUES (?, ?)", (stamp, json.dumps(clean))).lastrowid
            conn.execute(f"DELETE FROM {TABLE} WHERE version <= ?", (version - KEEP,))
    finally:
        conn.close()
    return {"ok": True, "version": version, "saved_at": stamp, "written": clean["written"]}


def undo(cfg: Config) -> dict | None:
    if not cfg.desk_db.exists():
        return None
    conn = connect(cfg.desk_db)
    try:
        newest = load(conn)
        if newest is None:
            return None
        with conn:
            conn.execute(f"DELETE FROM {TABLE} WHERE version=?", (newest["version"],))
        left = load(conn)
    finally:
        conn.close()
    return {"ok": True, "removed": newest["version"], "serving": left and {k: left[k] for k in ("version", "saved_at", "written")}}


def load(conn: sqlite3.Connection) -> dict | None:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (TABLE,)).fetchone() is None:
        return None
    row = conn.execute(f"SELECT version, saved_at, body FROM {TABLE} ORDER BY version DESC LIMIT 1").fetchone()
    return {"version": row[0], "saved_at": row[1]} | json.loads(row[2]) if row else None


# ---- What the page's loop takes ----


def paychecks(first: str, months: int = MONTHS) -> tuple[str, list[int]]:
    day = date.fromisoformat(first)
    year, month, out = day.year, day.month, [0] * months
    while (at := (day.year - year) * 12 + day.month - month) < months:
        out[at] += 1
        day += timedelta(days=14)
    return f"{year}-{month:02d}", out


def _even(weeks: list[float]) -> list[float]:
    mean = sum(weeks) / len(weeks)
    return [round(w / mean, 6) for w in weeks]


def _goal(plan: dict | None, starts: str) -> dict | None:
    sim = fiplan.settings(plan) if plan else {}
    if not sim.get("born") or not sim.get("goal_age"):
        return None
    begun, born = date.fromisoformat(f"{starts}-01"), date.fromisoformat(sim["born"])
    age = (begun.year - born.year) * 12 + begun.month - born.month
    mark = int(sim["goal_age"] * 12) - age
    return {"mark": mark, "age_months": age, "target": sim.get("target")} if 0 < mark < MONTHS else None


def build(kept: dict | None, plan: dict | None, history: list[tuple[str, float, float]], today: str) -> dict:
    out = {"status": "not_ready", "note": None, "as_of": None}
    if kept is None:
        return out | {"note": NOT_LOADED}
    starts, checks = paychecks(kept["first_check"])
    goal = _goal(plan, starts)
    if goal is None:
        return out | {"note": NO_GOAL}
    market = whatif.market(history, 100 * kept["values"]["infl"], SINCE)
    if market is None:
        return out | {"note": NO_HISTORY}
    us = market["months"]
    late = (date.fromisoformat(today) - date.fromisoformat(kept["written"])).days > OLD_DAYS
    data = {
        "us": us,
        "geo": math.exp(12 / len(us) * sum(math.log1p(r) for r in us)) - 1,
        "now": _even(kept["weekly_now"]),
        "old": _even(kept["weekly_before"]),
        "checks": checks,
        "first": kept["first_rent"] + kept["first_util"],
        "params": EVENTS | kept["values"] | ({"goal": goal["target"]} if goal["target"] else {}),
        "mark": goal["mark"],
        "age_months": goal["age_months"],
    }
    return out | {
        "status": "ok",
        "note": OLD.format(day=kept["written"]) if late else None,
        "as_of": kept["written"],
        "version": kept["version"],
        "starts": starts,
        "market": {"from": market["from"], "to": market["to"]},
        "cases": kept["cases"],
        "data": data | {k: kept[k] for k in ("opening", "split", "beta", "vol")},
    }


def view(cfg: Config, *, today: str | None = None) -> dict:
    from desk.engine import flight

    day = today or et_day()
    if not cfg.desk_db.exists():
        return build(None, None, [], day)
    conn = connect(cfg.desk_db, readonly=True)
    try:
        return build(load(conn), flight.plan(cfg), fi.monthly_history(conn), day)
    finally:
        conn.close()
