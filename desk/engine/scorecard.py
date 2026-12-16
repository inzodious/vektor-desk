import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta

from desk.config import Config
from desk.db import connect
from desk.engine import backfill, estimates
from desk.engine.market import et_day

NAME = "gates"
ROLE = "gates"
OF = 7
YEARS = 5
ANNUAL_FORMS = ("10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A")
YEAR_DAYS = (340, 380)
COVER_DAYS = 150
PRICE_DAYS = 10
FLAT_TAX = 0.21
TAX_RANGE = (0.0, 0.5)
SPLITS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 50)
SPLIT_ROOM = 0.04
EST_MAX_AGE = 7
FLAG_DAYS = 120
FLAG_ITEMS = {"4.01": "a change of auditor", "4.02": "earlier statements withdrawn", "5.02": "an officer or director change"}
LIMITS = {
    "roic_avg_pct": 15.0,
    "roic_min_pct": 10.0,
    "net_debt_to_ebitda": 2.0,
    "revenue_growth_pct": 5.0,
    "earnings_growth_pct": 7.0,
    "growth_years": 4,
    "share_years": 5,
    "share_room_pct": 1.0,
    "lookthrough_pct": 3.0,
}
DEBT_NOTE = "Debt is the largest total the filing's debt lines support, so leverage errs high rather than low."
NO_PLAN = "No flight plan is loaded yet, so there is no watchlist to score."
NO_NAMES = "The flight plan lists no companies to score."
PASS, FAIL, NO_DATA, FLAGGED = "pass", "fail", "no_data", "flagged"


def _norm(symbol: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(symbol or "").upper())


def _has(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone() is not None


# ---- Which names ----


def _plan_names(plan: dict | None) -> list[dict]:
    out = []
    for w in (plan or {}).get("watchlist") or []:
        if isinstance(w, dict) and w.get("symbol"):
            out.append(
                {"symbol": str(w["symbol"]).upper(), "name": w.get("name") or str(w["symbol"]).upper(), "source": "plan", "plan_status": w.get("status")}
            )
    return out


def _watched(conn: sqlite3.Connection | None) -> list[str]:
    if conn is None or not _has(conn, "market_symbols"):
        return []
    return [r[0] for r in conn.execute("SELECT symbol FROM market_symbols WHERE role='watch' ORDER BY symbol")]


def scored(plan: dict | None, conn: sqlite3.Connection | None, funds: set[str] | None = None) -> list[dict]:
    berkshire = _norm(((plan or {}).get("berkshire") or {}).get("symbol"))
    out = _plan_names(plan)
    have = {_norm(r["symbol"]) for r in out} | ({berkshire} - {""})
    for symbol in _watched(conn):
        if _norm(symbol) not in have and symbol not in (funds or set()):
            have.add(_norm(symbol))
            out.append({"symbol": symbol, "name": symbol, "source": "watchlist", "plan_status": None})
    return out


def _funds(conn: sqlite3.Connection | None) -> set[str]:
    if conn is None or not _has(conn, "sec_funds"):
        return set()
    return {r[0] for r in conn.execute("SELECT symbol FROM sec_funds")}


def names(cfg: Config) -> list[str]:
    from desk.engine import flight

    plan = flight.plan(cfg)
    if not plan:
        return []
    conn = connect(cfg.desk_db, readonly=True) if cfg.desk_db.exists() else None
    try:
        rows = scored(plan, conn, _funds(conn))
    finally:
        if conn is not None:
            conn.close()
    berkshire = str(((plan or {}).get("berkshire") or {}).get("symbol") or "").upper()
    return [r["symbol"] for r in rows] + ([berkshire] if berkshire else [])


# ---- Company figures, one value per fiscal year ----


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def figures(conn: sqlite3.Connection, symbol: str) -> dict:
    flows: dict[str, dict[str, tuple[str, float]]] = {}
    points: dict[str, dict[str, tuple[str, float]]] = {}
    newest = None
    if not _has(conn, "fundamentals"):
        return {"years": [], "flows": {}, "points": {}, "filed": None}
    for r in conn.execute("SELECT concept, start, period_end, form, filed, value FROM fundamentals WHERE symbol=?", (symbol,)):
        if r["form"] not in ANNUAL_FORMS:
            continue
        filed = r["filed"] or ""
        if r["start"]:
            if not YEAR_DAYS[0] <= _days(r["start"], r["period_end"]) <= YEAR_DAYS[1]:
                continue
            store = flows.setdefault(r["concept"], {})
        else:
            store = points.setdefault(r["concept"], {})
        if r["period_end"] not in store or filed > store[r["period_end"]][0]:
            store[r["period_end"]] = (filed, r["value"])
        newest = max(newest or "", filed) or None
    years = sorted(set(flows.get("revenue", {})) | set(flows.get("net_income", {})))
    return {
        "years": years,
        "flows": {c: {d: v for d, (_, v) in rows.items()} for c, rows in flows.items()},
        "points": {c: {d: v for d, (_, v) in rows.items()} for c, rows in points.items()},
        "filed": newest,
    }


def debt(fig: dict, year: str) -> float | None:
    def get(concept: str) -> float | None:
        return fig["points"].get(concept, {}).get(year)

    short = (get("short_term_borrowings") or 0.0) + (get("commercial_paper") or 0.0)
    totals = []
    if get("debt_total") is not None:
        totals.append(get("debt_total"))
    if get("long_term_debt") is not None:
        totals.append(get("long_term_debt") + short)
    if get("long_term_debt_noncurrent") is not None:
        totals.append(get("long_term_debt_noncurrent") + max(get("debt_current") or 0.0, (get("long_term_debt_current") or 0.0) + short))
    if not totals and get("debt_current") is not None:
        totals.append(get("debt_current"))
    return max(totals) if totals else None


def share_counts(fig: dict) -> tuple[dict[str, float], list[str]]:
    raw: dict[str, float] = {}
    for cover, value in sorted(fig["points"].get("shares_outstanding", {}).items()):
        year = max((y for y in fig["years"] if y <= cover and _days(y, cover) <= COVER_DAYS), default=None)
        if year and value > 0:
            raw[year] = value
    years = sorted(raw)
    factor, notes, out = 1.0, [], {}
    for i in range(len(years) - 1, -1, -1):
        out[years[i]] = raw[years[i]] * factor
        if i:
            ratio = raw[years[i]] / raw[years[i - 1]]
            for k in SPLITS:
                if abs(ratio / k - 1) <= SPLIT_ROOM:
                    factor *= k
                    notes.append(f"The {ratio:.1f}x jump in shares in the year to {years[i]} is read as a {k:g}-for-1 split.")
                    break
                if abs(ratio * k - 1) <= SPLIT_ROOM:
                    factor /= k
                    notes.append(f"The drop in shares in the year to {years[i]} is read as a 1-for-{k:g} reverse split.")
                    break
    return out, notes


def _close(conn: sqlite3.Connection, symbol: str, day: str) -> tuple[float | None, str | None]:
    if not _has(conn, "prices_daily"):
        return None, None
    row = conn.execute("SELECT close, date FROM prices_daily WHERE symbol=? AND date<=? ORDER BY date DESC LIMIT 1", (symbol, day)).fetchone()
    if row is None or _days(row[1], day) > PRICE_DAYS:
        return None, None
    return row[0], row[1]


# ---- The gates ----


def _gate(n: int, status: str, line: str, value: float | None = None, unit: str | None = None, **detail) -> dict:
    return {"n": n, "status": status, "value": round(value, 2) if value is not None else None, "unit": unit, "line": line, "detail": detail}


def _cagr(first: float, last: float, years: int) -> float:
    return ((last / first) ** (1 / years) - 1) * 100


def gate_roic(fig: dict, lim: dict) -> dict:
    years = fig["years"][-YEARS:]
    rows, flat = [], []
    for y in years:
        op, net, equity, owed = (
            fig["flows"].get("operating_income", {}).get(y),
            fig["flows"].get("net_income", {}).get(y),
            fig["points"].get("equity", {}).get(y),
            debt(fig, y),
        )
        if op is None or equity is None or owed is None:
            continue
        tax = fig["flows"].get("income_tax", {}).get(y)
        if tax is not None and net is not None and net + tax > 0:
            rate = min(TAX_RANGE[1], max(TAX_RANGE[0], tax / (net + tax)))
        else:
            rate = FLAT_TAX
            flat.append(y)
        before = fig["years"][fig["years"].index(y) - 1] if fig["years"].index(y) else None
        earlier = None
        if before and fig["points"].get("equity", {}).get(before) is not None and debt(fig, before) is not None:
            earlier = fig["points"]["equity"][before] + debt(fig, before)
        capital = (equity + owed + earlier) / 2 if earlier is not None else equity + owed
        rows.append(
            {
                "year": y,
                "roic_pct": round(op * (1 - rate) / capital * 100, 2) if capital > 0 else None,
                "tax_rate_pct": round(rate * 100, 1),
                "capital": capital,
            }
        )
    if len(rows) < YEARS:
        return _gate(1, NO_DATA, f"Only {len(rows)} of {YEARS} years have operating income, equity and debt in the filings.", years=rows)
    notes = [DEBT_NOTE]
    if flat:
        notes.append(f"No tax figure for {len(flat)} of {YEARS} years, so a flat {FLAT_TAX:.0%} was used there.")
    if any(r["roic_pct"] is None for r in rows):
        gone = sum(1 for r in rows if r["roic_pct"] is None)
        line = f"In {gone} of {YEARS} years the company's equity plus debt is zero or less, usually because it bought back more stock than it had equity."
        return _gate(1, NO_DATA, f"{line} A return on nothing cannot be stated, so this reads no data, not a pass.", years=rows, notes=notes)
    avg, low = sum(r["roic_pct"] for r in rows) / len(rows), min(r["roic_pct"] for r in rows)
    ok = avg >= lim["roic_avg_pct"] and low >= lim["roic_min_pct"]
    line = f"Return on capital averaged {avg:.1f}% over {YEARS} years, lowest year {low:.1f}%."
    return _gate(1, PASS if ok else FAIL, line, avg, "pct", lowest_pct=round(low, 2), years=rows, notes=notes)


def gate_debt(fig: dict, lim: dict) -> dict:
    if not fig["years"]:
        return _gate(2, NO_DATA, "No annual filing figures yet.")
    y = fig["years"][-1]
    owed, cash, op = debt(fig, y), fig["points"].get("cash", {}).get(y), fig["flows"].get("operating_income", {}).get(y)
    da = fig["flows"].get("depreciation_amortization", {}).get(y)
    if owed is None or cash is None or op is None:
        missing = [n for n, v in (("debt", owed), ("cash", cash), ("operating income", op)) if v is None]
        return _gate(2, NO_DATA, f"The latest annual filing gives no {' or '.join(missing)} figure the desk can read.", year=y)
    net = owed - cash
    detail = {"year": y, "debt": owed, "cash": cash, "operating_income": op, "depreciation_amortization": da, "notes": [DEBT_NOTE]}
    if net <= 0:
        return _gate(2, PASS, "More cash than debt.", 0.0, "x", **detail)
    earned = op + (da or 0.0)
    if earned <= 0:
        return _gate(2, FAIL, "Net debt with no operating profit to carry it.", None, "x", **detail)
    ratio = net / earned
    if da is None and ratio > lim["net_debt_to_ebitda"]:
        return _gate(2, NO_DATA, "No depreciation figure in the filing, and on operating income alone the debt is over the limit.", ratio, "x", **detail)
    said = "EBITDA" if da is not None else "operating income (no depreciation figure, so this overstates it)"
    return _gate(2, PASS if ratio <= lim["net_debt_to_ebitda"] else FAIL, f"Net debt is {ratio:.1f} times {said}.", ratio, "x", **detail)


def gate_growth(fig: dict, lim: dict) -> dict:
    span = int(lim["growth_years"])
    years = fig["years"]
    if len(years) <= span:
        return _gate(3, NO_DATA, f"Fewer than {span + 1} fiscal years in the filings.")
    first, last = years[-1 - span], years[-1]
    rev, net = fig["flows"].get("revenue", {}), fig["flows"].get("net_income", {})
    if rev.get(first) is None or rev.get(last) is None or net.get(first) is None or net.get(last) is None:
        return _gate(3, NO_DATA, "Revenue or net income is missing at one end of the four years.", first=first, last=last)
    if rev[first] <= 0 or net[first] <= 0:
        return _gate(3, NO_DATA, f"No positive revenue and profit in the base year {first[:4]}, so a growth rate cannot be stated.", first=first, last=last)
    if net[last] <= 0:
        return _gate(3, FAIL, f"A loss in the latest year {last[:4]}.", None, "pct", first=first, last=last)
    sales, earned = _cagr(rev[first], rev[last], span), _cagr(net[first], net[last], span)
    ok = sales >= lim["revenue_growth_pct"] and earned >= lim["earnings_growth_pct"]
    line = f"Revenue {sales:+.1f}% and net income {earned:+.1f}% a year over {span} years."
    return _gate(3, PASS if ok else FAIL, line, earned, "pct", revenue_growth_pct=round(sales, 2), earnings_growth_pct=round(earned, 2), first=first, last=last)


def gate_shares(fig: dict, lim: dict) -> dict:
    counts, notes = share_counts(fig)
    span = int(lim["share_years"])
    years = sorted(counts)
    if len(years) <= span:
        return _gate(4, NO_DATA, f"Fewer than {span + 1} years of share counts in the filings.", notes=notes)
    first, last = years[-1 - span], years[-1]
    change = (counts[last] / counts[first] - 1) * 100
    word = "down" if change < 0 else "up"
    line = f"Share count {word} {abs(change):.1f}% over {span} years."
    return _gate(4, PASS if change <= lim["share_room_pct"] else FAIL, line, change, "pct", first=first, last=last, notes=notes)


def gate_price(conn: sqlite3.Connection, symbol: str, fig: dict, forward: dict | None, today: str) -> dict:
    counts, _ = share_counts(fig)
    years = [y for y in fig["years"][-YEARS:] if y in counts]
    net, cash_flow, capex = fig["flows"].get("net_income", {}), fig["flows"].get("operating_cash_flow", {}), fig["flows"].get("capex", {})
    raw = {y: v for cover, v in fig["points"].get("shares_outstanding", {}).items() for y in years if y <= cover and _days(y, cover) <= COVER_DAYS}
    multiples, yields, rows = [], [], []
    for y in years:
        close, _ = _close(conn, symbol, y)
        if close is None or y not in raw:
            continue
        cap = close * raw[y]
        pe = cap / net[y] if net.get(y) and net[y] > 0 else None
        free = cash_flow[y] - abs(capex[y]) if cash_flow.get(y) is not None and capex.get(y) is not None else None
        rows.append({"year": y, "trailing_pe": round(pe, 2) if pe else None, "fcf_yield_pct": round(free / cap * 100, 2) if free is not None else None})
        if pe:
            multiples.append(pe)
        if free is not None:
            yields.append(free / cap * 100)
    avg_pe = sum(multiples) / len(multiples) if len(multiples) >= 3 else None
    avg_yield = sum(yields) / len(yields) if len(yields) >= 3 else None
    now_pe = forward["forward_pe"] if forward and forward.get("forward_pe") and forward["age_days"] <= EST_MAX_AGE else None
    close, price_day = _close(conn, symbol, today)
    latest = fig["years"][-1] if fig["years"] else None
    now_yield = None
    if close and latest in raw and cash_flow.get(latest) is not None and capex.get(latest) is not None:
        now_yield = (cash_flow[latest] - abs(capex[latest])) / (close * raw[latest]) * 100
    detail = {
        "forward_pe": now_pe,
        "forward_day": forward.get("day") if forward else None,
        "average_pe": round(avg_pe, 2) if avg_pe else None,
        "average_pe_kind": "trailing",
        "fcf_yield_pct": round(now_yield, 2) if now_yield is not None else None,
        "average_fcf_yield_pct": round(avg_yield, 2) if avg_yield is not None else None,
        "price_day": price_day,
        "years": rows,
        "notes": ["The five-year average is of trailing P/E at each fiscal year end; the desk has kept forward P/E only since it began asking."],
    }
    dear = None if now_pe is None or avg_pe is None else now_pe > avg_pe
    thin = None if now_yield is None or avg_yield is None else now_yield < avg_yield
    if dear is False or thin is False:
        said = (
            f"Forward P/E {now_pe:.1f} against a {avg_pe:.1f} average."
            if dear is False
            else f"Free-cash-flow yield {now_yield:.1f}% against a {avg_yield:.1f}% average."
        )
        return _gate(5, PASS, said, now_pe, "x", **detail)
    if dear and thin:
        line = f"Forward P/E {now_pe:.1f} is above its {avg_pe:.1f} average and the free-cash-flow yield {now_yield:.1f}% is below its {avg_yield:.1f}%."
        return _gate(5, FAIL, line, now_pe, "x", **detail)
    missing = []
    if now_pe is None:
        missing.append("a forward P/E from the last week")
    if avg_pe is None:
        missing.append("three years of trailing P/E")
    if now_yield is None or avg_yield is None:
        missing.append("free cash flow against price")
    return _gate(5, NO_DATA, f"Missing: {', '.join(missing)}.", now_pe, "x", **detail)


def gate_flags(conn: sqlite3.Connection, symbol: str, today: str) -> dict:
    if not _has(conn, "filings") or conn.execute("SELECT 1 FROM filings WHERE symbol=? LIMIT 1", (symbol,)).fetchone() is None:
        return _gate(6, NO_DATA, "No filings loaded for this company yet.")
    since = (date.fromisoformat(today) - timedelta(days=FLAG_DAYS)).isoformat()
    rows = list(
        conn.execute(
            "SELECT accession, form, filed, items, url FROM filings WHERE symbol=? AND form IN ('8-K', '8-K/A') AND filed>=? ORDER BY filed DESC",
            (symbol, since),
        )
    )
    if rows and all(r["items"] is None for r in rows):
        return _gate(6, NO_DATA, "The filings on hand were loaded before the desk kept their item numbers; the next nightly load fills them.")
    cleared = {r[0] for r in conn.execute("SELECT accession FROM gate_flags")} if _has(conn, "gate_flags") else set()
    flags = []
    for r in rows:
        hit = [i for i in str(r["items"] or "").split(",") if i.strip() in FLAG_ITEMS]
        if hit:
            flags.append(
                {
                    "accession": r["accession"],
                    "filed": r["filed"],
                    "items": [i.strip() for i in hit],
                    "what": [FLAG_ITEMS[i.strip()] for i in hit],
                    "url": r["url"],
                    "cleared": r["accession"] in cleared,
                }
            )
    waiting = [f for f in flags if not f["cleared"]]
    if waiting:
        said = " and ".join(sorted({w for f in waiting for w in f["what"]}))
        return _gate(6, FLAGGED, f"Flagged, your call: {said} filed on {waiting[0]['filed']}.", len(waiting), "flags", flags=flags, days=FLAG_DAYS)
    line = (
        f"No auditor, restatement or leadership filing in the last {FLAG_DAYS} days."
        if not flags
        else f"{len(flags)} flagged filing{'s' if len(flags) != 1 else ''}, all cleared by you."
    )
    return _gate(6, PASS, line, 0, "flags", flags=flags, days=FLAG_DAYS)


def gate_lookthrough(conn: sqlite3.Connection, symbol: str, lim: dict) -> dict:
    if not _has(conn, "lookthrough") or conn.execute("SELECT 1 FROM lookthrough LIMIT 1").fetchone() is None:
        return _gate(7, NO_DATA, "The funds' holdings are not loaded yet; the weekly look-through job fills them.")
    as_of = conn.execute("SELECT max(as_of) FROM lookthrough").fetchone()[0]
    inside = 0.0
    for r in conn.execute("SELECT holding, weight, direct FROM lookthrough"):
        if _norm(r["holding"]) == _norm(symbol):
            inside += r["weight"] - r["direct"]
    ok = inside < lim["lookthrough_pct"]
    return _gate(7, PASS if ok else FAIL, f"{inside:.1f}% of what you hold is already this company through the funds.", inside, "pct", as_of=as_of)


# ---- One company, then the list ----


def limits(plan: dict | None) -> dict:
    out = dict(LIMITS)
    for g in (plan or {}).get("gates") or []:
        if isinstance(g, dict) and isinstance(g.get("params"), dict):
            out |= {k: float(v) for k, v in g["params"].items() if k in LIMITS and isinstance(v, int | float)}
    return out


def _verdict(gates: list[dict]) -> str:
    by = {s: [g["n"] for g in gates if g["status"] == s] for s in (FAIL, FLAGGED, NO_DATA)}

    def listed(ns: list[int]) -> str:
        return f"gate {ns[0]}" if len(ns) == 1 else "gates " + ", ".join(str(n) for n in ns[:-1]) + f" and {ns[-1]}"

    if by[FAIL]:
        return f"Fails {listed(by[FAIL])}"
    if by[FLAGGED]:
        return "Flagged, your call"
    if by[NO_DATA]:
        return f"No data on {listed(by[NO_DATA])}"
    return "Passes today"


def score(conn: sqlite3.Connection, row: dict, lim: dict, forward: dict | None, today: str, held: set[str]) -> dict:
    symbol = row["symbol"]
    fig = figures(conn, symbol)
    gates = [
        gate_roic(fig, lim),
        gate_debt(fig, lim),
        gate_growth(fig, lim),
        gate_shares(fig, lim),
        gate_price(conn, symbol, fig, forward, today),
        gate_flags(conn, symbol, today),
        gate_lookthrough(conn, symbol, lim),
    ]
    passed = sum(1 for g in gates if g["status"] == PASS)
    price = gates[4]["detail"]
    cheap = price["forward_pe"] / price["average_pe"] if price.get("forward_pe") and price.get("average_pe") else None
    return row | {
        "held": any(_norm(h) == _norm(symbol) for h in held),
        "passed": passed,
        "of": OF,
        "passes_today": passed == OF,
        "verdict": _verdict(gates),
        "price_to_average": round(cheap, 3) if cheap is not None else None,
        "fiscal_year_end": fig["years"][-1] if fig["years"] else None,
        "filed": fig["filed"],
        "gates": gates,
    }


def _order(r: dict) -> tuple:
    fails = sum(1 for g in r["gates"] if g["status"] == FAIL)
    return (not r["passes_today"], -r["passed"], fails, r["price_to_average"] if r["price_to_average"] is not None else float("inf"), r["symbol"])


def build(conn: sqlite3.Connection, plan: dict | None, forward: dict[str, dict], today: str) -> dict:
    view = {"as_of": today, "status": "not_ready", "note": None, "disclosure": (plan or {}).get("disclosure"), "rows": []}
    if not plan:
        return view | {"note": NO_PLAN}
    names_ = scored(plan, conn, _funds(conn))
    if not names_:
        return view | {"note": NO_NAMES}
    held = set()
    if _has(conn, "holdings_daily"):
        day = conn.execute("SELECT max(date) FROM holdings_daily").fetchone()[0]
        held = {r[0] for r in conn.execute("SELECT DISTINCT symbol FROM holdings_daily WHERE date=? AND is_cash=0", (day,))} if day else set()
    lim = limits(plan)
    rows = sorted((score(conn, r, lim, forward.get(r["symbol"]), today, held) for r in names_), key=_order)
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    said = {g["n"]: g for g in plan.get("gates") or [] if isinstance(g, dict) and isinstance(g.get("n"), int)}
    return view | {
        "status": "ok",
        "plan": {"name": plan.get("plan"), "written": plan.get("written")},
        "gates": [{"n": n, "short": (said.get(n) or {}).get("short"), "rule": (said.get(n) or {}).get("rule")} for n in range(1, OF + 1)],
        "limits": lim,
        "counts": {
            "names": len(rows),
            "passing": sum(1 for r in rows if r["passes_today"]),
            "flagged": sum(1 for r in rows if any(g["status"] == FLAGGED for g in r["gates"])),
            "no_data": sum(1 for r in rows if any(g["status"] == NO_DATA for g in r["gates"])),
        },
        "rows": rows,
        "caveats": [
            "Figures are from each company's annual filings with the SEC. A company that files under other accounting rules has no figures here.",
            "Gate 6 only flags filings. It does not judge them: read the filing, then clear the flag or leave it.",
            "Ranked by gates passed, then by forward P/E against the company's own average.",
        ],
    }


def run(conn: sqlite3.Connection, cfg: Config, *, now: datetime | None = None) -> dict:
    from desk.engine import flight

    now = now or datetime.now(UTC)
    today = et_day(now)
    plan = flight.plan(cfg)
    names_ = scored(plan, conn, _funds(conn))
    berkshire = str(((plan or {}).get("berkshire") or {}).get("symbol") or "").upper()
    backfill.add_symbols(conn, [r["symbol"] for r in names_] + ([berkshire] if berkshire else []), ROLE, now=now)
    forward = estimates.latest(cfg, [r["symbol"] for r in names_], as_of=today, conn=conn)
    view = build(conn, plan, forward, today)
    with conn:
        conn.execute("INSERT OR REPLACE INTO engine_views VALUES (?, ?, ?)", (NAME, today, json.dumps(view)))
    counts = view.get("counts") or {}
    return {"ok": True, "names": counts.get("names", 0), "passing": counts.get("passing", 0), "note": view["note"]}


def set_flag(conn: sqlite3.Connection, cfg: Config, accession: str, cleared: bool, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    row = conn.execute("SELECT symbol FROM filings WHERE accession=?", (accession,)).fetchone() if _has(conn, "filings") else None
    if row is None:
        raise ValueError("That filing is not one the desk holds.")
    with conn:
        if cleared:
            conn.execute("INSERT OR REPLACE INTO gate_flags VALUES (?, ?, ?)", (accession, row[0], now.isoformat(timespec="seconds")))
        else:
            conn.execute("DELETE FROM gate_flags WHERE accession=?", (accession,))
    run(conn, cfg, now=now)
    return {"accession": accession, "symbol": row[0], "cleared": cleared}
