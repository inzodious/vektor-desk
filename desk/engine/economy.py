import csv
import io
import json
import math
import sqlite3
import time
from bisect import bisect_right
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

from desk.engine.market import ProviderError

NAME = "economy"
PROVIDER = "economy"
REFRESH_HOURS = 20
DAY_HOURS = 4
GAP = 0.25
LATE_DAYS = 3
ET = ZoneInfo("America/New_York")

TREASURY = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all"
    "?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv"
)
BLS = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
NYFED = "https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json"
BOARD_FX = "https://www.federalreserve.gov/datadownload/Output.aspx"
BOARD_FX_PACK = "60f32914ab61dfab590e0e470153e3ae"
BOARD_FX_EUR = "RXI$US_N.B.EU"
BOARD_CREDIT = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"

YIELDS = {"3 Mo": "DGS3MO", "2 Yr": "DGS2", "5 Yr": "DGS5", "10 Yr": "DGS10", "30 Yr": "DGS30"}
LABOR = {
    "CUSR0000SA0": "CPIAUCSL",
    "CUSR0000SA0L1E": "CPILFESL",
    "LNS14000000": "UNRATE",
    "CES0000000001": "PAYEMS",
    "CES0500000003": "CES0500000003",
    "JTS000000000000000JOL": "JTSJOL",
}
POLICY = ("EFFR", "DFEDTARL", "DFEDTARU")
CREDIT = ("GZ_SPREAD", "RECESSION_ODDS")
FX = ("DEXUSEU",)
MONTHLY = {*LABOR.values(), *CREDIT}
YIELDS_FROM, POLICY_FROM, FX_FROM = 1990, "2000-07-03", "01/01/2000"
LABOR_SPAN = 10
LABOR_SAVED = Path(__file__).with_name("economy_labor.json")
WORDS = {
    "yields": "Treasury yields",
    "labor": "prices and jobs",
    "policy": "the Fed's rate",
    "euro": "the euro rate",
    "credit": "the credit spread and recession odds",
}
LABOR_LIMIT = "Labor Statistics has given out its free asks for today"
ALWAYS, FIRST, NEVER = "always", "first", "never"
RETIRED = ("BAMLH0A0HYM2", "VIXCLS")
RETIRED_METRICS = ("macro.hy_spread", "macro.vix")

SOURCES = [
    {"name": "US Treasury", "what": "Treasury yields", "url": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates"},
    {
        "name": "Bureau of Labor Statistics",
        "what": "Prices, jobs and pay",
        "url": "https://www.bls.gov/developers/",
        "notice": "BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov.",
    },
    {
        "name": "New York Fed",
        "what": "The Fed's rate",
        "url": "https://www.newyorkfed.org/markets/reference-rates/effr",
        "notice": "The EFFR is subject to the Terms of Use posted at newyorkfed.org. The New York Fed is not responsible for publication of the EFFR by "
        "Vektor Desk, does not sanction or endorse any particular republication, and has no liability for your use.",
    },
    {
        "name": "Federal Reserve Board",
        "what": "Credit spread, recession odds and the euro",
        "url": "https://www.federalreserve.gov/econresdata/notes/feds-notes/2016/updating-the-recession-risk-and-the-excess-bond-premium-20161006.html",
    },
]

# ---- Release dates ----

RELEASES = {
    "Jobs report": (
        "https://www.bls.gov/schedule/news_release/empsit.htm",
        "2027-01-08 2027-02-05 2027-03-05 2027-04-02 2027-05-07 2027-06-04 2027-07-02 2027-08-06 2027-09-03 2027-10-08 2027-11-05 2027-12-03",
    ),
    "Inflation report": (
        "https://www.bls.gov/schedule/news_release/cpi.htm",
        "2027-01-13 2027-02-11 2027-03-10 2027-04-13 2027-05-12 2027-06-10 2027-07-14 2027-08-11 2027-09-14 2027-10-14 2027-11-10 2027-12-10",
    ),
    "Fed rate decision": (
        "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
        "2027-01-27 2027-03-17 2027-04-28 2027-06-09 2027-07-28 2027-09-15 2027-10-27 2027-11-17",
    ),
}

# ---- Lines a gauge can cross ----

SAHM_WATCH, SAHM_STRESS = 0.3, 0.5
ODDS_WATCH, ODDS_STRESS = 30.0, 50.0
CREDIT_WATCH, CREDIT_STRESS = 75.0, 90.0
CREDIT_MONTHS = 120
INFLATION_WATCH = 4.0
FED_GOAL = 2.0
GAUGES = {
    "jobs": "unemployment",
    "recession_odds": "recession odds",
    "credit": "the corporate bond spread",
    "inflation": "inflation",
    "payrolls": "jobs added",
    "curve": "the yield curve",
}
ENOUGH = 3
STEADY, WATCH, STRESS = "Steady", "Watch", "Stress"
TONES = {STEADY: "good", WATCH: "watch", STRESS: "watch"}
RECORD_FROM = "1990-02"
NEW_DAYS = 14
NOT_READY = "The economy numbers are not in yet. They load on the next nightly research run."
EMPTY = {
    "status": "not_ready",
    "note": NOT_READY,
    "as_of": None,
    "badge": None,
    "tone": "plain",
    "recession_odds_pct": None,
    "line": None,
    "waiting_for": [],
    "rows": [],
    "changed": [],
    "next": [],
    "record": None,
    "sources": SOURCES,
}


# ---- Fetch ----


def _text(http, url: str, who: str, params: dict | None = None) -> str:
    res = http.get(url, params=params, timeout=90)
    if res.status_code != 200:
        raise ProviderError(f"{who} {res.status_code}")
    return res.text


def _number(raw) -> float | None:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _us_day(raw: str) -> str:
    m, d, y = raw.strip().split("/")
    return date(int(y), int(m), int(d)).isoformat()


def treasury(http, years: list[int], *, sleep=time.sleep) -> list[tuple[str, str, float]]:
    out: list[tuple[str, str, float]] = []
    for k, year in enumerate(years):
        if k:
            sleep(GAP)
        try:
            table = csv.DictReader(io.StringIO(_text(http, TREASURY.format(year=year), "Treasury")))
        except ProviderError:
            if len(years) > 1 and year == years[-1]:
                continue
            raise
        if "10 Yr" not in (table.fieldnames or ()):
            raise ProviderError("Treasury sent something other than the yield table")
        for row in table:
            day = _us_day(row["Date"])
            out += [(series, day, v) for col, series in YIELDS.items() if (v := _number(row.get(col))) is not None]
    return out


def labor(http, year: int) -> list[tuple[str, str, float]]:
    out: list[tuple[str, str, float]] = []
    ask = {"seriesid": list(LABOR), "startyear": str(year - LABOR_SPAN + 1), "endyear": str(year)}
    res = http.post(BLS, json=ask, timeout=90)
    if res.status_code != 200:
        raise ProviderError(f"Labor Statistics {res.status_code}")
    body = res.json()
    if body.get("status") != "REQUEST_SUCCEEDED":
        said = "; ".join(map(str, body.get("message") or ["no"]))
        raise ProviderError(LABOR_LIMIT if "daily threshold" in said else f"Labor Statistics said {said[:160]}")
    for s in (body.get("Results") or {}).get("series") or []:
        name = LABOR.get(s.get("seriesID"))
        for o in s.get("data") or []:
            month = str(o.get("period") or "")
            v = _number(o.get("value"))
            if name and v is not None and month[:1] == "M" and "01" <= month[1:] <= "12":
                out.append((name, f"{o['year']}-{month[1:]}-01", v))
    return out


def saved_labor() -> list[tuple[str, str, float]]:
    series = json.loads(LABOR_SAVED.read_text())["series"]
    return [(name, f"{shift(s['from'], k)}-01", float(v)) for name, s in series.items() for k, v in enumerate(s["values"]) if v is not None]


def policy(http, start: str, end: str) -> list[tuple[str, str, float]]:
    res = http.get(NYFED, params={"startDate": start, "endDate": end, "type": "rate"}, timeout=90)
    if res.status_code != 200:
        raise ProviderError(f"New York Fed {res.status_code}")
    out = []
    for r in res.json().get("refRates") or []:
        low, high = _number(r.get("targetRateFrom")), _number(r.get("targetRateTo"))
        got = {"EFFR": _number(r.get("percentRate")), "DFEDTARL": low, "DFEDTARU": high if high is not None else low}
        out += [(series, str(r["effectiveDate"])[:10], v) for series, v in got.items() if v is not None]
    return out


def euro(http, until: date | None = None) -> list[tuple[str, str, float]]:
    span = {"lastobs": "", "from": FX_FROM, "to": f"{until:%m/%d/%Y}"} if until else {"lastobs": "90", "from": "", "to": ""}
    ask = {"rel": "H10", "series": BOARD_FX_PACK, **span, "filetype": "csv", "label": "include", "layout": "seriescolumn"}
    rows = list(csv.reader(io.StringIO(_text(http, BOARD_FX, "Federal Reserve", ask))))
    head = next((r for r in rows if r and r[0] == "Time Period"), None)
    if head is None or BOARD_FX_EUR not in head:
        raise ProviderError("The Federal Reserve sent something other than the exchange rates")
    i = head.index(BOARD_FX_EUR)
    return [(FX[0], r[0], v) for r in rows[rows.index(head) + 1 :] if len(r) > i and (v := _number(r[i])) is not None]


def credit(http) -> list[tuple[str, str, float]]:
    table = csv.DictReader(io.StringIO(_text(http, BOARD_CREDIT, "Federal Reserve")))
    if not {"date", "gz_spread", "est_prob"} <= set(table.fieldnames or ()):
        raise ProviderError("The Federal Reserve sent something other than the credit spread")
    out = []
    for r in table:
        spread, odds = _number(r["gz_spread"]), _number(r["est_prob"])
        day = f"{r['date'][:7]}-01"
        out += [("GZ_SPREAD", day, spread)] if spread is not None else []
        out += [("RECESSION_ODDS", day, odds * 100)] if odds is not None else []
    return out


# ---- Store ----


def plant(conn: sqlite3.Connection) -> None:
    if _last(conn, "UNRATE"):
        return
    with conn:
        conn.execute(f"DELETE FROM macro_daily WHERE series IN ({','.join('?' * len(LABOR))})", tuple(LABOR.values()))
        conn.executemany("INSERT INTO macro_daily VALUES (?, ?, ?)", saved_labor())


def _loaded(conn: sqlite3.Connection, name: str, since: str = "") -> bool:
    return conn.execute("SELECT 1 FROM api_calls WHERE provider=? AND symbol=? AND ok=1 AND at >= ? LIMIT 1", (PROVIDER, name, since)).fetchone() is not None


def _missed(conn: sqlite3.Connection, name: str, now: datetime) -> str:
    with conn:
        conn.execute("INSERT INTO api_calls (provider, at, symbol, ok) VALUES (?, ?, ?, 0)", (PROVIDER, now.isoformat(timespec="seconds"), name))
    q = "SELECT coalesce(max(CASE WHEN ok=1 THEN at END), min(at)) FROM api_calls WHERE provider=? AND symbol=?"
    return conn.execute(q, (PROVIDER, name)).fetchone()[0]


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _last(conn: sqlite3.Connection, series: str) -> str | None:
    return conn.execute("SELECT max(date) FROM macro_daily WHERE series=?", (series,)).fetchone()[0]


def _keep(conn: sqlite3.Connection, name: str, owns: tuple[str, ...], rows: list[tuple[str, str, float]], *, whole: bool, first: bool, now: datetime) -> int:
    if not rows:
        raise ProviderError("nothing came back")
    fresh = []
    if not first:
        newest = {s: _last(conn, s) or "" for s in {r[0] for r in rows} & MONTHLY}
        fresh = [(s, d, v, now.astimezone(ET).date().isoformat()) for s, d, v in rows if s in newest and d > newest[s]]
    with conn:
        if whole:
            conn.execute(f"DELETE FROM macro_daily WHERE series IN ({','.join('?' * len(owns))})", owns)
        conn.executemany("INSERT OR REPLACE INTO macro_daily VALUES (?, ?, ?)", rows)
        conn.executemany("INSERT OR IGNORE INTO economy_prints VALUES (?, ?, ?, ?)", fresh)
        conn.execute("INSERT INTO api_calls (provider, at, symbol, ok) VALUES (?, ?, ?, 1)", (PROVIDER, now.isoformat(timespec="seconds"), name))
    return len(rows)


def run(conn: sqlite3.Connection, http, *, now: datetime | None = None, hours: float = REFRESH_HOURS, sleep=time.sleep) -> dict:
    now = now or datetime.now(UTC)
    today = now.astimezone(ET).date()
    cut = (now - timedelta(hours=hours)).isoformat(timespec="seconds")

    def yields(first: bool):
        start = YIELDS_FROM if first else int((_last(conn, "DGS10") or today.isoformat())[:4])
        return treasury(http, list(range(start, today.year + 1)), sleep=sleep)

    def fed_rate(first: bool):
        start = POLICY_FROM if first else (date.fromisoformat(_last(conn, "EFFR") or today.isoformat()) - timedelta(days=14)).isoformat()
        return policy(http, start, today.isoformat())

    loads = {
        "yields": (tuple(YIELDS.values()), yields, FIRST),
        "labor": (tuple(LABOR.values()), lambda first: labor(http, today.year), NEVER),
        "policy": (POLICY, fed_rate, FIRST),
        "euro": (FX, lambda first: euro(http, today if first else None), FIRST),
        "credit": (CREDIT, lambda first: credit(http), ALWAYS),
    }
    plant(conn)
    done, missed, late = {}, {}, []
    for name, (owns, load, replaces) in loads.items():
        if _loaded(conn, name, cut):
            continue
        first = not _loaded(conn, name)
        try:
            done[name] = _keep(conn, name, owns, load(first), whole=replaces == ALWAYS or (replaces == FIRST and first), first=first, now=now)
        except (ProviderError, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            missed[name] = f"{e}" or type(e).__name__
            if _missed(conn, name, now) < (now - timedelta(days=LATE_DAYS)).isoformat(timespec="seconds"):
                late.append(name)
    retire(conn)
    body = view(conn, today.isoformat())
    why = "; ".join(dict.fromkeys(missed.values()))
    waiting = f"Waiting for {_listed([WORDS[n] for n in missed])}: {why}. The next run asks again." if missed else None
    if waiting and body["status"] != "ok":
        body["note"] = waiting
    elif waiting and body["waiting_for"]:
        body["note"] += f" {waiting}"
    with conn:
        conn.execute("INSERT OR REPLACE INTO engine_views VALUES (?, ?, ?)", (NAME, today.isoformat(), json.dumps(body)))
    out = {"ok": True, "loaded": ", ".join(done) or "nothing new", "badge": body["badge"], "missed": ", ".join(missed) or "none"}
    if late:
        return out | {"ok": False, "error": f"No new {_listed([WORDS[n] for n in late])} for more than {LATE_DAYS} days: {why}."}
    if len(missed) > 1 and not done:
        return out | {"ok": False, "error": waiting}
    return out | ({"detail": waiting} if waiting else {})


def retire(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute(f"DELETE FROM macro_daily WHERE series IN ({','.join('?' * len(RETIRED))})", RETIRED)
        conn.execute(f"DELETE FROM metric_values WHERE metric_id IN ({','.join('?' * len(RETIRED_METRICS))})", RETIRED_METRICS)


# ---- Read ----

Book = dict[str, tuple[list[str], list[float]]]


def book(conn: sqlite3.Connection, until: str) -> Book:
    out: Book = {}
    for series, day, value in conn.execute("SELECT series, date, value FROM macro_daily WHERE date <= ? ORDER BY series, date", (until,)):
        days, values = out.setdefault(series, ([], []))
        days.append(day)
        values.append(value)
    return out


def shift(month: str, by: int) -> str:
    n = int(month[:4]) * 12 + int(month[5:7]) - 1 + by
    return f"{n // 12}-{n % 12 + 1:02d}"


def at(b: Book, series: str, day: str) -> tuple[str, float] | None:
    days, values = b.get(series, ([], []))
    i = bisect_right(days, day)
    return (days[i - 1], values[i - 1]) if i else None


def _on(b: Book, series: str, month: str) -> float | None:
    got = at(b, series, f"{month}-01")
    return got[1] if got and got[0][:7] == month else None


def yearly(b: Book, series: str, month: str) -> tuple[str, float] | None:
    for back in range(3):
        m = shift(month, -back)
        new, old = _on(b, series, m), _on(b, series, shift(m, -12))
        if new is not None and old:
            return m, (new / old - 1) * 100
    return None


def sahm(b: Book, month: str) -> float | None:
    def smooth(m: str) -> float | None:
        got = [v for k in range(3) if (v := _on(b, "UNRATE", shift(m, -k))) is not None]
        return mean(got) if len(got) >= 2 else None

    now, past = smooth(month), [v for k in range(1, 13) if (v := smooth(shift(month, -k))) is not None]
    return now - min(past) if now is not None and len(past) >= 10 else None


def spread_rank(b: Book, month: str) -> float | None:
    now = _on(b, "GZ_SPREAD", month)
    past = [v for k in range(CREDIT_MONTHS) if (v := _on(b, "GZ_SPREAD", shift(month, -k))) is not None]
    return sum(v <= now for v in past) / len(past) * 100 if now is not None and len(past) >= CREDIT_MONTHS // 2 else None


def hiring(b: Book, month: str) -> float | None:
    new, old = _on(b, "PAYEMS", month), _on(b, "PAYEMS", shift(month, -3))
    return (new - old) / 3 * 1000 if new is not None and old is not None else None


def slope(b: Book, day: str) -> tuple[str, float] | None:
    long, short = at(b, "DGS10", day), at(b, "DGS3MO", day)
    return (min(long[0], short[0]), long[1] - short[1]) if long and short else None


def _newest(b: Book, series: str, day: str) -> str | None:
    got = at(b, series, day)
    return got[0][:7] if got else None


def readings(b: Book, day: str, month: str | None = None) -> dict[str, tuple[str, float]]:
    out: dict[str, tuple[str, float] | None] = {"curve": slope(b, day)}

    def monthly(key: str, series: str, fn):
        m = month or _newest(b, series, day)
        value = fn(b, m) if m else None
        out[key] = (m, value) if value is not None else None

    monthly("jobs", "UNRATE", sahm)
    monthly("recession_odds", "RECESSION_ODDS", lambda b, m: _on(b, "RECESSION_ODDS", m))
    monthly("credit", "GZ_SPREAD", spread_rank)
    monthly("payrolls", "PAYEMS", hiring)
    m = month or _newest(b, "CPIAUCSL", day)
    out["inflation"] = yearly(b, "CPIAUCSL", m) if m else None
    return {k: v for k, v in out.items() if v is not None}


def level(key: str, value: float) -> int:
    match key:
        case "jobs":
            return 2 if value >= SAHM_STRESS else int(value >= SAHM_WATCH)
        case "recession_odds":
            return 2 if value >= ODDS_STRESS else int(value >= ODDS_WATCH)
        case "credit":
            return 2 if value >= CREDIT_STRESS else int(value >= CREDIT_WATCH)
        case "inflation":
            return int(value > INFLATION_WATCH)
        case "payrolls" | "curve":
            return int(value < 0)
    return 0


def judge(levels: dict[str, int]) -> str:
    if levels.get("jobs") == 2 or levels.get("recession_odds") == 2 or sum(v == 2 for v in levels.values()) >= 2:
        return STRESS
    return WATCH if any(levels.values()) else STEADY


# ---- Past months ----


def record(conn: sqlite3.Connection, b: Book, until: str) -> dict | None:
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='factors_daily'").fetchone() is None:
        return None
    parts: dict[str, dict[str, float]] = {"mkt_rf_m": {}, "rf_m": {}}
    for series, day, value in conn.execute("SELECT series, date, value FROM factors_daily WHERE series IN ('mkt_rf_m', 'rf_m')"):
        parts[series][day[:7]] = value
    market = {m: 1 + (v + parts["rf_m"][m]) / 100 for m, v in parts["mkt_rf_m"].items() if m in parts["rf_m"]}
    seen: dict[str, list[bool]] = {STEADY: [], WATCH: [], STRESS: []}
    spells, before, month = dict.fromkeys(seen, 0), None, RECORD_FROM
    while month < until[:7]:
        after = [market.get(shift(month, k)) for k in range(1, 13)]
        got = readings(b, f"{month}-31", shift(month, -1))
        if len(got) >= len(GAUGES) - 1 and None not in after:
            badge = judge({k: level(k, v[1]) for k, v in got.items()})
            seen[badge].append(math.prod(after) > 1)
            spells[badge] += badge != before
            before = badge
        month = shift(month, 1)
    everything = [up for ups in seen.values() for up in ups]
    if len(everything) < 120:
        return None
    return {
        "since": RECORD_FROM[:4],
        "all": {"months": len(everything), "higher_pct": round(mean(everything) * 100)},
        "badges": {k: {"months": len(v), "spells": spells[k], "higher_pct": round(mean(v) * 100) if v else None} for k, v in seen.items()},
        "note": "Months overlap, so the number of spells is the honest sample size. Past figures are today's revised ones, not what was known then.",
    }


# ---- View ----


def _gap(value: float, words: str) -> str:
    return f"{words} {'up' if value > 0 else 'down'} {abs(value):.2f} points" if abs(value) >= 0.005 else f"{words} unchanged"


def _since(b: Book, series: str, day: str, days: int) -> float | None:
    now, then = at(b, series, day), at(b, series, (date.fromisoformat(day) - timedelta(days=days)).isoformat())
    return now[1] - then[1] if now and then else None


def rows(b: Book, day: str, got: dict[str, tuple[str, float]]) -> list[dict]:
    out = []

    def add(key: str, name: str, value: float, unit: str, as_of: str, line: str):
        state = ("ok", "watch", "stress")[level(key, got[key][1]) if key in got else 0]
        out.append(
            {
                "key": key,
                "name": name,
                "value": round(value, 2),
                "unit": unit,
                "as_of": as_of if len(as_of) == 10 else f"{as_of}-01",
                "line": line,
                "state": state,
            }
        )

    if "recession_odds" in got:
        m, v = got["recession_odds"]
        add(
            "recession_odds",
            "Recession odds",
            v,
            "pct",
            m,
            "A Federal Reserve staff model's odds of one in the next 12 months, from corporate bonds.",
        )
    low, high = at(b, "DFEDTARL", day), at(b, "DFEDTARU", day)
    if low and high:
        moved = _since(b, "DFEDTARU", day, 182)
        said = f", {_gap(moved, '').strip()} in 6 months" if moved is not None else ""
        add("policy_rate", "Fed rate", high[1], "pct", high[0], f"The Fed's target range is {low[1]:.2f}% to {high[1]:.2f}%{said}.")
    ten = at(b, "DGS10", day)
    if ten:
        moved = _since(b, "DGS10", day, 91)
        add("y10", "10-year Treasury", ten[1], "pct", ten[0], f"{_gap(moved, 'The yield is')} in 3 months." if moved is not None else "The yield today.")
    if "curve" in got:
        d, v = got["curve"]
        flipped = "Short rates are above long rates. Recessions have often followed, by months to years."
        add("curve", "10-year minus 3-month", v, "pts", d, flipped if v < 0 else "Long rates are above short rates, the usual order.")
    if "inflation" in got:
        m, v = got["inflation"]
        add("inflation", "Inflation, 1 year", v, "pct", m, f"Consumer prices. The Fed aims for {FED_GOAL:.0f}% on a similar measure.")
        core = yearly(b, "CPILFESL", m)
        if core:
            add("core_inflation", "Inflation without food and energy", core[1], "pct", core[0], "The slower-moving part of consumer prices, over 1 year.")
        pay = yearly(b, "CES0500000003", m)
        if pay and pay[0] == m:
            ahead = pay[1] - v
            add("pay", "Pay minus inflation", ahead, "pts", m, f"Hourly pay rose {pay[1]:.1f}% in a year, {'more' if ahead >= 0 else 'less'} than prices.")
    rate = at(b, "UNRATE", day)
    if "jobs" in got and rate:
        gap = max(0.0, got["jobs"][1])
        add(
            "jobs",
            "Unemployment",
            rate[1],
            "pct",
            rate[0],
            f"Its 3-month average is {gap:.2f} points above the 12-month low. {SAHM_STRESS} has marked past recessions.",
        )
    if "payrolls" in got:
        m, v = got["payrolls"]
        add("payrolls", "Jobs added a month", round(v, -3), "count", m, "The average of the last 3 months.")
    if "credit" in got:
        m, v = got["credit"]
        spread = _on(b, "GZ_SPREAD", m)
        add("credit", "Corporate bond spread", spread, "pts", m, f"Extra yield over Treasuries. It is at or above {v:.0f}% of the past 10 years.")
    return out


def _print(b: Book, series: str, month: str) -> tuple[str, float, str] | None:
    if series in ("CPIAUCSL", "CPILFESL"):
        got = yearly(b, series, month)
        return ("Inflation, 1 year" if series == "CPIAUCSL" else "Inflation without food and energy", got[1], "pct") if got and got[0] == month else None
    if series == "PAYEMS":
        new, old = _on(b, series, month), _on(b, series, shift(month, -1))
        return ("Jobs added in the month", (new - old) * 1000, "count") if new is not None and old is not None else None
    names = {"UNRATE": ("Unemployment", "pct"), "RECESSION_ODDS": ("Recession odds", "pct")}
    value = _on(b, series, month)
    return (names[series][0], value, names[series][1]) if series in names and value is not None else None


def changed(conn: sqlite3.Connection, b: Book, day: str) -> list[dict]:
    cut = (date.fromisoformat(day) - timedelta(days=NEW_DAYS)).isoformat()
    out = []
    for series, period, seen in conn.execute(
        "SELECT series, period, seen_on FROM economy_prints WHERE seen_on >= ? AND seen_on <= ? ORDER BY seen_on DESC, period DESC, series", (cut, day)
    ):
        new, old = _print(b, series, period[:7]), _print(b, series, shift(period, -1))
        if new:
            out.append({"name": new[0], "for": period, "value": round(new[1], 2), "before": round(old[1], 2) if old else None, "unit": new[2], "seen_on": seen})
    return out


def ahead(day: str, n: int = 3) -> list[dict]:
    dated = [{"date": d, "name": name, "url": url} for name, (url, days) in RELEASES.items() for d in days.split() if d >= day]
    return sorted(dated, key=lambda r: (r["date"], r["name"]))[:n]


def view(conn: sqlite3.Connection, day: str) -> dict:
    b = book(conn, day)
    got = readings(b, day)
    if len(got) < ENOUGH:
        return EMPTY | {"next": ahead(day)}
    levels = {k: level(k, v[1]) for k, v in got.items()}
    missing = [words for k, words in GAUGES.items() if k not in got]
    badge, table, past = judge(levels), rows(b, day, got), record(conn, b, day)
    off = [r["name"] for r in table if levels.get(r["key"])]
    note = f"Past its line: {', '.join(off)}." if off else f"None of the {len(levels)} gauges is past its line."
    line = note
    if missing:
        line = f"{note[:-1]}, read from {len(got)} of {len(GAUGES)} gauges." if off else f"None of the {len(got)} gauges that are in is past its line."
        note = f"Not in yet: {_listed(missing)}."
    elif past and past["badges"][badge]["higher_pct"] is not None:
        line = (
            f"US stocks were higher a year later after {past['badges'][badge]['higher_pct']}% of {badge} months since {past['since']}, "
            f"against {past['all']['higher_pct']}% of all months."
        )
    return {
        "status": "ok",
        "note": note,
        "as_of": max(r["as_of"] for r in table),
        "badge": badge,
        "tone": "plain" if missing and badge == STEADY else TONES[badge],
        "recession_odds_pct": round(got["recession_odds"][1]) if "recession_odds" in got else None,
        "line": line,
        "waiting_for": missing,
        "rows": table,
        "changed": changed(conn, b, day),
        "next": ahead(day),
        "record": past,
        "sources": SOURCES,
    }


# ---- Metrics ----

LATEST = {
    "rf_3m": "DGS3MO",
    "y2": "DGS2",
    "y10": "DGS10",
    "policy_rate": "DFEDTARU",
    "unemployment": "UNRATE",
    "credit_spread": "GZ_SPREAD",
}


def metrics(conn: sqlite3.Connection, as_of: str) -> list[tuple[str, str, float, str]]:
    b = book(conn, as_of)
    got, out = readings(b, as_of), []

    def add(name: str, scope: str, value: tuple[str, float] | None, unit: str):
        if value is not None:
            out.append((f"macro.{name}", scope, value[1], unit))

    for name, series in LATEST.items():
        add(name, name, at(b, series, as_of), "pct")
    two, ten = at(b, "DGS2", as_of), at(b, "DGS10", as_of)
    if two and ten:
        add("curve_10y2y", "curve", (ten[0], ten[1] - two[1]), "pts")
    add("curve_10y3m", "curve_10y3m", got.get("curve"), "pts")
    add("cpi_yoy", "cpi", got.get("inflation"), "pct")
    core = yearly(b, "CPILFESL", _newest(b, "CPILFESL", as_of) or "1900-01")
    add("core_cpi_yoy", "core_cpi", core, "pct")
    add("sahm_gap", "sahm_gap", got.get("jobs"), "pts")
    add("payrolls_3m", "payrolls", got.get("payrolls"), "count")
    add("credit_rank", "credit_rank", got.get("credit"), "pct")
    add("recession_odds", "recession_odds", got.get("recession_odds"), "pct")
    return out
