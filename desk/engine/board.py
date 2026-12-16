import importlib
import json
import re
import sqlite3
from datetime import date, datetime, timedelta

from desk.config import Config
from desk.db import connect
from desk.engine import boardmodel, caps, flight, leaderboard, paper_exec, slot
from desk.engine.compare import price_book
from desk.engine.lab import shelf
from desk.engine.lots import current_lots
from desk.engine.risk import SP500

YOUNG_DAYS = 126
CLOSEST = 3
STALE_DAYS = 7
NO_BOARD = "No strategy board is stored yet. The paper strategies and the library count are live."
TONES = {"passes": "good", "working": "good", "ahead": "good", "watch": "watch", "below a coin flip": "watch", "not working": "bad", "behind": "bad"}
TICKER = re.compile(r"\b[A-Z][A-Z.]{1,5}\b")
LIBRARY_AT = "/api/lab/library"
RANK = {"ref": 0, "basket": 1}
NOT_YET = "The Desk has not recomputed this board yet; it does on its next engine run."

# ---- The stored board ----


def stored(cfg: Config) -> dict | None:
    try:
        strategyboard = importlib.import_module("desk.decisions.strategyboard")
    except ImportError:
        return None
    try:
        body = strategyboard.load(cfg)
    except (OSError, ValueError, sqlite3.Error):
        return None
    return body if isinstance(body, dict) else None


def tone(word: object, given: object = None) -> str:
    return str(given) if given else TONES.get(str(word or "").strip().lower(), "plain")


def _rows(body: dict, key: str) -> list[dict]:
    return [dict(r) for r in body.get(key) or [] if isinstance(r, dict)]


# ---- Paper strategies, live ----


def _sessions(start: str, end: str) -> int:
    a, b = date.fromisoformat(start[:10]), date.fromisoformat(end[:10])
    return sum(1 for i in range(1, max(0, (b - a).days) + 1) if (a + timedelta(days=i)).weekday() < 5)


def paper(conn: sqlite3.Connection | None, *, now: datetime | None = None) -> dict:
    out = {"as_of": None, "young_days": YOUNG_DAYS, "rows": [], "retired": 0, "note": leaderboard.EMPTY_NOTE}
    if conn is None:
        return out
    built = leaderboard.build(conn, paper_exec.budget(), now=now)
    marks = leaderboard._counts(conn, "paper_ledger_daily")
    rows = []
    for r in built["rows"]:
        if r["status"] == "retired":
            out["retired"] += 1
            continue
        logged = marks.get((r["id"], r["version"]), 0)
        days = logged - 1 if logged > 1 else _sessions(r["started"], r["as_of"] or r["started"])
        young, ahead = days < YOUNG_DAYS, r["excess_pts"]
        chip = "Too young" if young else "No reading" if ahead is None else "Ahead" if ahead >= 0 else "Behind"
        rows.append(
            {
                "id": r["id"],
                "name": r["name"] or r["id"],
                "kind": r["kind"],
                "benchmark": r["benchmark"],
                "started": r["started"],
                "as_of": r["as_of"],
                "ahead_pts": round(ahead, 1) if ahead is not None else None,
                "days": r["days_live"],
                "trading_days": days,
                "young": young,
                "chip": chip,
                "tone": tone(chip),
            }
        )
    rows.sort(key=lambda r: (r["ahead_pts"] is None, -(r["ahead_pts"] or 0.0), r["id"]))
    return out | {"as_of": built["as_of"], "rows": rows, "note": None if rows else leaderboard.EMPTY_NOTE}


# ---- The library in one count ----


def library(cfg: Config) -> dict:
    seen = shelf.view(cfg)
    counts = seen["counts"]

    def short(r: dict) -> dict:
        ahead = (r["out_of_sample"] or {}).get("excess_pts")
        return {"id": r["id"], "name": r["title"], "ahead_pts": round(ahead, 1) if ahead is not None else None, "verdict": r["verdict"], "line": r["line"]}

    tested = [r for r in seen["rows"] if r["status"] == "tested" and not r["yardstick"] and not r["hindsight"]]
    near = [r for r in tested if r["verdict"] != "held_up" and (r["out_of_sample"] or {}).get("excess_pts") is not None]
    near.sort(key=lambda r: (-r["out_of_sample"]["excess_pts"], r["id"]))
    return {
        "as_of": seen["as_of"],
        "total": counts["total"],
        "tested": counts["tested"],
        "held_up": counts["held_up"],
        "within_noise": counts["within_noise"],
        "fell_short": counts["fell_short"],
        "inconclusive": counts["inconclusive"],
        "waiting": counts["waiting"],
        "not_run": [{"id": r["id"], "name": r["title"], "reason": r["reason"]} for r in seen["rows"] if r["status"] == "not_run"],
        "held_up_rows": [short(r) for r in tested if r["verdict"] == "held_up"],
        "closest": [short(r) for r in near[:CLOSEST]],
        "rows_at": LIBRARY_AT,
    }


# ---- Holdings: his own dollars against the S&P 500 from his buy dates, live where the desk can ----


def _spellings(symbol: str) -> list[str]:
    s = str(symbol or "").upper()
    return list(dict.fromkeys([s, caps.norm(s), s.replace(".", "-"), s.replace(".", "/")]))


def _year_return(tr, symbol: str, year: int, end: str) -> float | None:
    opened = f"{year - 1}-12-31"
    for s in _spellings(symbol):
        days = tr.dates.get(s)
        if not days or days[0] > opened:
            continue
        if (date.fromisoformat(end) - date.fromisoformat(max(d for d in days if d <= end))).days > STALE_DAYS:
            return None
        return tr.price(s, end) / tr.price(s, opened) - 1
    return None


def _grown(tr, symbol: str, start: str, end: str) -> float | None:
    return next((g for g in (slot.grown(tr, s, start, end) for s in _spellings(symbol)) if g is not None), None)


def against_bar(lots: list[dict], tr, end: str) -> dict | None:
    days = [str(lot.get("acquired") or "")[:10] for lot in lots]
    if not lots or not all(days) or max(days) > end:
        return None
    bench = next((b for b in SP500 if tr.starts(b) and tr.starts(b) <= min(days)), None)
    put_in = own = base = 0.0
    for lot, day in zip(lots, days, strict=True):
        cost = slot.lot_cost(lot)
        mine = _grown(tr, lot["symbol"], day, end) if cost and cost > 0 else None
        if mine is None and cost and cost > 0 and isinstance(lot.get("value"), int | float):
            mine = lot["value"] / cost
        bar = slot.grown(tr, bench, day, end) if bench else None
        if mine is None or bar is None:
            return None
        put_in, own, base = put_in + cost, own + cost * mine, base + cost * bar
    return {"gap_pts": round((own - base) / put_in * 100, 1), "invested": round(put_in, 2), "first_buy": min(days), "benchmark": bench}


def core(plan: dict | None) -> set[str]:
    money = (plan or {}).get("new_money")
    split = money.get("split") if isinstance(money, dict) and isinstance(money.get("split"), dict) else {}
    bars = {caps.norm(b) for b in SP500}
    return {caps.norm(k) for k, v in split.items() if isinstance(v, int | float) and v > 0 and "_" not in k} - bars


def holdings(rows: list[dict], conn: sqlite3.Connection | None, held: list[dict], lots: list[dict], kept: set[str], year: int, day: str | None) -> list[dict]:
    wanted = [s for r in rows for s in _spellings(r.get("s"))] + [s for lot in lots for s in _spellings(lot["symbol"])]
    tr = price_book(conn, wanted + list(SP500)) if conn is not None and day else None
    end = min(day, f"{year}-12-31") if day else None
    bench = next((b for b in SP500 if tr is not None and _year_return(tr, b, year, end) is not None), None)
    base = _year_return(tr, bench, year, end) if bench else None
    by: dict[str, list[dict]] = {}
    bought: dict[str, list[dict]] = {}
    for h in held:
        if not h.get("is_cash"):
            by.setdefault(caps.norm(h["symbol"]), []).append(h)
    for lot in lots:
        bought.setdefault(caps.norm(lot["symbol"]), []).append(lot)
    out = []
    for r in rows:
        row, live = dict(r), []
        names = {caps.norm(r.get("s"))} | {caps.norm(t) for t in TICKER.findall(str(r.get("n") or ""))}
        mine = [h for n in sorted(names) for h in by.get(n, [])]
        own = _year_return(tr, r.get("s"), year, end) if tr is not None and base is not None else None
        if own is not None:
            row["rel"] = round((own - base) * 100, 1)
            live.append("rel")
        if mine and all(h.get("cost") is not None for h in mine):
            row["pl"] = round(sum(h["value"] - h["cost"] for h in mine))
            live.append("pl")
        his = against_bar([lot for n in sorted(names) for lot in bought.get(n, [])], tr, day) if tr is not None else None
        is_bar = any(caps.norm(r.get("s")) == caps.norm(b) for b in SP500)
        gap, source = (his["gap_pts"], "lots") if his else (row.get("rel"), "year" if row.get("rel") is not None else None)
        if is_bar:
            gap, source = 0.0, None
        elif his:
            live.append("gap")
        word = None if gap is None else "Working" if gap >= 0 else "Not working"
        chip = row.get("st") or ("The bar" if is_bar else "Core" if names & kept else word)
        row |= {"gap_pts": gap, "gap_from": source, "invested": his["invested"] if his else None, "first_buy": his["first_buy"] if his else None}
        out.append(row | {"held": bool(mine), "live": live, "chip": chip, "tone": tone(chip, row.get("tone"))})
    return out


# ---- The Desk's own weekly numbers over the advisor's ----


def model(conn: sqlite3.Connection | None, body: dict) -> dict:
    row = None
    if conn is not None and conn.execute("SELECT 1 FROM sqlite_master WHERE name='engine_views'").fetchone():
        row = conn.execute("SELECT body FROM engine_views WHERE name=?", (boardmodel.NAME,)).fetchone()
    got = json.loads(row[0]) if row else None
    if not isinstance(got, dict) or got.get("key") != boardmodel.key(body):
        return {"status": "not_ready", "note": NOT_YET, "ranked": {}, "holdings": {}}
    return got


def recomputed(rows: list[dict], got: dict) -> list[dict]:
    return [r | (got.get(r.get("s")) or {"model": "file", "model_note": None}) for r in rows]


def ranked(rows: list[dict]) -> list[dict]:
    if not any(r["model"] == "desk" for r in rows):
        return rows
    return sorted(rows, key=lambda r: (RANK.get(r.get("k"), 2), -(r.get("b5") or 0.0)))


def summary(got: dict, rows: list[dict]) -> dict:
    mine = sum(r["model"] == "desk" for r in rows)
    return {
        "status": got.get("status"),
        "note": got.get("note"),
        "computed": got.get("computed"),
        "prices_through": got.get("prices_through"),
        "benchmark": got.get("benchmark"),
        "french_through": got.get("french_through"),
        "every_days": boardmodel.EVERY_DAYS,
        "desk_rows": mine,
        "file_rows": len(rows) - mine,
    }


def method(body: dict, got: dict) -> dict:
    said = body.get("method") if isinstance(body.get("method"), dict) else {}
    if got.get("status") != "ok":
        return said
    keys = ("computed", "benchmark", "returns", "momentum_cutoffs_pts", "momentum_cutoffs_from", "edges_pts", "french_through")
    return said | {"desk": {k: got.get(k) for k in keys}}


# ---- The answer ----


def view(cfg: Config, *, now: datetime | None = None) -> dict:
    body = stored(cfg)
    plan = flight.plan(cfg)
    held, _, _, day, today = caps.snapshot(cfg, now=now)
    mine, accounts = caps.scope(held, plan or {})
    conn = connect(cfg.desk_db, readonly=True) if cfg.desk_db.exists() else None
    try:
        lots = [lot for lot in current_lots(conn) if lot["account"] in accounts] if conn is not None else []
        racing = paper(conn, now=now)
        out = {
            "status": "not_ready",
            "source": None,
            "as_of": day,
            "written": None,
            "prices_through": None,
            "year": None,
            "is": None,
            "disclosure": (plan or {}).get("disclosure"),
            "verdicts": [],
            "ranked": [],
            "holdings": [],
            "fields": {},
            "method": {},
            "model": None,
            "paper": racing,
            "library": library(cfg),
            "note": NO_BOARD,
        }
        if not body:
            return out
        got = model(conn, body)
        top, own = recomputed(_rows(body, "ranked"), got.get("ranked") or {}), recomputed(_rows(body, "holdings"), got.get("holdings") or {})
        desk = any(r["model"] == "desk" for r in top + own)
        through = str((got.get("prices_through") if desk else None) or body.get("prices_through") or body.get("written") or today)
        year = int(through[:4]) if through[:4].isdigit() else int(today[:4])
        return out | {
            "status": "ok",
            "source": "desk" if desk else "file",
            "written": body.get("written"),
            "prices_through": through if desk else body.get("prices_through"),
            "year": year,
            "is": body.get("is"),
            "verdicts": [v | {"tone": tone(v.get("verdict"), v.get("tone"))} for v in _rows(body, "verdicts")],
            "ranked": [r | {"chip": r.get("st") or None, "tone": tone(r.get("st"), r.get("tone"))} for r in ranked(top)],
            "holdings": holdings(own, conn, mine, lots, core(plan), year, day),
            "fields": body.get("fields") if isinstance(body.get("fields"), dict) else {},
            "method": method(body, got),
            "model": summary(got, top + own),
            "note": None,
        }
    finally:
        if conn is not None:
            conn.close()
