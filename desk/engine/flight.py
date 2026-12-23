import json
import sqlite3
from datetime import UTC, date, datetime, time, timedelta

from desk.config import Config
from desk.db import connect
from desk.engine import caps, fiplan, slot
from desk.engine.fi import add_months, months_between
from desk.engine.gate import PAPER_DAYS
from desk.engine.leaderboard import MIN_DAYS
from desk.engine.market import et_day, last_trading_day
from desk.engine.tax import realized

VALUE_MAX = 40
NEAR_PTS = 3.0
NEAR_PCT = 15.0
SHARE_ROOM = 0.01
LAB_WORDS = ("sector", "momentum")
DEPOSIT_GRACE = 3
FLAT_ROOM_PCT = 2.0


def plan(cfg: Config) -> dict | None:
    from desk.decisions import flightplan

    try:
        loaded = flightplan.load(cfg)
    except (OSError, ValueError, sqlite3.Error):
        return None
    return loaded if isinstance(loaded, dict) else None


# ---- Checkpoints the desk can read ----


def _said(parts: list[tuple[bool, str]]) -> str:
    ordered = [text for ok, text in parts if not ok] + [text for ok, text in parts if ok]
    out = ""
    for text in ordered:
        longer = f"{out}, {text}" if out else text
        if len(longer) > VALUE_MAX:
            break
        out = longer
    return out or ordered[0][:VALUE_MAX]


def _usd(v: float) -> str:
    return f"-${-v:,.0f}" if v < 0 else f"${v:,.0f}"


def _near(got: float, want: float, within_pct: float) -> bool:
    return abs(got - want) <= abs(want) * within_pct / 100


def _positions(cfg: Config, the_plan: dict, checkpoint: dict, now: datetime) -> dict | None:
    rows, kinds, _, day, _ = caps.snapshot(cfg, now=now)
    mine, _ = caps.scope(rows, the_plan)
    view = caps.shares(mine, the_plan, kinds)
    if not mine or view["total"] <= 0:
        return None
    parts: list[tuple[bool, str]] = []
    star, cap, _ = caps.capped(the_plan)
    if star and cap is not None:
        symbol, share = caps.weight(view, star)
        parts.append((share <= cap, f"{symbol} {share:.1f}%"))
    expect = checkpoint.get("expect") if isinstance(checkpoint.get("expect"), dict) else {}
    within = float(expect.get("within_pct") or NEAR_PCT)
    for symbol, want in (expect.get("shares") or {}).items():
        held = sum(n for s, n in view["units"].items() if caps.norm(s) == caps.norm(symbol))
        parts.append((abs(held - float(want)) <= SHARE_ROOM, f"{symbol} {held:g} sh"))
    for symbol, want in (expect.get("value_usd") or {}).items():
        held = sum(v for s, v in view["held"].items() if caps.norm(s) == caps.norm(symbol))
        parts.append((_near(held, float(want), within), f"{symbol} {_usd(held)}"))
    if isinstance(expect.get("cash_usd"), int | float):
        parts.append((_near(view["cash"], float(expect["cash_usd"]), within), f"cash {_usd(view['cash'])}"))
    if not expect:
        wanted = {b["key"]: b.get("after_december") for b in the_plan.get("buckets") or [] if isinstance(b, dict)}
        for b in view["buckets"]:
            want = wanted.get(b["key"])
            if isinstance(want, int | float) and b["share_pct"] is not None:
                parts.append((abs(b["share_pct"] - want) <= NEAR_PTS, f"{b['key']} {b['share_pct']:.1f}%"))
    if not parts:
        return None
    return {"value": _said(parts), "passed": all(ok for ok, _ in parts), "as_of": day}


def _realized(cfg: Config, the_plan: dict | None, checkpoint: dict, now: datetime) -> dict | None:
    _, _, sold, day, today = caps.snapshot(cfg, now=now)
    stamp = str(checkpoint.get("date") or "")[:4]
    year = int(stamp) if stamp.isdigit() else int(today[:4])
    got = realized(sold, year)
    if not got["rows"] and not got["unknown"]:
        return None
    total = got["st"] + got["lt"]
    expect = checkpoint.get("expect") if isinstance(checkpoint.get("expect"), dict) else {}
    want = expect.get("realized_usd")
    passed = None
    if isinstance(want, int | float) and not got["unknown"]:
        pct = float(expect["within_pct"]) if isinstance(expect.get("within_pct"), int | float) else NEAR_PCT
        room = float(expect["within_usd"]) if isinstance(expect.get("within_usd"), int | float) else abs(want) * pct / 100
        passed = abs(total - want) <= room
    return {"value": f"{year} realized {_usd(total)}"[:VALUE_MAX], "passed": passed, "as_of": day or today}


def _filing(cfg: Config, the_plan: dict | None, checkpoint: dict, now: datetime) -> dict | None:
    expect = checkpoint.get("expect") if isinstance(checkpoint.get("expect"), dict) else {}
    want, text = caps.norm(expect.get("symbol")), caps.norm(f"{checkpoint.get('key')} {checkpoint.get('name')}")
    found = [f for f in slot.floors(the_plan or {}) if caps.norm(f["symbol"]) == want or (not want and caps.norm(f["symbol"]) in text)]
    if len(found) > 1:
        found = [f for f in found if f"Q{f['quarter']}" in text] or found[:1]
    if not found:
        return None
    desk = connect(cfg.desk_db, readonly=True) if cfg.desk_db.exists() else None
    try:
        got = slot.floor_reading(desk, found[0], str((the_plan or {}).get("written") or "")[:10] or None)
    finally:
        if desk is not None:
            desk.close()
    name = f"{got['symbol']} Q{got['quarter']} revenue"
    if got["status"] == "waiting":
        return {"value": f"{name} not filed yet"[:VALUE_MAX], "passed": None, "as_of": et_day(now)}
    return {"value": f"{name} ${got['revenue_musd']:,.1f}M"[:VALUE_MAX], "passed": got["status"] == "pass", "as_of": got["filed"] or got["period_end"]}


def _lab(cfg: Config, the_plan: dict | None, checkpoint: dict, now: datetime) -> dict | None:
    if not cfg.desk_db.exists():
        return None
    desk = connect(cfg.desk_db, readonly=True)
    try:
        if desk.execute("SELECT 1 FROM sqlite_master WHERE name='paper_portfolios'").fetchone() is None:
            return None
        rows = [dict(r) for r in desk.execute("SELECT * FROM paper_portfolios")]
    finally:
        desk.close()
    named = checkpoint.get("strategy")
    ids = {str(named)} if isinstance(named, str) else {str(i) for i in named} if isinstance(named, list) else set()
    if ids:
        rows = [r for r in rows if r["strategy_id"] in ids]
    else:
        rows = [r for r in rows if all(w in f"{r['strategy_id']} {r['title'] or ''}".lower().replace("-", " ") for w in LAB_WORDS)]
    rows = [r for r in rows if r["excess_pts"] is not None]
    if not rows:
        return None
    pick = max([r for r in rows if r["status"] != "retired"] or rows, key=lambda r: (r["days"], r["excess_pts"], r["strategy_id"]))
    bench = json.loads(pick["summary"] or "{}").get("benchmark")
    if pick["days"] < PAPER_DAYS:
        tail = f"day {pick['days']} of {PAPER_DAYS}"
    else:
        tail = {"eligible": "past the gate", "retired": "retired"}.get(pick["status"], "not past luck")
    value = f"Paper {pick['excess_pts']:+.1f} pts vs {bench}, {tail}" if bench else ""
    if not value or len(value) > VALUE_MAX:
        value = f"Paper {pick['excess_pts']:+.1f} pts, {tail}"
    passed = None if pick["days"] < MIN_DAYS else pick["excess_pts"] > 0 and pick["status"] != "retired"
    return {"value": value[:VALUE_MAX], "passed": passed, "as_of": pick["as_of"]}


def _window(month: str) -> tuple[str, str]:
    first = date.fromisoformat(f"{month}-01")
    after = date.fromisoformat(add_months(first.isoformat(), 1))
    return (first + timedelta(days=DEPOSIT_GRACE)).isoformat(), (after + timedelta(days=DEPOSIT_GRACE)).isoformat()


def _deposits(cfg: Config, the_plan: dict | None, checkpoint: dict, now: datetime) -> dict | None:
    want = checkpoint["expect"]["deposit_usd_per_month"]
    rows, _, _, _, today = caps.snapshot(cfg, now=now)
    stamp = str(checkpoint.get("date") or "")[:7]
    month = stamp if len(stamp) == 7 and stamp[:4].isdigit() else today[:7]
    if not rows or not isinstance(want, int | float) or want <= 0:
        return None
    _, accounts = caps.scope(rows, the_plan or {})
    if not accounts:
        return None
    opens, closes = _window(month)
    desk = connect(cfg.desk_db, readonly=True)
    try:
        if desk.execute("SELECT 1 FROM sqlite_master WHERE name='cash_flows'").fetchone() is None:
            return None
        marks = ", ".join("?" * len(accounts))
        got = desk.execute(
            "SELECT coalesce(sum(amount), 0) FROM cash_flows WHERE external_portfolio=1 AND amount > 0 AND date >= ? AND date < ? AND date <= ? "
            f"AND account IN ({marks})",
            (opens, closes, today, *accounts),
        ).fetchone()[0]
    finally:
        desk.close()
    passed = True if got >= want - 0.5 else None if today < closes else False
    said = date.fromisoformat(f"{month}-01").strftime("%b")
    return {"value": f"{said} deposits {_usd(got)} of {_usd(want)}"[:VALUE_MAX], "passed": passed, "as_of": today}


def _flat(cfg: Config, the_plan: dict | None, checkpoint: dict, now: datetime) -> dict | None:
    expect = checkpoint["expect"]
    want = expect["total_usd_flat_market"]
    if not cfg.desk_db.exists() or not isinstance(want, int | float) or want <= 0:
        return None
    desk = connect(cfg.desk_db, readonly=True)
    try:
        tables = {r[0] for r in desk.execute("SELECT name FROM sqlite_master WHERE name IN ('engine_views', 'cash_flows')")}
        row = desk.execute("SELECT body FROM engine_views WHERE name=?", (fiplan.NAME,)).fetchone() if "engine_views" in tables else None
        bal = json.loads(row[0]).get("balance") if row else None
        if not bal or not bal.get("accounts") or "cash_flows" not in tables:
            return None
        marks = ", ".join("?" * len(bal["accounts"]))
        put_in = desk.execute(
            f"SELECT coalesce(sum(amount), 0) FROM cash_flows WHERE external_portfolio=1 AND date > ? AND date <= ? AND account IN ({marks})",
            (bal["counted_from"], bal["date"], *bal["accounts"]),
        ).fetchone()[0]
    finally:
        desk.close()
    flat = bal["start_value"] + put_in + sum(a["usd"] for a in bal["assumed"])
    room = float(expect["within_pct"]) if isinstance(expect.get("within_pct"), int | float) else FLAT_ROOM_PCT
    reached = flat >= want * (1 - room / 100)
    due = str(checkpoint.get("date") or "")[:10]
    passed = True if reached else None if due and et_day(now) < due else False
    return {"value": f"Flat market {_usd(flat)} of {_usd(want)}"[:VALUE_MAX], "passed": passed, "as_of": bal["date"]}


JUDGES = {"positions": _positions, "realized gains": _realized, "filing": _filing, "desk lab": _lab}
EXPECTS = {"deposit_usd_per_month": _deposits, "total_usd_flat_market": _flat}
FROM_BROKER = (_positions, _realized, _deposits, _flat)


# ---- A miss needs a broker read that reaches the day ----


def _broker_day(cfg: Config) -> str | None:
    desk = connect(cfg.desk_db, readonly=True)
    try:
        return desk.execute("SELECT max(date) FROM holdings_daily WHERE source='snapshot'").fetchone()[0]
    finally:
        desk.close()


def _unread(cfg: Config, fn, checkpoint: dict, today: date) -> dict | None:
    due = fiplan._day(checkpoint.get("date"))
    if due and fn is _deposits:
        due = _window(due[:7])[1]
    if not due or due > today.isoformat():
        return None
    last = _broker_day(cfg)
    if not last or last >= last_trading_day(date.fromisoformat(due)).isoformat():
        return None
    seen = date.fromisoformat(last)
    return {"value": f"Waiting for Fidelity data after {seen:%b} {seen.day}", "passed": None, "as_of": last}


# ---- The next planned transfer ----


def _last_paydays(the_plan: dict, since: str, months: int = 14) -> list[str]:
    person = the_plan.get("person") if isinstance(the_plan.get("person"), dict) else {}
    listed = sorted(d for d in (fiplan._day(x) for x in person.get("paydays") or []) if d)
    if not listed or not str(person.get("pay_cadence") or "").lower().startswith("biweekly"):
        return []
    end, day, days = add_months(since, months), date.fromisoformat(listed[-1]), list(listed)
    while day.isoformat() <= end:
        day += timedelta(days=fiplan.PAY_GAP)
        days.append(day.isoformat())
    return sorted({d[:7]: d for d in days}.values())[:-1]


def next_transfer(the_plan: dict | None, as_of: str) -> tuple[float | None, str | None] | None:
    money_in = (the_plan or {}).get("new_money")
    starts, amount = (fiplan._day(money_in.get("starts")), fiplan._num(money_in.get("per_month"))) if isinstance(money_in, dict) else (None, None)
    if not starts or not amount:
        return None
    since = max(starts, as_of)
    if since == starts:
        return amount, starts
    ahead = [d for d in _last_paydays(the_plan, starts, 14 + months_between(starts, since)) if d >= since]
    return amount, ahead[0] if ahead else None


# ---- The FI line in one sentence ----


def scenario_line(cfg: Config, today: date) -> str | None:
    if not cfg.desk_db.exists():
        return None
    desk = connect(cfg.desk_db, readonly=True)
    try:
        if desk.execute("SELECT 1 FROM sqlite_master WHERE name='engine_views'").fetchone() is None:
            return None
        row = desk.execute("SELECT body FROM engine_views WHERE name=?", (fiplan.NAME,)).fetchone()
    finally:
        desk.close()
    line = json.loads(row[0]).get("line") if row else None
    return str(line)[: fiplan.LINE_MAX] if line else None


def judge(cfg: Config, checkpoint: dict, today: date, *, the_plan: dict | None = None) -> dict | None:
    expect = checkpoint.get("expect") if isinstance(checkpoint.get("expect"), dict) else {}
    fn = next((f for key, f in EXPECTS.items() if key in expect), None) or JUDGES.get(str(checkpoint.get("source") or "").strip().lower())
    if fn is None:
        return None
    the_plan = the_plan if the_plan is not None else plan(cfg)
    if fn is _positions and not the_plan:
        return None
    got = fn(cfg, the_plan, checkpoint, datetime.combine(today, time(12), tzinfo=UTC))
    if got and got["passed"] is False and fn in FROM_BROKER:
        return _unread(cfg, fn, checkpoint, today) or got
    return got
