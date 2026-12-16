import re
import sqlite3
from datetime import date, datetime, timedelta

from desk.config import Config
from desk.db import connect
from desk.engine import caps, flight, leaderboard, paper_exec
from desk.engine.compare import price_book
from desk.engine.lab import shelf
from desk.engine.risk import SP500

YOUNG_DAYS = 126
CLOSEST = 3
STALE_DAYS = 7
NO_BOARD = "No strategy board is stored yet. The paper strategies and the library count are live."
TONES = {"passes": "good", "working": "good", "ahead": "good", "watch": "watch", "below a coin flip": "watch", "not working": "bad", "behind": "bad"}
TICKER = re.compile(r"\b[A-Z][A-Z.]{1,5}\b")
LIBRARY_AT = "/api/lab/library"

# ---- The stored board ----


def stored(cfg: Config) -> dict | None:
    try:
        from desk.decisions import strategyboard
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


# ---- Holdings: this year against the S&P 500 and his open result, live where the desk can ----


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


def holdings(rows: list[dict], conn: sqlite3.Connection | None, held: list[dict], year: int, day: str | None) -> list[dict]:
    wanted = [s for r in rows for s in _spellings(r.get("s"))]
    tr = price_book(conn, wanted + list(SP500)) if conn is not None and day else None
    end = min(day, f"{year}-12-31") if day else None
    bench = next((b for b in SP500 if tr is not None and _year_return(tr, b, year, end) is not None), None)
    base = _year_return(tr, bench, year, end) if bench else None
    by: dict[str, list[dict]] = {}
    for h in held:
        if not h.get("is_cash"):
            by.setdefault(caps.norm(h["symbol"]), []).append(h)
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
        rel = row.get("rel")
        is_bar = any(caps.norm(r.get("s")) == caps.norm(b) for b in SP500)
        chip = row.get("st") or ("The bar" if is_bar else None if rel is None else "Working" if rel >= 0 else "Not working")
        out.append(row | {"held": bool(mine), "live": live, "chip": chip, "tone": tone(chip, row.get("tone"))})
    return out


# ---- The answer ----


def view(cfg: Config, *, now: datetime | None = None) -> dict:
    body = stored(cfg)
    plan = flight.plan(cfg)
    held, _, _, day, today = caps.snapshot(cfg, now=now)
    mine, _ = caps.scope(held, plan or {})
    conn = connect(cfg.desk_db, readonly=True) if cfg.desk_db.exists() else None
    try:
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
            "paper": racing,
            "library": library(cfg),
            "note": NO_BOARD,
        }
        if not body:
            return out
        through = str(body.get("prices_through") or body.get("written") or today)
        year = int(through[:4]) if through[:4].isdigit() else int(today[:4])
        return out | {
            "status": "ok",
            "source": "file",
            "written": body.get("written"),
            "prices_through": body.get("prices_through"),
            "year": year,
            "is": body.get("is"),
            "verdicts": [v | {"tone": tone(v.get("verdict"), v.get("tone"))} for v in _rows(body, "verdicts")],
            "ranked": [r | {"chip": r.get("st") or None, "tone": tone(r.get("st"), r.get("tone"))} for r in _rows(body, "ranked")],
            "holdings": holdings(_rows(body, "holdings"), conn, mine, year, day),
            "fields": body.get("fields") if isinstance(body.get("fields"), dict) else {},
            "method": body.get("method") if isinstance(body.get("method"), dict) else {},
            "note": None,
        }
    finally:
        if conn is not None:
            conn.close()
