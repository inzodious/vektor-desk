import json
import sqlite3
from datetime import UTC, date, datetime, time

from desk.config import Config
from desk.db import connect
from desk.engine import caps, fiplan
from desk.engine.tax import realized

VALUE_MAX = 40
NEAR_PTS = 3.0
NEAR_PCT = 15.0
SHARE_ROOM = 0.01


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
        room = float(expect["within_usd"]) if isinstance(expect.get("within_usd"), int | float) else abs(want) * NEAR_PCT / 100
        passed = abs(total - want) <= room
    return {"value": f"{year} realized {_usd(total)}"[:VALUE_MAX], "passed": passed, "as_of": day or today}


JUDGES = {"positions": _positions, "realized gains": _realized}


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
    fn = JUDGES.get(str(checkpoint.get("source") or "").strip().lower())
    if fn is None:
        return None
    the_plan = the_plan if the_plan is not None else plan(cfg)
    if fn is _positions and not the_plan:
        return None
    return fn(cfg, the_plan, checkpoint, datetime.combine(today, time(12), tzinfo=UTC))
