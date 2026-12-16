import re
import sqlite3
from datetime import date, datetime

from desk.config import Config
from desk.db import connect
from desk.engine import caps
from desk.engine.compare import price_book
from desk.engine.fi import add_months
from desk.engine.lots import current_lots
from desk.engine.risk import SP500
from desk.engine.shadows import TotalReturn

BEHIND_PTS = 10.0
AFTER_YEARS = 3.0
YEAR = 365.25
QUARTER_DAYS = 91.3
QUARTER_ROOM = 12
START_ROOM = 7
FLOOR_KEY = re.compile(r"^([a-z0-9.]+)_q([1-4])_revenue_floor_musd$")
ORDINAL = {1: "first", 2: "second", 3: "third", 4: "fourth"}
NO_PLAN = "No flight plan is loaded yet, so there is no company slot to follow."
NO_BUY = "The company slot has no purchase yet. The S&P 500 comparison starts with the first one."

# ---- What the plan says about the slot ----


def _num(v) -> float | None:
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def rule(plan: dict) -> dict:
    own = plan.get("slot") if isinstance(plan.get("slot"), dict) else {}
    split = (plan.get("new_money") or {}).get("split") if isinstance(plan.get("new_money"), dict) else {}
    behind, after = _num(own.get("behind_pts")), _num(own.get("after_years"))
    return {
        "from": str(own.get("from") or plan.get("written") or "")[:10] or None,
        "behind_pts": behind if behind is not None else BEHIND_PTS,
        "after_years": after if after is not None else AFTER_YEARS,
        "per_paycheck_usd": _num((split or {}).get("company_slot")),
    }


def member(plan: dict, kinds: dict[str, str]):
    berkshire = str((plan.get("berkshire") or {}).get("symbol") or "")
    home = next(
        (b for b in plan.get("buckets") or [] if isinstance(b, dict) and any(caps.norm(s) == caps.norm(berkshire) for s in b.get("symbols") or [])), None
    )
    companies = {caps.norm(s) for s in (home or {}).get("symbols") or []}
    watch = {caps.norm(w.get("symbol")) for w in plan.get("watchlist") or [] if isinstance(w, dict)}
    elsewhere = {caps.norm(s) for b in plan.get("buckets") or [] if isinstance(b, dict) and b is not home for s in b.get("symbols") or []}
    stocks = {caps.norm(s) for s, k in kinds.items() if k == "stock"}

    def inside(symbol: str) -> bool:
        n = caps.norm(symbol)
        if not n or n == caps.norm(berkshire) or n in elsewhere:
            return False
        return n in companies or n in watch or n in stocks

    return inside


# ---- Every slot purchase against the same dollars in the S&P 500 ----


def lot_cost(lot: dict) -> float | None:
    if _num(lot.get("cost")) is not None:
        return float(lot["cost"])
    each = _num(lot.get("cost_per_share"))
    return each * float(lot["shares"]) if each is not None and lot.get("shares") else None


def grown(tr: TotalReturn, symbol: str, start: str, end: str) -> float | None:
    first = tr.starts(symbol)
    a, b = (tr.price(symbol, start), tr.price(symbol, end)) if first and first <= start else (None, None)
    return b / a if a and b else None


def _pct(v: float | None) -> float | None:
    return round((v - 1) * 100, 2) if v is not None else None


def purchases(lots: list[dict], sold: list[dict], plan: dict, kinds: dict[str, str], accounts: set[str]) -> tuple[list[dict], int]:
    start, inside = rule(plan)["from"], member(plan, kinds)
    out, unplaced = [], 0
    for lot, closed in [(r, False) for r in lots] + [(r, True) for r in sold]:
        if not inside(lot["symbol"]) or (accounts and lot["account"] not in accounts):
            continue
        acquired, cost = str(lot.get("acquired") or "")[:10], lot_cost(lot)
        if not acquired or cost is None or cost <= 0:
            unplaced += not closed
            continue
        if start and acquired < start:
            continue
        end = str(lot.get("sold") or "")[:10] if closed else None
        result = _num(lot.get("proceeds")) if closed else _num(lot.get("value"))
        out.append({"symbol": lot["symbol"], "account": lot["account"], "acquired": acquired, "sold": end, "cost": cost, "result": result})
    return sorted(out, key=lambda r: (r["acquired"], r["symbol"])), unplaced


def read(lots: list[dict], sold: list[dict], plan: dict | None, kinds: dict[str, str], tr: TotalReturn, day: str | None, today: str) -> dict:
    out = {"as_of": day, "today": today, "plan": None, "status": "not_ready", "verdict": None, "gap_pts": None, "line": None, "note": NO_PLAN}
    out |= {"first_purchase": None, "years": None, "review_on": None, "stops_new_money": False, "benchmark": None, "invested": None}
    out |= {"return_pct": None, "bench_return_pct": None, "symbols": [], "purchases": [], "notes": [], "rule": None}
    if not plan:
        return out
    terms = rule(plan)
    out |= {"plan": {"name": plan.get("plan"), "written": plan.get("written")}, "rule": terms, "note": None}
    _, accounts = caps.scope([{"account": a} for a in sorted({r["account"] for r in lots + sold})], plan)
    bought, unplaced = purchases(lots, sold, plan, kinds, set(accounts))
    if unplaced:
        out["notes"].append(
            f"{unplaced} company lot{'s have' if unplaced > 1 else ' has'} no purchase date or cost, so the desk cannot tell whether it belongs to the slot."
        )
    if not bought:
        return out | {"status": "empty", "verdict": "No purchase yet", "line": NO_BUY}
    first, end = bought[0]["acquired"], max(day or today, bought[-1]["acquired"])
    bench = next((s for s in SP500 if tr.starts(s) and tr.starts(s) <= first), None)
    rows, price_only = [], set()
    for b in bought:
        until = b["sold"] or end
        own = grown(tr, b["symbol"], b["acquired"], until)
        if own is None and b["result"] is not None:
            own = b["result"] / b["cost"]
            price_only.add(b["symbol"])
        base = grown(tr, bench, b["acquired"], until) if bench else None
        if own is None or base is None:
            out["notes"].append(f"{b['symbol']} bought {b['acquired']} has no price history yet, so it is left out of the comparison.")
            continue
        rows.append(b | {"until": until, "own": own, "base": base})
    if price_only:
        out["notes"].append(f"{', '.join(sorted(price_only))}: no dividend history, so the result is price only.")
    if not rows:
        return out | {"status": "waiting", "verdict": "Waiting for prices", "first_purchase": first, "line": "The slot's purchases have no price history yet."}
    invested = sum(r["cost"] for r in rows)
    own = sum(r["cost"] * r["own"] for r in rows) / invested
    base = sum(r["cost"] * r["base"] for r in rows) / invested
    gap = round((own - base) * 100, 2)
    years = (date.fromisoformat(end) - date.fromisoformat(first)).days / YEAR
    review_on = add_months(first, round(terms["after_years"] * 12))
    due = end >= review_on
    stop = due and gap <= -terms["behind_pts"]
    side = f"{abs(gap):.1f} points {'ahead of' if gap >= 0 else 'behind'} the S&P 500"
    span = f"{years:.1f} years" if years >= 1 else f"{max(0, round(years * 12))} months"
    if stop:
        status, verdict = "stop", "Stop new money"
        line = (
            f"The slot is {side} after {span}. Past {terms['behind_pts']:g} points behind after {terms['after_years']:g} years, the plan stops new money to it."
        )
    elif due:
        status, verdict = "ok", "Keeps its money"
        line = f"The slot is {side} after {span}, inside the plan's {terms['behind_pts']:g}-point limit."
    else:
        status, verdict = "early", "Ahead of the S&P 500" if gap >= 0 else "Behind the S&P 500"
        line = f"The slot is {side} after {span}. The plan's rule is read from {review_on}."
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["symbol"], []).append(r)
    symbols = []
    for s, rs in sorted(by.items()):
        cost = sum(r["cost"] for r in rs)
        a, b = sum(r["cost"] * r["own"] for r in rs) / cost, sum(r["cost"] * r["base"] for r in rs) / cost
        held = any(r["sold"] is None for r in rs)
        symbols.append(
            {
                "symbol": s,
                "first": rs[0]["acquired"],
                "cost": round(cost, 2),
                "held": held,
                "return_pct": _pct(a),
                "bench_return_pct": _pct(b),
                "gap_pts": round((a - b) * 100, 2),
            }
        )
    return out | {
        "status": status,
        "verdict": verdict,
        "gap_pts": gap,
        "line": line,
        "first_purchase": first,
        "years": round(years, 2),
        "review_on": review_on,
        "stops_new_money": stop,
        "benchmark": bench,
        "invested": round(invested, 2),
        "return_pct": _pct(own),
        "bench_return_pct": _pct(base),
        "symbols": symbols,
        "purchases": [
            {
                "symbol": r["symbol"],
                "acquired": r["acquired"],
                "sold": r["sold"],
                "cost": round(r["cost"], 2),
                "return_pct": _pct(r["own"]),
                "bench_return_pct": _pct(r["base"]),
                "gap_pts": round((r["own"] - r["base"]) * 100, 2),
            }
            for r in rows
        ],
    }


def view(cfg: Config, plan: dict | None, *, now: datetime | None = None) -> dict:
    _, kinds, sold, day, today = caps.snapshot(cfg, now=now)
    if not plan or not cfg.desk_db.exists():
        return read([], [], plan, kinds, TotalReturn({}), day, today)
    desk = connect(cfg.desk_db, readonly=True)
    try:
        lots = current_lots(desk)
        inside = member(plan, kinds)
        names = sorted({r["symbol"] for r in lots + sold if inside(r["symbol"])})
        tr = price_book(desk, names + list(SP500))
    finally:
        desk.close()
    return read(lots, sold, plan, kinds, tr, day, today)


# ---- A reported quarter's revenue against the plan's floor ----


def floors(plan: dict) -> list[dict]:
    rules = plan.get("breakthrough_rules") if isinstance(plan.get("breakthrough_rules"), dict) else {}
    out = []
    for key in sorted(rules):
        m = FLOOR_KEY.match(key)
        if m and _num(rules[key]) is not None:
            stem, q = m.group(1), int(m.group(2))
            out.append({"symbol": stem.upper(), "quarter": q, "floor_musd": float(rules[key]), "prior_musd": _num(rules.get(f"{stem}_q{q - 1}_revenue_musd"))})
    return out


def _span(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def quarters(conn: sqlite3.Connection, symbol: str, quarter: int) -> list[dict]:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='fundamentals'").fetchone() is None:
        return []
    newest: dict[tuple[str, str], tuple[str, float]] = {}
    for r in conn.execute(
        "SELECT start, period_end, filed, value FROM fundamentals WHERE symbol=? AND concept='revenue' AND start IS NOT NULL AND unit='USD'", (symbol,)
    ):
        key, filed = (r["start"], r["period_end"]), r["filed"] or ""
        if key not in newest or filed > newest[key][0]:
            newest[key] = (filed, r["value"])
    runs: dict[int, list[tuple[str, str, str, float]]] = {}
    for (start, end), (filed, value) in newest.items():
        n = round(_span(start, end) / QUARTER_DAYS)
        if 1 <= n <= 4 and abs(_span(start, end) - n * QUARTER_DAYS) <= QUARTER_ROOM:
            runs.setdefault(n, []).append((start, end, filed, value))
    out: dict[str, dict] = {}
    opens = [p[0] for n in (2, 3, 4) for p in runs.get(n, [])]
    for start, end, filed, value in runs.get(quarter, []):
        if quarter == 1:
            if any(min(_span(o, start) % YEAR, -_span(o, start) % YEAR) <= START_ROOM for o in opens):
                out[end] = {"period_end": end, "filed": filed or None, "revenue": value, "from": "the quarter as filed"}
            continue
        before = next((p for p in runs.get(quarter - 1, []) if abs(_span(p[0], start)) <= START_ROOM), None)
        if before:
            said = (
                f"{'the year' if quarter == 4 else 'the year to date'} less the first {'nine' if quarter == 4 else 'six' if quarter == 3 else 'three'} months"
            )
            out[end] = {"period_end": end, "filed": max(filed, before[2]) or None, "revenue": value - before[3], "from": said}
    for start, end, filed, value in runs.get(1, []) if quarter > 1 else []:
        if end not in out and any(
            abs(_span(y[1], end)) <= START_ROOM and round(_span(y[0], start) / QUARTER_DAYS) == quarter - 1 for y in runs.get(quarter, [])
        ):
            out[end] = {"period_end": end, "filed": filed or None, "revenue": value, "from": "the quarter as filed"}
    return [out[k] for k in sorted(out)]


def floor_reading(conn: sqlite3.Connection | None, floor: dict, since: str | None) -> dict:
    name = f"{floor['symbol']} {ORDINAL[floor['quarter']]}-quarter revenue"
    found = [q for q in quarters(conn, floor["symbol"], floor["quarter"]) if not since or q["period_end"] >= since] if conn is not None else []
    base = floor | {"status": "waiting", "verdict": "Not filed yet", "revenue_musd": None, "period_end": None, "filed": None, "from": None}
    if not found:
        return base | {"line": f"{name} is not in a filing the desk has read yet. The floor is ${floor['floor_musd']:g}M."}
    q = found[0]
    got = q["revenue"] / 1e6
    ok = got >= floor["floor_musd"]
    line = f"{name} was ${got:,.1f}M, {'at or above' if ok else 'under'} the plan's ${floor['floor_musd']:g}M floor."
    more = {"revenue_musd": round(got, 2), "period_end": q["period_end"], "filed": q["filed"], "from": q["from"]}
    return base | more | {"status": "pass" if ok else "fail", "verdict": "At or above the floor" if ok else "Under the floor", "line": line}


def floor_view(cfg: Config, plan: dict | None) -> dict:
    if not plan:
        return {"plan": None, "rows": [], "note": NO_PLAN}
    desk = connect(cfg.desk_db, readonly=True) if cfg.desk_db.exists() else None
    try:
        rows = [floor_reading(desk, f, str(plan.get("written") or "")[:10] or None) for f in floors(plan)]
    finally:
        if desk is not None:
            desk.close()
    return {"plan": {"name": plan.get("plan"), "written": plan.get("written")}, "rows": rows, "note": None}
