import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta

from desk.config import Config
from desk.db import connect
from desk.engine import backfill, estimates, research
from desk.engine.market import et_day

NAME = "gates"
ROLE = "gates"
OF = 7
YEARS = 5
ANNUAL_FORMS = research.ANNUAL_FORMS
YEAR_DAYS = research.YEAR_DAYS
COVER_DAYS = 150
PRICE_DAYS = 10
RATE_DAYS = 21
RATES = {"EUR": "DEXUSEU"}
FLAT_TAX = 0.21
TAX_RANGE = (0.0, 0.5)
SPLITS = (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 50)
SPLIT_ROOM = 0.04
EST_MAX_AGE = 7
DEBT_FREE_INTEREST = 0.02
PRICE_TABLES = ("prices_daily", "price_bars")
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
DEBT_NOTE = "Debt is the largest total the debt lines support, so leverage errs high. With no balance-sheet line, the notes' fair value or face amount."
NO_DEBT_NOTE = "Where a year's filing has no debt line and interest paid is under 2% of operating income, debt is read as zero."
PRETAX_NOTE = "The filing has no operating income line, so pre-tax income plus interest paid stands in for it."
NO_PLAN = "No flight plan is loaded yet, so there is no watchlist to score."
NO_NAMES = "The flight plan lists no companies to score."
NO_RUN = "The flight plan is loaded. Its companies are scored on the Desk's first engine run."
RATE_NOTE = "The filings are in {money}. Each year's figures are turned into dollars at the rate on that fiscal year end (FRED)."
SCORED_NOW = "Scored just now from the figures the Desk already holds. A gate with no figure yet fills in after the next research run."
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
    units: dict[str, int] = {}
    if not _has(conn, "fundamentals"):
        return {"years": [], "flows": {}, "points": {}, "filed": None, "currency": None, "operating_from_pretax": []}
    for r in conn.execute("SELECT concept, start, period_end, form, filed, value, unit FROM fundamentals WHERE symbol=?", (symbol,)):
        if r["form"] not in ANNUAL_FORMS:
            continue
        filed = r["filed"] or ""
        if r["concept"] in ("revenue", "net_income"):
            units[r["unit"]] = units.get(r["unit"], 0) + 1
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
    told = {c: {d: v for d, (_, v) in rows.items()} for c, rows in flows.items()}
    operating, stood_in = told.setdefault("operating_income", {}), []
    for y, pretax in told.get("pretax_income", {}).items():
        if y not in operating:
            operating[y] = pretax + abs(told.get("interest_expense", {}).get(y) or 0.0)
            stood_in.append(y)
    return {
        "years": years,
        "flows": told,
        "points": {c: {d: v for d, (_, v) in rows.items()} for c, rows in points.items()},
        "filed": newest,
        "currency": max(units, key=units.get) if units else None,
        "operating_from_pretax": sorted(stood_in),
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
    if not totals and get("debt_stand_in") is not None:
        totals.append(get("debt_stand_in"))
    return max(totals) if totals else None


def owed(fig: dict, year: str) -> tuple[float | None, bool]:
    stated = debt(fig, year)
    if stated is not None:
        return stated, False
    if fig["points"].get("equity", {}).get(year) is None:
        return None, False
    earned = fig["flows"].get("operating_income", {}).get(year)
    paid = abs(fig["flows"].get("interest_expense", {}).get(year) or 0.0)
    if paid and (earned is None or earned <= 0 or paid > DEBT_FREE_INTEREST * earned):
        return None, False
    return 0.0, True


def _notes(fig: dict, years: list[str], read_as_zero: bool) -> list[str]:
    out = [DEBT_NOTE]
    if read_as_zero:
        out.append(NO_DEBT_NOTE)
    if any(y in fig.get("operating_from_pretax", []) for y in years):
        out.append(PRETAX_NOTE)
    return out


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
    best = None
    for table in PRICE_TABLES:
        if _has(conn, table):
            row = conn.execute(f"SELECT close, date FROM {table} WHERE symbol=? AND date<=? AND close > 0 ORDER BY date DESC LIMIT 1", (symbol, day)).fetchone()
            if row is not None and (best is None or row[1] > best[1]):
                best = (row[0], row[1])
    if best is None or _days(best[1], day) > PRICE_DAYS:
        return None, None
    return best


# ---- The gates ----


def _gate(n: int, status: str, line: str, value: float | None = None, unit: str | None = None, **detail) -> dict:
    return {"n": n, "status": status, "value": round(value, 2) if value is not None else None, "unit": unit, "line": line, "detail": detail}


def _cagr(first: float, last: float, years: int) -> float:
    return ((last / first) ** (1 / years) - 1) * 100


def gate_roic(fig: dict, lim: dict) -> dict:
    years = fig["years"][-YEARS:]
    rows, flat, zero = [], [], False
    for y in years:
        op, net, equity = fig["flows"].get("operating_income", {}).get(y), fig["flows"].get("net_income", {}).get(y), fig["points"].get("equity", {}).get(y)
        due, assumed = owed(fig, y)
        if op is None or equity is None or due is None:
            continue
        zero = zero or assumed
        tax = fig["flows"].get("income_tax", {}).get(y)
        if tax is not None and net is not None and net + tax > 0:
            rate = min(TAX_RANGE[1], max(TAX_RANGE[0], tax / (net + tax)))
        else:
            rate = FLAT_TAX
            flat.append(y)
        before = fig["years"][fig["years"].index(y) - 1] if fig["years"].index(y) else None
        earlier = None
        if before and fig["points"].get("equity", {}).get(before) is not None and owed(fig, before)[0] is not None:
            earlier = fig["points"]["equity"][before] + owed(fig, before)[0]
            zero = zero or owed(fig, before)[1]
        capital = (equity + due + earlier) / 2 if earlier is not None else equity + due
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
    notes = _notes(fig, years, zero)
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
    (due, assumed), cash, op = owed(fig, y), fig["points"].get("cash", {}).get(y), fig["flows"].get("operating_income", {}).get(y)
    da = fig["flows"].get("depreciation_amortization", {}).get(y)
    if due is None or cash is None or op is None:
        missing = [n for n, v in (("debt", due), ("cash", cash), ("operating income", op)) if v is None]
        return _gate(2, NO_DATA, f"The latest annual filing gives no {' or '.join(missing)} figure the desk can read.", year=y)
    net = due - cash
    detail = {"year": y, "debt": due, "cash": cash, "operating_income": op, "depreciation_amortization": da, "notes": _notes(fig, [y], assumed)}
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


def _rate(conn: sqlite3.Connection, money: str | None, day: str) -> float | None:
    if money in (None, "USD"):
        return 1.0
    series = RATES.get(money)
    if not series or not _has(conn, "macro_daily"):
        return None
    row = conn.execute("SELECT date, value FROM macro_daily WHERE series=? AND date<=? AND value > 0 ORDER BY date DESC LIMIT 1", (series, day)).fetchone()
    return row[1] if row is not None and _days(row[0], day) <= RATE_DAYS else None


def _of(n: int, span: list[str]) -> str:
    return f"{n} of {len(span)} fiscal year ends"


def _short(span: list[str], unpriced: list[str], uncounted: list[str], unrated: list[str], money: str | None) -> str | None:
    said = []
    if not span:
        return "no fiscal years in the filings"
    if uncounted:
        said.append(f"no share count near {_of(len(uncounted), span)}")
    if unpriced:
        said.append(f"no share price at {_of(len(unpriced), span)}")
    if unrated:
        said.append(f"no {money} exchange rate at {_of(len(unrated), span)}")
    return " and ".join(said) or None


def _listed(missing: list[tuple[str, str | None]]) -> str:
    groups: list[tuple[list[str], str | None]] = []
    for what, cause in missing:
        if groups and cause and groups[-1][1] == cause:
            groups[-1][0].append(what)
        else:
            groups.append(([what], cause))
    return ", ".join(" and ".join(whats) + (f" ({cause})" if cause else "") for whats, cause in groups)


def gate_price(conn: sqlite3.Connection, symbol: str, fig: dict, forward: dict | None, today: str) -> dict:
    span = fig["years"][-YEARS:]
    net, cash_flow, capex = fig["flows"].get("net_income", {}), fig["flows"].get("operating_cash_flow", {}), fig["flows"].get("capex", {})
    raw = {y: v for cover, v in fig["points"].get("shares_outstanding", {}).items() for y in span if v > 0 and y <= cover and _days(y, cover) <= COVER_DAYS}
    multiples, yields, rows = [], [], []
    money = fig.get("currency")
    uncounted, unpriced, unrated = [y for y in span if y not in raw], [], []
    for y in span:
        if y not in raw:
            continue
        close, _ = _close(conn, symbol, y)
        rate = _rate(conn, money, y)
        if close is None:
            unpriced.append(y)
        elif rate is None:
            unrated.append(y)
        if close is None or rate is None:
            continue
        cap = close * raw[y]
        pe = cap / (net[y] * rate) if net.get(y) and net[y] > 0 else None
        free = (cash_flow[y] - abs(capex[y])) * rate if cash_flow.get(y) is not None and capex.get(y) is not None else None
        rows.append({"year": y, "trailing_pe": round(pe, 2) if pe else None, "fcf_yield_pct": round(free / cap * 100, 2) if free is not None else None})
        if pe:
            multiples.append(pe)
        if free is not None:
            yields.append(free / cap * 100)
    avg_pe = sum(multiples) / len(multiples) if len(multiples) >= 3 else None
    avg_yield = sum(yields) / len(yields) if len(yields) >= 3 else None
    now_pe = forward["forward_pe"] if forward and forward.get("forward_pe") and forward["age_days"] <= EST_MAX_AGE else None
    close, price_day = _close(conn, symbol, today)
    latest = span[-1] if span else None
    rate_now = _rate(conn, money, today)
    now_yield = None
    if close and rate_now and latest in raw and cash_flow.get(latest) is not None and capex.get(latest) is not None:
        now_yield = (cash_flow[latest] - abs(capex[latest])) * rate_now / (close * raw[latest]) * 100
    notes = ["The five-year average is of trailing P/E at each fiscal year end; the desk has kept forward P/E only since it began asking."]
    if money not in (None, "USD") and rows:
        notes.append(RATE_NOTE.format(money=money))
    detail = {
        "forward_pe": now_pe,
        "forward_day": forward.get("day") if forward else None,
        "average_pe": round(avg_pe, 2) if avg_pe else None,
        "average_pe_kind": "trailing",
        "fcf_yield_pct": round(now_yield, 2) if now_yield is not None else None,
        "average_fcf_yield_pct": round(avg_yield, 2) if avg_yield is not None else None,
        "price_day": price_day,
        "currency": money,
        "years": rows,
        "short": {
            "no_share_count": uncounted,
            "no_price": unpriced,
            "no_rate": unrated,
            "no_net_income": [y for y in span if net.get(y) is None],
            "no_operating_cash_flow": [y for y in span if cash_flow.get(y) is None],
            "no_capex": [y for y in span if capex.get(y) is None],
        },
        "notes": notes,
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
    why = _short(span, unpriced, uncounted, unrated, money)
    missing: list[tuple[str, str | None]] = []
    if now_pe is None:
        missing.append(("a forward P/E from the last week", None))
    if avg_pe is None:
        unread = "no net income figure in those years" if not any(net.get(y) is not None for y in span) else "a profit in fewer than three of those years"
        missing.append(("three years of trailing P/E", why or unread))
    if now_yield is None or avg_yield is None:
        lines = [word for word, flow in (("operating cash flow", cash_flow), ("capital spending", capex)) if sum(flow.get(y) is not None for y in span) < 3]
        if lines and span:
            cause = f"the Desk reads {' and '.join(lines)} for fewer than three of those years"
        else:
            cause = why or ("no share price in the last ten days" if not close else "the latest year has no cash flow figures")
        missing.append(("free cash flow against price", cause))
    return _gate(5, NO_DATA, f"Missing: {_listed(missing)}.", now_pe, "x", **detail)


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
    scored_ = sum(1 for g in gates if g["status"] != NO_DATA)
    said = str(row.get("plan_status") or "").strip().lower()
    price = gates[4]["detail"]
    cheap = price["forward_pe"] / price["average_pe"] if price.get("forward_pe") and price.get("average_pe") else None
    return row | {
        "held": any(_norm(h) == _norm(symbol) for h in held),
        "passed": passed,
        "scored": scored_,
        "of": OF,
        "plan_says": f"Plan says {said}" if said and scored_ < OF else None,
        "passes_today": passed == OF,
        "verdict": _verdict(gates),
        "price_to_average": round(cheap, 3) if cheap is not None else None,
        "fiscal_year_end": fig["years"][-1] if fig["years"] else None,
        "filed": fig["filed"],
        "gates": gates,
    }


def headline(counts: dict) -> str:
    parts = [f"{counts['passing']} of {counts['scored']} fully scored pass today" if counts["scored"] else "None fully scored yet"]
    if counts["flagged"]:
        parts.append(f"{counts['flagged']} flagged")
    if counts["no_data"]:
        parts.append(f"{counts['no_data']} short on data")
    return " · ".join(parts)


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
    counts = {
        "names": len(rows),
        "scored": sum(1 for r in rows if r["scored"] == OF),
        "passing": sum(1 for r in rows if r["passes_today"]),
        "flagged": sum(1 for r in rows if any(g["status"] == FLAGGED for g in r["gates"])),
        "no_data": sum(1 for r in rows if any(g["status"] == NO_DATA for g in r["gates"])),
    }
    return view | {
        "status": "ok",
        "plan": {"name": plan.get("plan"), "written": plan.get("written")},
        "gates": [{"n": n, "short": (said.get(n) or {}).get("short"), "rule": (said.get(n) or {}).get("rule")} for n in range(1, OF + 1)],
        "limits": lim,
        "counts": counts,
        "headline": headline(counts),
        "rows": rows,
        "caveats": [
            "Figures are from each company's annual filings with the SEC, under US or international accounting rules.",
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


def view(cfg: Config, *, now: datetime | None = None) -> dict:
    from desk.engine import flight

    plan = flight.plan(cfg)
    empty = {"as_of": None, "status": "not_ready", "note": NO_PLAN if not plan else NO_RUN, "disclosure": (plan or {}).get("disclosure"), "rows": []}
    if not plan or not cfg.desk_db.exists():
        return empty
    conn = connect(cfg.desk_db, readonly=True)
    try:
        row = conn.execute("SELECT body FROM engine_views WHERE name=?", (NAME,)).fetchone() if _has(conn, "engine_views") else None
        kept = json.loads(row[0]) if row else None
        asked = sorted(r["symbol"] for r in scored(plan, conn, _funds(conn)))
        loaded = {"name": plan.get("plan"), "written": plan.get("written")}
        if kept and kept.get("status") == "ok" and kept.get("plan") == loaded and sorted(r["symbol"] for r in kept.get("rows") or []) == asked:
            return kept | {"scored": "run"}
        today = et_day(now or datetime.now(UTC))
        built = build(conn, plan, estimates.latest(cfg, asked, as_of=today, conn=conn), today)
        return built | {"scored": "now", "note": built["note"] or SCORED_NOW}
    finally:
        conn.close()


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
