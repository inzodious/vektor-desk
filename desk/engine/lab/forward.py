import json
import sqlite3
from bisect import bisect_right
from datetime import date, datetime, timedelta
from pathlib import Path

from desk.config import Config
from desk.db import connect
from desk.engine import gate
from desk.engine.lab import shelf, stats
from desk.engine.lab.data import LabData, data_path, ledger_path
from desk.engine.lab.runner import HOLDOUT_YEARS, _shift, _stamp
from desk.engine.lab.sim import simulate
from desk.engine.lab.spec import SpecError, parse, resolve

PROOF_DAYS = 126
SINCE_DEFAULT = timedelta(hours=24)
STICK, WATCH, SWITCH = "stick", "watch", "switch"
WORDS_MAX = 200
LAG_DAYS = 7
BENCH_SAY = {shelf.SPY: "the S&P 500", shelf.PLAN: "your plan's mix", shelf.MARKET: "the US market", shelf.SMALL: "small caps"}
BENCH_SAY |= {shelf.ALL_FIVE: "holding all five themes"}
NOT_YET = "The daily track has no trading days yet; it starts the day after a strategy is tested. Stick with the plan."

# ---- Is tonight's file tracked yet ----


def signature(path: Path) -> str | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return f"{st.st_mtime_ns}:{st.st_size}"


def due(cfg: Config, conn: sqlite3.Connection) -> bool:
    sig = signature(data_path(cfg))
    if sig is None:
        return False
    last = conn.execute("SELECT data FROM forward_nights ORDER BY at DESC LIMIT 1").fetchone()
    return last is None or last[0] != sig


# ---- One row's chain ----


def segments(tests: list[tuple[str, dict]], cal: list[str]) -> list[tuple[str, dict]]:
    found: list[tuple[str, dict]] = []
    for holdout_start, params in tests:
        i = bisect_right(cal, _shift(holdout_start, HOLDOUT_YEARS))
        if i >= len(cal):
            continue
        if found and cal[i] <= found[-1][0]:
            found[-1] = (found[-1][0], params)
        else:
            found.append((cal[i], params))
    return [s for k, s in enumerate(found) if not k or s[1] != found[k - 1][1]]


def chain(data: LabData, spec, parts: list[tuple[str, dict]]) -> tuple[list[str], list[float], list[float | None]]:
    cal = data.calendar_for(spec.universe.get("kind"))
    days, vals, bench = [parts[0][0]], [1.0], [1.0]
    for k, (start, params) in enumerate(parts):
        end = parts[k + 1][0] if k + 1 < len(parts) else cal[-1]
        res = simulate(data, spec, resolve(spec, params), start, end)
        for d, x, y in zip(res.days[1:], stats.rets(res.values), stats.rets(res.bench), strict=True):
            days.append(d)
            vals.append(vals[-1] * (1 + (x or 0.0)))
            bench.append(bench[-1] * (1 + y) if y is not None and bench[-1] is not None else None)
    return days, vals, bench


def _tests(conn: sqlite3.Connection) -> dict[str, list[tuple[str, dict]]]:
    out: dict[str, list[tuple[str, dict]]] = {}
    rows = conn.execute(
        "SELECT strategy_id, json_extract(body, '$.windows.holdout_start') AS hold, json_extract(body, '$.deploy_params') AS params "
        "FROM lab_results WHERE kind='experiment' AND json_extract(body, '$.status')='ok' ORDER BY result_at"
    )
    for r in rows:
        if r["hold"] and r["params"] is not None:
            out.setdefault(r["strategy_id"], []).append((r["hold"], json.loads(r["params"])))
    return out


# ---- The night ----


def run(cfg: Config, conn: sqlite3.Connection, data: LabData, *, now: datetime) -> dict:
    tests = _tests(conn)
    specs = {r["id"]: r for r in conn.execute("SELECT id, spec, model FROM strategies WHERE version=1")}
    left = {"deposit_rules": 0, "as_held": 0, "not_tested": 0, "could_not_run": 0}
    tracks: dict[str, dict] = {}
    for entry in shelf.LIBRARY:
        sid = entry["id"]
        if entry["type"] != "experiment" or entry.get("hindsight"):
            left["deposit_rules" if entry["type"] != "experiment" else "as_held"] += 1
            continue
        if sid not in tests or sid not in specs:
            left["not_tested"] += 1
            continue
        try:
            spec = parse(json.loads(specs[sid]["spec"]), data, model=specs[sid]["model"] or "")
            parts = segments(tests[sid], data.calendar_for(spec.universe.get("kind")))
            days, vals, bench = chain(data, spec, parts) if parts else ([], [], [])
        except (SpecError, ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
            left["could_not_run"] += 1
            continue
        tracks[sid] = {"days": days, "values": [round(v, 6) for v in vals], "bench": [b if b is None else round(b, 6) for b in bench], "settings": len(parts)}
    k = max(1, sum(len(t["days"]) > 1 for t in tracks.values()))
    rows = [_row(entry, tracks[entry["id"]], k) for entry in shelf.LIBRARY if entry["id"] in tracks]
    last = conn.execute("SELECT at FROM forward_nights ORDER BY at DESC LIMIT 1").fetchone()
    since = max(last[0], _stamp(now - SINCE_DEFAULT)) if last else _stamp(now - SINCE_DEFAULT)
    retested = _count(conn, "SELECT DISTINCT strategy_id FROM lab_results WHERE kind IN ('experiment', 'rule') AND result_at > ?", since)
    tried = _count(conn, "SELECT DISTINCT strategy_id, version, params FROM strategy_trials WHERE kind='full' AND run_at > ?", since)
    held_up = {sid for sid, r in shelf.rows(cfg, [r["id"] for r in rows]).items() if r.get("verdict") == "held_up"}
    body = summary(rows, held_up) | {"night": data.end, "at": _stamp(now), "retested": retested, "tried": tried, "left_out": left, "rows": rows}
    with conn:
        conn.execute("DELETE FROM forward_tracks")
        conn.executemany("INSERT INTO forward_tracks VALUES (?, ?, ?)", [(sid, data.end, json.dumps(t)) for sid, t in tracks.items()])
        conn.execute("INSERT OR REPLACE INTO forward_nights VALUES (?, ?, ?, ?)", (data.end, body["at"], signature(data_path(cfg)) or "", json.dumps(body)))
    return {"night": data.end, "tracked": body["tracked"], "verdict": body["verdict"]}


def _count(conn: sqlite3.Connection, query: str, since: str) -> int:
    return conn.execute(f"SELECT count(*) FROM ({query})", (since,)).fetchone()[0]


def _row(entry: dict, track: dict, k: int) -> dict:
    days, vals, bench = track["days"], track["values"], track["bench"]
    row = {"id": entry["id"], "title": entry["title"], "benchmark": entry["benchmark"], "settings": track["settings"]}
    row |= {"since": days[0] if days else None, "through": days[-1] if days else None, "days": max(0, len(days) - 1)}
    row |= {"return_pct": None, "bench_pct": None, "excess_pts": None, "band_pts": None, "score": None}
    m = gate.measure(vals, bench, k) if len(days) > 1 else None
    if len(days) > 1:
        row["return_pct"] = round((vals[-1] - 1) * 100, 2)
        row["bench_pct"] = round((bench[-1] - 1) * 100, 2) if bench[-1] is not None else None
        row["excess_pts"] = round(row["return_pct"] - row["bench_pct"], 2) if row["bench_pct"] is not None else None
    if m:
        row |= {"band_pts": m["band_pts"], "score": m["score"]}
    return row


# ---- What it says ----


def _days(n: int) -> str:
    return "1 trading day" if n == 1 else f"{n} trading days"


def _strategies(n: int) -> str:
    return "1 strategy" if n == 1 else f"{n} strategies"


def _span(top: dict, newest: str) -> str:
    d = date.fromisoformat(top["through"])
    return f"as of {d:%b} {d.day}" if (date.fromisoformat(newest) - d).days > LAG_DAYS else f"after {top['days']} days"


def summary(rows: list[dict], held_up: set[str]) -> dict:
    scored = [r for r in rows if r["days"]]
    tracked = len(scored)
    days = max((r["days"] for r in scored), default=0)
    through = max((r["through"] for r in scored), default=None)
    out = {"tracked": tracked, "days": days, "through": through, "leader": None, "beyond_luck": False, "verdict": STICK}
    if not tracked:
        return out | {"words": NOT_YET}
    head = f"{_strategies(tracked)} tracked for {_days(days)}"
    short = f", and {_days(days)} is too short to count as proof" if days < gate.MIN_OBS else ""
    quiet = f"{head}; none is ahead of its benchmark by more than luck{short}. Stick with the plan."
    ahead = [r for r in scored if (r["excess_pts"] or 0) > 0 and r["score"] is not None]
    if not ahead:
        return out | {"words": quiet}
    top = max(ahead, key=lambda r: (r["score"], r["id"]))
    out["leader"] = {k: top[k] for k in ("id", "title", "benchmark", "excess_pts", "since", "through", "days")}
    if top["days"] < gate.MIN_OBS or top["band_pts"] is None or top["excess_pts"] < top["band_pts"]:
        return out | {"words": quiet}
    out["beyond_luck"] = True
    ahead_by = f"{top['excess_pts']:.1f} points ahead of {_bench(top['benchmark'])} {_span(top, through)}"
    lead = f"{top['title']} is {ahead_by}, more than luck allows across {tracked}"
    if top["days"] < PROOF_DAYS:
        return out | {"verdict": WATCH, "words": f"{lead}, but under six months in. Watch it; no change yet."}
    if top["id"] not in held_up:
        return out | {"verdict": WATCH, "words": f"{lead}, but its long test did not hold up. Watch it; no change yet."}
    return out | {"verdict": SWITCH, "words": f"{lead}, and its long test held up. It has earned a decision."}


def _bench(name: str) -> str:
    return BENCH_SAY.get(name) or "its benchmark"


def daily(cfg: Config) -> dict:
    blank = {"night": None, "at": None, "tracked": 0, "days": 0, "through": None, "retested": 0, "tried": 0, "leader": None, "beyond_luck": False}
    blank |= {"verdict": STICK, "words": NOT_YET, "left_out": {}, "rows": []}
    path = ledger_path(cfg)
    if not path.exists():
        return blank
    conn = connect(path, readonly=True)
    try:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='forward_nights'").fetchone() is None:
            return blank
        row = conn.execute("SELECT body FROM forward_nights ORDER BY at DESC LIMIT 1").fetchone()
    except sqlite3.Error:
        return blank
    finally:
        conn.close()
    return (blank | json.loads(row[0])) if row else blank
