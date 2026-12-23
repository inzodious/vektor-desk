import json
import math
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from statistics import median

from desk.config import Config
from desk.db import connect
from desk.engine import backfill, catalog, gate
from desk.engine.lane import drawdown_pct, entry_session
from desk.engine.market import session_day

TABLE = "paper_lists"
KIND = "list"
ROLE = "paper"
BENCHMARK = "IVV"
COST = 0.0015
HOLD_MONTHS = 36
MAX_HOLD = 120
MAX_NAMES = 60
MAX_BYTES = 64 * 1024
TEXT_MAX = 400
ENTRY_DAYS = 10
QUIET_DAYS = 10
YEAR = 252
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SYMBOL = re.compile(r"^[A-Z][A-Z0-9]{0,5}(\.[A-Z0-9]{1,2})?$")
EMPTY = "No list of picks is on paper yet."
STARTED = "This list has started, so its names are fixed. Save new picks as a new list."
KEPT = "This list has started, so its record stays."
WAITING, HELD, STOPPED = "waiting for prices", "held", "stopped trading"


class ListError(ValueError):
    pass


# ---- The list as it is loaded ----


def _text(body: dict, key: str, most: int = TEXT_MAX) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > most:
        raise ListError(f"{key} must be text of at most {most} characters.")
    return value.strip() or None


def _names(raw: object, key: str) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, list):
        raise ListError(f"{key} must be a list of tickers.")
    out: dict[str, str] = {}
    for item in raw:
        entry = item if isinstance(item, dict) else {"symbol": item}
        symbol = str(entry.get("symbol") or "").strip().upper().replace("/", ".").replace("-", ".")
        if not SYMBOL.match(symbol):
            raise ListError(f"{key} holds something that is not a ticker: {str(entry.get('symbol'))[:20]!r}.")
        if symbol in out:
            raise ListError(f"{key} names {symbol} twice.")
        out[symbol] = str(entry.get("name") or symbol)[:80]
    return out


def _tested(raw: object) -> dict | None:
    if raw is None:
        return None
    keys = ("from", "to", "ahead_pts", "t")
    if not isinstance(raw, dict) or any(not isinstance(raw.get(k), int | float) or isinstance(raw.get(k), bool) for k in keys):
        raise ListError("tested needs from, to, ahead_pts and t as numbers.")
    return {k: raw[k] for k in keys}


def check(body: object) -> dict:
    if not isinstance(body, dict):
        raise ListError("The file must be one JSON object.")
    list_id = str(body.get("id") or "")
    if not SLUG.match(list_id) or len(list_id) > 40:
        raise ListError("id must be a short name in small letters, digits and dashes.")
    name = _text(body, "name", 60)
    if not name:
        raise ListError("name is missing.")
    symbols = _names(body.get("symbols"), "symbols")
    if not 2 <= len(symbols) <= MAX_NAMES:
        raise ListError(f"symbols needs 2 to {MAX_NAMES} tickers.")
    if BENCHMARK in symbols:
        raise ListError(f"symbols holds {BENCHMARK}, which the list is measured against.")
    months = body.get("hold_months", HOLD_MONTHS)
    if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= MAX_HOLD:
        raise ListError(f"hold_months must be a whole number from 1 to {MAX_HOLD}.")
    try:
        picked = date.fromisoformat(str(body.get("picked"))).isoformat()
    except ValueError as e:
        raise ListError("picked must be the date of the closes the list was made from.") from e
    return {
        "id": list_id,
        "name": name,
        "family": _text(body, "family", 40) or list_id,
        "rule": _text(body, "rule"),
        "picked": picked,
        "hold_months": months,
        "symbols": symbols,
        "gates": _names(body.get("gates"), "gates"),
        "left_out": _text(body, "left_out"),
        "tested": _tested(body.get("tested")),
    }


# ---- Store ----


def _has(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone() is not None


def lists(conn: sqlite3.Connection | None) -> list[dict]:
    if conn is None or not _has(conn, TABLE):
        return []
    rows = conn.execute(f"SELECT id, saved_at, body FROM {TABLE} ORDER BY saved_at, id")
    return [json.loads(r[2]) | {"id": r[0], "saved_at": r[1]} for r in rows]


def ids(conn: sqlite3.Connection | None) -> set[str]:
    return {r["id"] for r in lists(conn)}


def start_day(row: dict) -> str:
    return entry_session(datetime.fromisoformat(row["saved_at"])).isoformat()


def has_started(row: dict, now: datetime) -> bool:
    return session_day(now) >= start_day(row)


def save(cfg: Config, body: object, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    if len(json.dumps(body)) > MAX_BYTES:
        raise ListError("The file is too large.")
    clean = check(body)
    cfg.desk_db.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(cfg.desk_db)
    try:
        old = next((r for r in lists(conn) if r["id"] == clean["id"]), None)
        started = old is not None and has_started(old, now)
        if started and (list(old["symbols"]) != list(clean["symbols"]) or old["hold_months"] != clean["hold_months"]):
            raise ListError(STARTED)
        if old is None and _has(conn, "paper_portfolios") and conn.execute("SELECT 1 FROM paper_portfolios WHERE strategy_id=?", (clean["id"],)).fetchone():
            raise ListError("Another paper strategy already uses this id.")
        stamp = old["saved_at"] if started else now.isoformat(timespec="seconds")
        with conn:
            conn.execute(f"CREATE TABLE IF NOT EXISTS {TABLE} (id TEXT PRIMARY KEY, saved_at TEXT NOT NULL, body TEXT NOT NULL)")
            conn.execute(f"INSERT OR REPLACE INTO {TABLE} VALUES (?, ?, ?)", (clean["id"], stamp, json.dumps(clean)))
        if _has(conn, "market_symbols"):
            backfill.add_symbols(conn, clean["symbols"], ROLE, now=now)
    finally:
        conn.close()
    return {"ok": True, "id": clean["id"], "names": len(clean["symbols"]), "starts": start_day({"saved_at": stamp})}


def remove(cfg: Config, list_id: str, *, now: datetime | None = None) -> dict | None:
    if not cfg.desk_db.exists():
        return None
    conn = connect(cfg.desk_db)
    try:
        row = next((r for r in lists(conn) if r["id"] == list_id), None)
        if row is None:
            return None
        if has_started(row, now or datetime.now(UTC)):
            raise ListError(KEPT)
        with conn:
            conn.execute(f"DELETE FROM {TABLE} WHERE id=?", (list_id,))
            for table in ("paper_portfolios", "paper_positions", "paper_ledger_daily"):
                if _has(conn, table):
                    conn.execute(f"DELETE FROM {table} WHERE strategy_id=?", (list_id,))
    finally:
        conn.close()
    return {"ok": True, "removed": list_id}


# ---- The record: equal parts, bought once, held ----


def end_day(start: str, months: int) -> str:
    d = date.fromisoformat(start)
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    after = date(y + (m == 11), (m + 1) % 12 + 1, 1)
    return min(date(y, m + 1, 1) + timedelta(days=d.day - 1), after - timedelta(days=1)).isoformat()


def _gap(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _entry(bars: dict[str, float], start: str) -> str | None:
    first = min((d for d in bars if d >= start), default=None)
    return first if first and _gap(start, first) <= ENTRY_DAYS else None


def _name_row(symbol: str, name: str, state: str, growth: float | None, ref: float) -> dict:
    own = (growth - 1) * 100 if growth is not None else None
    return {"symbol": symbol, "name": name, "state": state, "return_pct": own, "ahead_pts": own - ref if own is not None else None, "growth": growth or 1.0}


def track(conn: sqlite3.Connection, row: dict) -> dict:
    start = start_day(row)
    end = end_day(start, row["hold_months"])
    bench = {d: p for d, p in catalog.adjusted_closes(conn, BENCHMARK) if start <= d <= end}
    names = {s: dict(catalog.adjusted_closes(conn, s)) for s in row["symbols"]}
    entry = {s: _entry(bars, start) for s, bars in names.items()}
    out = {"start": start, "end": end, "days": [], "values": [], "bench": [], "rows": []}
    newest = max(bench, default=None)
    if start not in bench:
        return out | {"rows": [_name_row(s, n, WAITING, None, 0.0) for s, n in row["symbols"].items()]}
    last = {s: max(d for d in bars if d <= end) for s, bars in names.items() if entry[s]}
    quiet = {s for s, d in last.items() if _gap(d, newest) > QUIET_DAYS}
    as_of = min([newest] + [d for s, d in last.items() if s not in quiet])
    days = sorted(d for d in bench if d <= as_of)
    growth = dict.fromkeys(names, 1.0)
    for day in days:
        for s, bars in names.items():
            if entry[s] and day in bars and day >= entry[s]:
                growth[s] = bars[day] / bars[entry[s]]
        out["days"].append(day)
        out["values"].append(sum(growth.values()) / len(growth) * (1.0 if day == start else 1 - COST))
        out["bench"].append(bench[day] / bench[start])
    ref = (out["bench"][-1] - 1) * 100
    for s, name in row["symbols"].items():
        state = WAITING if not entry[s] else STOPPED if s in quiet else HELD
        out["rows"].append(_name_row(s, name, state, growth[s] if entry[s] else None, ref))
    out["rows"].sort(key=lambda r: (r["return_pct"] is None, -(r["return_pct"] or 0.0), r["symbol"]))
    return out


# ---- Paper record beside the other strategies ----


def _r(v: float | None, n: int = 4) -> float | None:
    return round(v, n) if v is not None else None


def to_prove(row: dict, tracking_pct: float | None, families: dict[str, int]) -> float | None:
    if not tracking_pct:
        return None
    k = families.get(row["family"], 1)
    z = gate.N.inv_cdf((1 - gate.LUCK_BAR) ** (1 / k))
    return round(z * tracking_pct * math.sqrt(row["hold_months"] / 12), 1)


def rebuild(conn: sqlite3.Connection, sleeve: float, *, now: datetime | None = None) -> list[dict]:
    found = lists(conn)
    if not found:
        return []
    now = now or datetime.now(UTC)
    today = session_day(now)
    families: dict[str, int] = {}
    backfill.add_symbols(conn, sorted({s for row in found for s in row["symbols"]}), ROLE, now=now)
    for row in found:
        families[row["family"]] = families.get(row["family"], 0) + 1
    out = []
    for row in found:
        t = track(conn, row)
        days, values = t["days"], t["values"]
        done = bool(days) and days[-1] >= backfill.last_trading_day(date.fromisoformat(t["end"])).isoformat()
        measured = gate.measure(values, t["bench"], families[row["family"]]) or {}
        own = (values[-1] - 1) * 100 if days else None
        ref = (t["bench"][-1] - 1) * 100 if days else None
        moved = len(days) > 1
        held = [r for r in t["rows"] if r["return_pct"] is not None]
        lead = own - ref if moved else None
        summary = {
            "kind": KIND,
            "rule": row["rule"],
            "picked": row["picked"],
            "ends": t["end"],
            "hold_months": row["hold_months"],
            "names": len(row["symbols"]),
            "names_ahead": sum(1 for r in held if r["ahead_pts"] > 0) if moved else None,
            "typical_pct": _r(median(r["return_pct"] for r in held)) if moved and held else None,
            "waiting": sorted(r["symbol"] for r in t["rows"] if r["state"] == WAITING),
            "stopped": sorted(r["symbol"] for r in t["rows"] if r["state"] == STOPPED),
            "left_out": row["left_out"],
            "tested": row["tested"],
            "to_prove_pts": to_prove(row, measured.get("tracking_error_pct") if measured.get("obs", 0) >= gate.MIN_OBS else None, families),
            "cost_pct": COST * 100,
            "benchmark": BENCHMARK,
            "benchmark_return_pct": _r(ref),
            "mdd_pct": drawdown_pct(values) if days else 0.0,
            "forward_only": True,
            "gate": {k: measured.get(k) for k in ("luck", "luck_alone", "score", "tracking_error_pct", "band_pts", "retire_pts")}
            | {
                "luck_bar": gate.LUCK_BAR,
                "family_size": families[row["family"]],
                "obs": measured.get("obs", 0),
                "bars": False,
                "checkpoints": 0,
                "verdict": None,
                "next_checkpoint": None if done else {"day": _gap(t["start"], t["end"]), "on": t["end"]},
            },
        }
        as_of = days[-1] if days else today
        key = (row["id"], 1)
        part = sleeve / len(row["symbols"])
        raw = {
            s: conn.execute("SELECT close FROM price_bars WHERE symbol=? AND date<=? ORDER BY date DESC LIMIT 1", (s, as_of)).fetchone() for s in row["symbols"]
        }
        positions = [
            (*key, as_of, r["symbol"], round(part * r["growth"] / raw[r["symbol"]][0], 6), round(part * r["growth"], 2))
            for r in t["rows"]
            if r["state"] == HELD and raw[r["symbol"]]
        ]
        with conn:
            conn.execute("DELETE FROM paper_positions WHERE strategy_id=?", (row["id"],))
            conn.execute("DELETE FROM paper_ledger_daily WHERE strategy_id=?", (row["id"],))
            conn.executemany("INSERT INTO paper_positions VALUES (?, ?, ?, ?, ?, ?)", positions if not done else [])
            conn.executemany(
                "INSERT INTO paper_ledger_daily VALUES (?, ?, ?, 0, ?, ?)",
                [(*key, d, round(v * sleeve, 4), round(v * sleeve, 4)) for d, v in zip(days, values, strict=True)],
            )
            conn.execute(
                "INSERT OR REPLACE INTO paper_portfolios VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    *key,
                    row["name"],
                    t["start"],
                    as_of,
                    max(0, _gap(t["start"], as_of)),
                    round((values[-1] if days else 1.0) * sleeve, 2),
                    _r(own) if moved else None,
                    _r(lead),
                    "retired" if done else "paper",
                    json.dumps(summary),
                ),
            )
        out.append({"id": row["id"], "started": t["start"], "as_of": as_of, "names": len(row["symbols"]), "waiting": len(summary["waiting"])})
    return out


# ---- What the page asks for ----


def gate_names(conn: sqlite3.Connection | None) -> dict[str, str]:
    found = lists(conn)
    return found[-1]["gates"] if found else {}


def view(cfg: Config) -> dict:
    conn = connect(cfg.desk_db, readonly=True) if cfg.desk_db.exists() else None
    try:
        rows = []
        for row in lists(conn):
            t = track(conn, row)
            rec = conn.execute("SELECT * FROM paper_portfolios WHERE strategy_id=?", (row["id"],)).fetchone() if _has(conn, "paper_portfolios") else None
            summary = json.loads(rec["summary"]) if rec else {}
            rows.append(
                {k: row[k] for k in ("id", "name", "family", "rule", "picked", "hold_months", "left_out", "tested", "saved_at")}
                | {
                    "starts": t["start"],
                    "ends": t["end"],
                    "as_of": t["days"][-1] if t["days"] else None,
                    "return_pct": rec["return_pct"] if rec else None,
                    "excess_pts": rec["excess_pts"] if rec else None,
                    "benchmark": BENCHMARK,
                    "benchmark_return_pct": summary.get("benchmark_return_pct"),
                    "names_ahead": summary.get("names_ahead"),
                    "typical_pct": summary.get("typical_pct"),
                    "to_prove_pts": summary.get("to_prove_pts"),
                    "rows": [{k: _r(v) if isinstance(v, float) else v for k, v in r.items() if k != "growth"} for r in t["rows"]],
                }
            )
        return {"lists": rows[::-1], "note": None if rows else EMPTY}
    finally:
        if conn is not None:
            conn.close()
