import json
import sqlite3
from datetime import UTC, date, datetime

from desk.engine import backfill, gate
from desk.engine.lane import drawdown_pct, entry_session
from desk.engine.market import session_day

BENCHMARK = "IVV"
DIP_CASH = 0.20
DIP_STEPS = (0.05, 0.10, 0.20)
TECH_TILT = {"IVV": 0.50, "FTEC": 0.30, "SMH": 0.10, "VXUS": 0.10}
OCTOBER_MIX = {"FXAIX": 0.40, "SCHD": 0.20, "FTIHX": 0.10, "FTEC": 0.10, "NLR": 0.05, "GRID": 0.05, "ICLN": 0.05, "UFO": 0.05}
SAFE_MIX = {"FXAIX": 0.80, "FTIHX": 0.10, "FTEC": 0.10}
SAFE_NOTE = "Your index plan, kept as one mix among several"
SECTORS = ("XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC")
ROTATE = {"top": 3, "look": 252, "skip": 21}
REVERSION_PTS = 0.5
FALLBACK = "IVV"
PROXIES = {
    "FXAIX": "IVV",
    "FUSEX": "IVV",
    "SWPPX": "IVV",
    "VFIAX": "VOO",
    "VFINX": "VOO",
    "FSKAX": "ITOT",
    "FZROX": "ITOT",
    "VTSAX": "VTI",
    "SWTSX": "SCHB",
    "FTIHX": "VXUS",
    "FZILX": "VXUS",
    "FSPSX": "IEFA",
    "VTIAX": "VXUS",
    "SWISX": "SCHF",
    "FXNAX": "AGG",
    "FUAMX": "IEF",
    "VBTLX": "BND",
    "VBMFX": "BND",
    "SWAGX": "SCHZ",
    "FSMDX": "IJH",
    "FSSNX": "IJR",
    "VIMAX": "VO",
    "VSMAX": "VB",
    "FSELX": "SOXX",
    "FSPTX": "VGT",
}
EXPENSE_PCT = {
    "IVV": 0.03,
    "VOO": 0.03,
    "SPY": 0.09,
    "ITOT": 0.03,
    "VTI": 0.03,
    "SCHB": 0.03,
    "VXUS": 0.05,
    "IEFA": 0.07,
    "SCHF": 0.06,
    "AGG": 0.03,
    "BND": 0.03,
    "SCHZ": 0.03,
    "IEF": 0.15,
    "IJH": 0.05,
    "IJR": 0.06,
    "VO": 0.04,
    "VB": 0.05,
    "SOXX": 0.34,
    "VGT": 0.09,
    "FTEC": 0.08,
    "SMH": 0.35,
    "SCHD": 0.06,
    "NLR": 0.56,
    "GRID": 0.56,
    "ICLN": 0.39,
    "UFO": 0.75,
    "QQQ": 0.2,
    "FXAIX": 0.015,
    "FSKAX": 0.015,
    "FZROX": 0.0,
    "FTIHX": 0.06,
    "FZILX": 0.0,
    "FSPSX": 0.035,
    "FXNAX": 0.025,
    "VFIAX": 0.04,
    "VTSAX": 0.04,
    "VTIAX": 0.09,
    "VBTLX": 0.04,
    "SWPPX": 0.02,
    "SWTSX": 0.03,
}
HOLD = "hold"
ENTRIES = (
    {
        "id": "safe-mix",
        "name": "Safe mix",
        "hypothesis": "Your index plan (80% S&P 500, 10% international, 10% FTEC), rebalanced on drift.",
    },
    {
        "id": "as-held",
        "name": "As held",
        "hypothesis": "Your book bought once and left alone, ASTS kept: what doing nothing earns, so the other mixes have a real yardstick.",
    },
    {
        "id": "tech-tilt",
        "name": "Aggressive tech tilt",
        "hypothesis": "Half S&P 500, 30% FTEC, 10% SMH and 10% VXUS earns more than the safe mix and swings harder.",
    },
    {
        "id": "dip-buy",
        "name": "Dip-buy",
        "hypothesis": "The safe mix holding 20% cash, a third deployed at each 5, 10 and 20% S&P 500 drop from its high, back to 20% cash at a new high.",
    },
    {
        "id": "sector-leaders",
        "name": "Sector leaders",
        "hypothesis": (
            "Hold the 3 of 11 sector funds with the best past-year return, skipping the latest month, picked at each month end. "
            "Led in 100 years of research portfolios, but not on the real sector funds since 2005. Running on paper only."
        ),
    },
)
NAMES = {e["id"]: e["name"] for e in ENTRIES}


# ---- Proxies ----


def proxy(symbol: str) -> str:
    return PROXIES.get(symbol.upper(), symbol.upper())


def _mutual_fund(symbol: str, kind: str | None) -> bool:
    return kind == "mutual_fund" or (len(symbol) == 5 and symbol.endswith("X"))


def proxied(weights: dict[str, float], kinds: dict[str, str] | None = None) -> tuple[dict[str, float], list[str]]:
    out: dict[str, float] = {}
    notes = []
    for sym, w in sorted(weights.items()):
        if w <= 0:
            continue
        p = proxy(sym)
        kind = (kinds or {}).get(sym)
        if p == sym and (kind == "unknown" or _mutual_fund(sym, kind)):
            p = FALLBACK
            notes.append(f"{sym} has no ETF twin, so it trades as {FALLBACK}")
        elif p != sym:
            notes.append(f"{sym} trades as {p}")
        out[p] = out.get(p, 0.0) + w
    total = sum(out.values())
    return ({s: round(w / total, 6) for s, w in out.items()} if total else {}), notes


# ---- Fees ----


def expense_pct(symbol: str, fees: dict[str, float] | None = None) -> float:
    sym = symbol.upper()
    for table in (fees or {}, EXPENSE_PCT):
        if sym in table:
            return float(table[sym])
    return float(EXPENSE_PCT.get(proxy(sym), 0.0))


def mix_fee(source: dict[str, float], fees: dict[str, float] | None = None) -> float:
    total = sum(w for w in source.values() if w > 0)
    return sum(w * expense_pct(s, fees) for s, w in source.items() if w > 0) / total if total else 0.0


# ---- Mixes ----


def mixes(held: dict[str, float], cash: float, kinds: dict[str, str] | None = None, safe: dict[str, float] | None = None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    source = dict(safe or SAFE_MIX)
    w, notes = proxied(source, kinds if safe else None)
    notes = ([] if safe else [SAFE_NOTE]) + notes
    out["safe-mix"] = {"weights": w, "cash": 0.0, "notes": notes, "source": source}
    out["dip-buy"] = {"weights": w, "cash": DIP_CASH, "notes": notes, "source": source, "steps": list(DIP_STEPS)}
    if held:
        hw, held_notes = proxied(held, kinds)
        out["as-held"] = {
            "weights": hw,
            "cash": round(max(0.0, min(1.0, cash)), 6),
            "notes": held_notes,
            "source": {s: round(v, 6) for s, v in held.items()},
            "policy": HOLD,
        }
    out["tech-tilt"] = {"weights": dict(TECH_TILT), "cash": 0.0, "notes": [], "source": dict(TECH_TILT)}
    even = {s: round(1 / len(SECTORS), 6) for s in SECTORS}
    out["sector-leaders"] = {"weights": even, "cash": 0.0, "notes": [], "source": dict(even), "rotate": dict(ROTATE)}
    return {k: out[k] for k in NAMES if k in out}


def fixed(mixes: dict[str, dict]) -> dict[str, dict]:
    return {k: m for k, m in mixes.items() if not m.get("rotate")}


# ---- Rotation ----


def month_end(days: list[str], today: str) -> str | None:
    first = today[:8] + "01"
    before = [d for d in days if d < first]
    return before[-1] if before else None


def leaders(closes: dict[str, list[tuple[str, float]]], day: str, rotate: dict) -> list[str]:
    look, skip, top = int(rotate["look"]), int(rotate["skip"]), int(rotate["top"])
    scores = {}
    for sym, series in closes.items():
        upto = [p for d, p in series if d <= day]
        if len(upto) <= look:
            continue
        start, end = upto[-1 - look], upto[-1 - skip]
        if start and end:
            scores[sym] = end / start - 1
    return sorted(scores, key=lambda s: (-scores[s], s))[:top]


def rotation(closes: dict[str, list[tuple[str, float]]], today: str, rotate: dict) -> dict[str, float]:
    days = sorted({d for series in closes.values() for d, _ in series})
    day = month_end(days, today)
    picks = leaders(closes, day, rotate) if day else []
    return {s: round(1 / len(picks), 6) for s in picks}


def held_mix(rows: list[dict]) -> tuple[dict[str, float], float, list[str]]:
    gross = sum(h["value"] for h in rows if not h["is_cash"] and h["value"] > 0)
    cash = sum(h["value"] for h in rows if h["is_cash"])
    notes = []
    if cash < 0:
        notes.append("The margin debit is left out; the mix is your positions at full size")
        cash = 0.0
    total = gross + cash
    if not total:
        return {}, 0.0, notes
    w: dict[str, float] = {}
    for h in rows:
        if not h["is_cash"] and h["value"] > 0:
            w[h["symbol"]] = w.get(h["symbol"], 0.0) + h["value"] / gross
    return w, cash / total, notes


class Dip:
    def __init__(self, cash: float = DIP_CASH, steps: tuple[float, ...] = DIP_STEPS):
        self.base, self.steps = cash, steps
        self.peak = 0.0
        self.used = 0

    def step(self, level: float) -> float:
        if level >= self.peak:
            self.peak, self.used = level, 0
        else:
            dd = 1 - level / self.peak
            self.used = max(self.used, sum(1 for s in self.steps if dd >= s - 1e-9))
        return self.cash()

    def cash(self) -> float:
        return self.base * (1 - self.used / len(self.steps))


def dip_cash(closes: list[float]) -> float:
    d = Dip()
    for c in closes:
        if c:
            d.step(c)
    return d.cash()


# ---- Registry ----


def _differs(a: dict, b: dict) -> bool:
    keys = set(a["weights"]) | set(b["weights"])
    moved = any(abs(a["weights"].get(k, 0.0) - b["weights"].get(k, 0.0)) * 100 > REVERSION_PTS for k in keys)
    return moved or abs(a.get("cash", 0.0) - b.get("cash", 0.0)) * 100 > REVERSION_PTS


def latest(conn: sqlite3.Connection) -> dict[str, dict]:
    out = {}
    for r in conn.execute("SELECT * FROM catalog_strategies ORDER BY id, version"):
        out[r["id"]] = dict(r) | {"mix": json.loads(r["mix"])}
    return out


def sync(conn: sqlite3.Connection, wanted: dict[str, dict], *, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    stamp = now.isoformat(timespec="seconds")
    have = latest(conn)
    made = []
    with conn:
        for sid, mix in wanted.items():
            cur = have.get(sid)
            if cur and cur["retired_at"] is None and (sid == "as-held" or not _differs(cur["mix"], mix)):
                if sid == "as-held":
                    conn.execute("UPDATE catalog_strategies SET mix=? WHERE id=? AND version=?", (json.dumps(mix), sid, cur["version"]))
                continue
            version = cur["version"] + 1 if cur else 1
            if cur and cur["retired_at"] is None:
                conn.execute("UPDATE catalog_strategies SET retired_at=? WHERE id=? AND version=?", (stamp, sid, cur["version"]))
            conn.execute("INSERT INTO catalog_strategies VALUES (?, ?, ?, ?, ?, NULL)", (sid, version, NAMES[sid], json.dumps(mix), stamp))
            made.append(f"{sid}@{version}")
    symbols = sorted({s for m in wanted.values() for s in m["weights"]} | {BENCHMARK})
    backfill.add_symbols(conn, symbols, "plan", now=now)
    return {"registered": made, "symbols": symbols}


# ---- Paper record ----


def adjusted_closes(conn: sqlite3.Connection, symbol: str) -> list[tuple[str, float]]:
    rows = conn.execute("SELECT date, coalesce(adj_close, close) FROM price_bars WHERE symbol=? ORDER BY date", (symbol,)).fetchall()
    if not rows:
        rows = conn.execute("SELECT date, coalesce(adj_close, close) FROM alpaca_bars WHERE symbol=? ORDER BY date", (symbol,)).fetchall()
    return [(r[0], float(r[1])) for r in rows if r[1]]


def _at(series: list[tuple[str, float]], day: str) -> float | None:
    hit = [p for d, p in series if d <= day]
    return hit[-1] if hit else None


def is_hold(conn: sqlite3.Connection, strategy_id: str, version: int) -> bool:
    row = conn.execute("SELECT mix FROM catalog_strategies WHERE id=? AND version=?", (strategy_id, version)).fetchone()
    return bool(row) and json.loads(row[0]).get("policy") == HOLD


def held_shares(conn: sqlite3.Connection, strategy_id: str, version: int) -> dict[str, float]:
    rows = conn.execute(
        "SELECT symbol, sum(filled_qty) FROM paper_legs WHERE strategy_id=? AND version=? AND filled_qty IS NOT NULL AND price IS NOT NULL GROUP BY symbol",
        (strategy_id, version),
    ).fetchall()
    return {r[0]: round(r[1], 6) for r in rows if r[1] and abs(r[1]) > 1e-6}


def targets(conn: sqlite3.Connection, mix: dict, today: str | None = None) -> dict[str, float]:
    if mix.get("rotate"):
        closes = {s: adjusted_closes(conn, s) for s in mix["weights"]}
        last = max((series[-1][0] for series in closes.values() if series), default=None)
        return rotation(closes, today or last or "", mix["rotate"]) if last else {}
    cash = mix.get("cash", 0.0)
    if mix.get("steps"):
        cash = dip_cash([p for _, p in adjusted_closes(conn, BENCHMARK)])
    return {s: round(w * (1 - cash), 6) for s, w in mix["weights"].items()}


def rebuild(conn: sqlite3.Connection, sleeve: float, px, *, now: datetime | None = None) -> list[dict]:
    if not conn.execute("SELECT 1 FROM catalog_strategies LIMIT 1").fetchone():
        return []
    now = now or datetime.now(UTC)
    today = session_day(now)
    bench = adjusted_closes(conn, BENCHMARK)
    out = []
    for r in conn.execute("SELECT * FROM catalog_strategies ORDER BY id, version").fetchall():
        sid, ver = r["id"], r["version"]
        mix = json.loads(r["mix"])
        started = entry_session(datetime.fromisoformat(r["registered_at"])).isoformat()
        ledger = conn.execute("SELECT date, value FROM paper_ledger_daily WHERE strategy_id=? AND version=? ORDER BY date", (sid, ver)).fetchall()
        as_of = ledger[-1][0] if ledger else today
        value = ledger[-1][1] if ledger else sleeve
        days = max(0, (date.fromisoformat(as_of) - date.fromisoformat(started)).days)
        own = (value / sleeve - 1) * 100 if sleeve else None
        b0, b1 = _at(bench, started), _at(bench, as_of)
        bench_ret = (b1 / b0 - 1) * 100 if b0 and b1 and as_of > started else None
        excess = own - bench_ret if own is not None and bench_ret is not None else None
        settled = None
        if not r["retired_at"]:
            track = [(started, float(sleeve))] + [(d, v) for d, v in ledger if d > started]
            settled = gate.settle(conn, sid, ver, started, [d for d, _ in track], [v for _, v in track], [_at(bench, d) for d, _ in track], now=now)
        status = settled["status"] if settled else "retired"
        want = targets(conn, mix) if status != "retired" else {}
        summary = {
            "kind": "mix",
            "hypothesis": next(e["hypothesis"] for e in ENTRIES if e["id"] == sid),
            "weights": want if mix.get("rotate") else mix["weights"],
            "cash_target": round(1 - sum(want.values()), 6) if want else None,
            "notes": mix.get("notes") or [],
            "benchmark": BENCHMARK,
            "benchmark_return_pct": round(bench_ret, 4) if bench_ret is not None else None,
            "mdd_pct": drawdown_pct([v for _, v in ledger]) if ledger else 0.0,
            "forward_only": True,
            "gate": settled["gate"] if settled else None,
        }
        with conn:
            conn.execute("DELETE FROM paper_positions WHERE strategy_id=? AND version=?", (sid, ver))
            rows = []
            kept = held_shares(conn, sid, ver) if want and mix.get("policy") == HOLD else {}
            for sym, qty in sorted(kept.items()):
                p = px(sym)
                if p:
                    rows.append((sid, ver, as_of, sym, qty, round(qty * p, 2)))
            for sym, w in sorted(want.items() if not kept else ()):
                p = px(sym)
                if p:
                    rows.append((sid, ver, as_of, sym, round(value * w / p, 6), round(value * w, 2)))
            conn.executemany("INSERT INTO paper_positions VALUES (?, ?, ?, ?, ?, ?)", rows)
            conn.execute(
                "INSERT OR REPLACE INTO paper_portfolios VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    sid,
                    ver,
                    NAMES[sid],
                    started,
                    as_of,
                    days,
                    round(value, 2),
                    round(own, 4) if own is not None else None,
                    round(excess, 4) if excess is not None else None,
                    status,
                    json.dumps(summary),
                ),
            )
        out.append({"strategy_id": sid, "version": ver, "status": status, "started": started, "targets": len(rows)})
    return out


def is_catalog(conn: sqlite3.Connection, strategy_id: str) -> bool:
    return strategy_id in NAMES and conn.execute("SELECT 1 FROM catalog_strategies WHERE id=? LIMIT 1", (strategy_id,)).fetchone() is not None
