import hashlib
import json
import math
import sqlite3
from datetime import date, timedelta
from statistics import NormalDist, fmean, median, stdev

from desk.config import Config
from desk.engine import caps, estimates
from desk.engine.risk import SP500

NAME = "strategy_board_model"
EVERY_DAYS = 7
RETRY_DAYS = 1
WINDOW = 756
YEAR_DAYS = 252
SKIP_DAYS = 21
MIN_CLOSES = YEAR_DAYS + 1
LOOKBACK_DAYS = 1500
STALE_DAYS = 7
CUTOFF_MONTHS = 120
SAMPLES = ("1963-07-01", "1990-01-01", "2010-01-01")
MIN_MONTHS = 24
MIN_T = 1.0
Z = 1.2816
YEARS = 5
MARKET = {"market_expected": 0.081, "market_vol": 0.16, "risk_free": 0.041}
EP_CUTOFFS = (2.70, 4.15, 5.75, 8.41)
EP_HAIRCUT = 1.10
VOL_CAP = 0.80
MOMENTUM_SET = "size_momentum_25_m"
PROFIT_SET = "size_profitability_25_m"
YIELD_SET = "earnings_price_m"
CUTOFF_SET = "momentum_breakpoints_m"
BIG = ("BIG LoPRIOR", "ME5 PRIOR2", "ME5 PRIOR3", "ME5 PRIOR4", "BIG HiPRIOR")
MID = ("ME3 PRIOR1", "ME3 PRIOR2", "ME3 PRIOR3", "ME3 PRIOR4", "ME3 PRIOR5")
YIELDS = ("<= 0", "Lo 20", "Qnt 2", "Qnt 3", "Qnt 4", "Hi 20")
HIGH_PROFIT = "BIG HiOP"
LOW_PROFIT_MID = "ME3 OP1"
QUINTILES = ("p20", "p40", "p60", "p80")
RULES = ("market", "none", "fixed", "momentum", "name", "unprofitable_midcap")
LISTS = ("ranked", "holdings")
N = NormalDist()
KEPT = "Keeps the advisor's numbers: "
NO_BOARD = "No strategy board is stored yet."
NO_FRENCH = "The Desk has not recomputed the board yet: the Ken French files it needs are not loaded."
NO_BAR = "The Desk has not recomputed the board yet: the S&P 500 fund has under a year of daily prices here."
FAILED = "The Desk could not recompute the board from its inputs, so every row keeps the advisor's numbers."
RETURNS = "Total return on adjusted closes, so dividends are counted. Swing, beta and tracking error use the last 756 daily returns."

# ---- What the stored board asks for ----


def key(body: dict | None) -> str | None:
    if not isinstance(body, dict):
        return None
    raw = json.dumps([body.get(k) for k in (*LISTS, "method")], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _num(v) -> float | None:
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) else None


def spellings(symbol: object) -> list[str]:
    s = str(symbol or "").upper().strip()
    return [x for x in dict.fromkeys([s, caps.norm(s), s.replace(".", "-"), s.replace(".", "/")]) if x]


def rule_of(row: dict, where: str) -> str | None:
    rule = str(row.get("rule") or "").strip().lower()
    if rule in RULES:
        return rule
    if isinstance(row.get("basket_of"), list) and row["basket_of"]:
        return "basket"
    if any(caps.norm(row.get("s")) == caps.norm(b) for b in SP500):
        return "market"
    return "name" if where == "ranked" and row.get("k") == "name" else None


def _four(v) -> list[float] | None:
    return [float(c) for c in v] if isinstance(v, list) and len(v) == 4 and all(_num(c) is not None for c in v) else None


def settings(method: dict) -> dict:
    out = {k: _num(method.get(k)) if _num(method.get(k)) is not None else v for k, v in MARKET.items()}
    cap, given = _num(method.get("vol_cap")), _four(method.get("momentum_cutoffs"))
    out["ep_cutoffs"] = _four(method.get("ep_cutoffs")) or list(EP_CUTOFFS)
    out["vol_cap"] = cap if cap and cap > 0 else VOL_CAP
    out["momentum_cutoffs"] = [c / 100 for c in given] if given else None
    return out


# ---- Ken French: measured edges and the momentum cutoffs ----


def _has(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone() is not None


def market_months(conn: sqlite3.Connection) -> dict[str, float]:
    if not _has(conn, "factors_daily"):
        return {}
    mkt = dict(conn.execute("SELECT date, value FROM factors_daily WHERE series='mkt_rf_m'").fetchall())
    rf = dict(conn.execute("SELECT date, value FROM factors_daily WHERE series='rf_m'").fetchall())
    return {d: mkt[d] + rf[d] for d in mkt if d in rf}


def _columns(conn: sqlite3.Connection, set_name: str, names: tuple[str, ...]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    if not _has(conn, "french_returns"):
        return out
    marks = ", ".join("?" * len(names))
    for r in conn.execute(f"SELECT name, date, ret FROM french_returns WHERE set_name=? AND name IN ({marks})", (set_name, *names)):
        out.setdefault(r[0], {})[r[1]] = r[2]
    return out


def spread(port: dict[str, float] | None, market: dict[str, float]) -> float | None:
    def sample(since: str) -> tuple[float, float] | None:
        ex = [(port[d] - market[d]) / 100 for d in sorted(port) if d >= since and d in market]
        if len(ex) < MIN_MONTHS:
            return None
        sd = stdev(ex)
        return fmean(ex) * 12 * 100, (fmean(ex) / sd * math.sqrt(len(ex)) if sd else 0.0)

    if not port:
        return None
    long, middle, recent = (sample(s) for s in SAMPLES)
    if long is None or middle is None or recent is None:
        return None
    return 0.0 if abs(long[1]) < MIN_T else (middle[0] + recent[0]) / 2


def edges(conn: sqlite3.Connection, market: dict[str, float]) -> dict | None:
    momentum = _columns(conn, MOMENTUM_SET, BIG + MID)
    profit = _columns(conn, PROFIT_SET, (HIGH_PROFIT, LOW_PROFIT_MID))
    yields = _columns(conn, YIELD_SET, YIELDS)
    out = {
        "momentum_big": [spread(momentum.get(c), market) for c in BIG],
        "momentum_mid": [spread(momentum.get(c), market) for c in MID],
        "earnings_yield": [spread(yields.get(c), market) for c in YIELDS],
        "high_profit_big": spread(profit.get(HIGH_PROFIT), market),
        "low_profit_mid": spread(profit.get(LOW_PROFIT_MID), market),
    }
    flat = [v for k in ("momentum_big", "momentum_mid", "earnings_yield") for v in out[k]] + [out["high_profit_big"], out["low_profit_mid"]]
    if any(v is None for v in flat):
        return None
    out["momentum_big"] = [v / 2 for v in out["momentum_big"]]
    out["momentum_mid"] = [v / 2 for v in out["momentum_mid"]]
    out["through"] = max((max(col) for col in momentum.values()), default=None)
    return out


def momentum_cutoffs(conn: sqlite3.Connection, market: dict[str, float]) -> list[float] | None:
    table = _columns(conn, CUTOFF_SET, QUINTILES)
    months = sorted(market)
    at = {d: i for i, d in enumerate(months)}
    seen = sorted(d for d in table.get(QUINTILES[0], {}) if all(d in table.get(q, {}) for q in QUINTILES) and at.get(d, 0) >= 12)[-CUTOFF_MONTHS:]
    if len(seen) < MIN_MONTHS:
        return None
    rel = []
    for d in seen:
        i = at[d]
        m = math.prod(1 + market[x] / 100 for x in months[i - 12 : i - 1]) - 1
        rel.append([(1 + table[q][d] / 100) / (1 + m) - 1 for q in QUINTILES])
    return [median(r[j] for r in rel) for j in range(len(QUINTILES))]


def bucket(value: float, cuts: list[float]) -> int:
    return sum(value > c for c in cuts)


# ---- Prices: what each symbol has done ----


def closes(conn: sqlite3.Connection, symbols: list[str], since: str) -> dict[str, list[tuple[str, float, float]]]:
    wanted = sorted(set(symbols))
    got: dict[str, dict[str, tuple[float, float]]] = {}
    for tbl in ("prices_daily", "price_bars"):
        if wanted and _has(conn, tbl):
            marks = ", ".join("?" * len(wanted))
            q = f"SELECT symbol, date, close, adj_close FROM {tbl} WHERE symbol IN ({marks}) AND date >= ? AND close > 0"
            for r in conn.execute(q, (*wanted, since)):
                got.setdefault(r[0], {}).setdefault(r[1], (r[2], r[3] if r[3] and r[3] > 0 else r[2]))
    return {s: [(d, *days[d]) for d in sorted(days)] for s, days in got.items()}


def series(book: dict[str, list[tuple[str, float, float]]], symbol: object) -> list[tuple[str, float, float]]:
    return max((book.get(s, []) for s in spellings(symbol)), key=len, default=[])


def _logs(pairs: list[tuple[float, float]]) -> tuple[list[float], list[float]]:
    own = [math.log(b[0] / a[0]) for a, b in zip(pairs, pairs[1:], strict=False)]
    bar = [math.log(b[1] / a[1]) for a, b in zip(pairs, pairs[1:], strict=False)]
    return own, bar


def _risk(own: list[float], bar: list[float], same: bool) -> dict:
    vol = stdev(own) * math.sqrt(YEAR_DAYS)
    if same:
        return {"vol": vol, "beta": 1.0, "te": 0.0}
    mo, mb = fmean(own), fmean(bar)
    var = sum((b - mb) ** 2 for b in bar)
    beta = sum((o - mo) * (b - mb) for o, b in zip(own, bar, strict=True)) / var if var else 1.0
    return {"vol": vol, "beta": beta, "te": stdev([o - b for o, b in zip(own, bar, strict=True)]) * math.sqrt(YEAR_DAYS)}


def features(rows: list[tuple[str, float, float]], bar: list[tuple[str, float, float]]) -> dict | str:
    if len(rows) < MIN_CLOSES:
        return f"the Desk has {len(rows)} days of its prices and needs {MIN_CLOSES}."
    newest = bar[-1][0]
    if (date.fromisoformat(newest) - date.fromisoformat(rows[-1][0])).days > STALE_DAYS:
        return f"its newest price here is from {rows[-1][0]}."
    total = [r[2] for r in rows]
    opened = f"{int(rows[-1][0][:4]) - 1}-12-31"
    before = [r[2] for r in rows if r[0] <= opened]
    held = {d: t for d, _, t in bar}
    pairs = [(t, held[d]) for d, _, t in rows if d in held][-WINDOW - 1 :]
    if len(pairs) < MIN_CLOSES:
        return f"only {len(pairs)} of its days line up with the S&P 500 fund and it needs {MIN_CLOSES}."
    own, base = _logs(pairs)
    if len(set(own)) < 2:
        return "its price has not moved, so it has no swing to measure."
    return _risk(own, base, rows is bar) | {
        "price": rows[-1][1],
        "day": rows[-1][0],
        "off_high": total[-1] / max(total[-YEAR_DAYS:]) - 1,
        "momentum": total[-SKIP_DAYS - 1] / total[-MIN_CLOSES] - 1,
        "ytd": total[-1] / before[-1] - 1 if before else None,
        "days": len(own),
        "returns": dict(zip([d for d, _, _ in rows if d in held][-len(own) :], own, strict=True)),
    }


# ---- The forecast ----


def expected(beta: float, m: dict) -> float:
    return m["market_expected"] + 0.5 * ((0.67 * beta + 0.33) - 1) * (m["market_expected"] - m["risk_free"])


def forecast(mu: float, vol: float, te: float, years: int, m: dict) -> dict:
    drift = math.log(1 + mu) - vol * vol / 2
    bar = math.log(1 + m["market_expected"]) - m["market_vol"] ** 2 / 2
    root = math.sqrt(years)
    return {
        "range": [math.exp(drift + z * vol / root) - 1 for z in (-Z, 0.0, Z)],
        "gain": N.cdf(drift * root / vol),
        "beat": N.cdf((drift - bar) * root / te) if te > 0 else None,
    }


def numbers(f: dict, edge_1: float, edge_5: float, m: dict, *, is_bar: bool = False, cap: float | None = None) -> dict:
    vol, te = (min(f["vol"], cap), min(f["te"], cap)) if cap else (f["vol"], f["te"])
    base = expected(f["beta"], m)
    one, five = forecast(base + edge_1 / 100, vol, te, 1, m), forecast(base + edge_5 / 100, vol, te, YEARS, m)

    def pct(v: float | None, places: int = 0) -> float | None:
        return None if v is None else round(v * 100, places) + 0.0

    return {
        "r12": [pct(x) for x in one["range"]],
        "g12": pct(one["gain"]),
        "b12": None if is_bar else pct(one["beat"]),
        "r5": [pct(x, 1) for x in five["range"]],
        "b5": None if is_bar else pct(five["beat"]),
        "vol": pct(vol),
        "e": round(edge_5, 1) + 0.0,
        "price": round(f["price"], 2),
        "off_high": pct(f["off_high"], 1),
        "ytd": pct(f["ytd"], 1),
        "beta": round(f["beta"], 2),
        "days": f["days"],
    }


def _earnings(row: dict, f: dict, forward: dict[str, dict], written: str | None) -> dict:
    got = next((forward[s] for s in spellings(row.get("s")) if s in forward and _num(forward[s].get("forward_eps")) is not None), None)
    fresh = got is not None and (not written or str(got.get("day") or "") >= written or _num(row.get("fwd_eps")) is None)
    eps = _num(got["forward_eps"]) if fresh else _num(row.get("fwd_eps"))
    pe5 = _num(row.get("pe5"))
    return {
        "fwd_eps": eps,
        "fwd_eps_from": None if eps is None else "desk" if fresh else "file",
        "fwd_eps_day": got.get("day") if fresh else None,
        "pe": round(f["price"] / eps, 1) if eps and eps > 0 else None,
        "pe5": pe5,
        "ceiling": round(eps * pe5, 2) if eps and eps > 0 and pe5 else None,
    }


def one(row: dict, rule: str, f: dict, bar: dict, ctx: dict) -> tuple[dict, tuple[float, float]] | str:
    m, edge = ctx["settings"], ctx["edges"]
    q = bucket((1 + f["momentum"]) / (1 + bar["momentum"]) - 1, ctx["cutoffs"])
    extra: dict = {}
    if rule in ("market", "none"):
        pair = (0.0, 0.0)
    elif rule == "fixed":
        pts = _num(row.get("rule_pts"))
        if pts is None:
            return "its fixed edge is not written."
        pair = (pts, pts)
    elif rule == "momentum":
        mom = edge["momentum_big"][q]
        pair, extra = (mom, mom / YEARS), {"momentum_bucket": q + 1}
    elif rule == "name":
        extra = _earnings(row, f, ctx["forward"], ctx["written"])
        eps = extra["fwd_eps"]
        if eps is None:
            return "it has no forward earnings estimate yet."
        y = 0 if eps <= 0 else bucket(100 / (f["price"] / eps) / EP_HAIRCUT, m["ep_cutoffs"]) + 1
        mom, steady = edge["momentum_big"][q], edge["high_profit_big"] + edge["earnings_yield"][y]
        pair, extra = (mom + steady, steady + mom / YEARS), extra | {"momentum_bucket": q + 1, "earnings_yield_bucket": y}
    else:
        mom, steady = edge["momentum_mid"][q], edge["low_profit_mid"] + edge["earnings_yield"][0]
        pair, extra = (mom + steady, steady + mom / YEARS), {"momentum_bucket": q + 1}
    cap = m["vol_cap"] if rule == "unprofitable_midcap" else None
    return numbers(f, *pair, m, is_bar=rule == "market", cap=cap) | extra, pair


def basket(row: dict, feats: dict[str, dict | str], pairs: dict[str, tuple[float, float]], bar: dict, ctx: dict) -> dict | str:
    members = [caps.norm(s) for s in row["basket_of"]]
    short = [s for s in members if s not in pairs or not isinstance(feats.get(s), dict)]
    if short:
        return f"{len(short)} of its {len(members)} names keep the advisor's numbers too."
    days = [d for d in bar["returns"] if all(d in feats[s]["returns"] for s in members)]
    if len(days) < YEAR_DAYS:
        return f"its names share only {len(days)} days of prices and it needs {YEAR_DAYS}."
    own = [fmean(feats[s]["returns"][d] for s in members) for d in days]
    f = _risk(own, [bar["returns"][d] for d in days], False) | {"price": 0.0, "off_high": None, "ytd": None, "days": len(days)}
    out = numbers(f, fmean(pairs[s][0] for s in members), fmean(pairs[s][1] for s in members), ctx["settings"])
    return {k: v for k, v in out.items() if k not in ("price", "off_high", "ytd")}


# ---- The weekly run ----


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def due(old: dict | None, key_now: str | None, today: str) -> bool:
    if not old or old.get("key") != key_now or old.get("status") != "ok" or not old.get("computed"):
        return True
    return _days(old["computed"], today) >= (RETRY_DAYS if old.get("waiting") else EVERY_DAYS)


def _empty(body: dict | None, today: str, note: str) -> dict:
    return {"as_of": today, "status": "not_ready", "key": key(body), "computed": None, "note": note, "ranked": {}, "holdings": {}, "waiting": 0}


def failed(body: dict | None, today: str, error: Exception) -> dict:
    return _empty(body, today, FAILED) | {"error": type(error).__name__}


def run(body: dict | None, conn: sqlite3.Connection, cfg: Config | None, old: dict | None, today: str) -> dict:
    out = _empty(body, today, NO_BOARD)
    if not isinstance(body, dict):
        return out
    if not due(old, out["key"], today):
        return old
    method = body.get("method") if isinstance(body.get("method"), dict) else {}
    m = settings(method)
    market = market_months(conn)
    measured = edges(conn, market) if market else None
    cutoffs = m["momentum_cutoffs"] or (momentum_cutoffs(conn, market) if market else None)
    if measured is None or cutoffs is None:
        return out | {"note": NO_FRENCH}
    rows = {where: [r for r in body.get(where) or [] if isinstance(r, dict) and r.get("s")] for where in LISTS}
    asked = [s for where in LISTS for r in rows[where] for s in [r["s"], *(r.get("basket_of") or [])]]
    since = (date.fromisoformat(today) - timedelta(days=LOOKBACK_DAYS)).isoformat()
    book = closes(conn, [x for s in asked for x in spellings(s)] + list(SP500), since)
    bar_rows = next((book[b] for b in SP500 if len(book.get(b, [])) >= MIN_CLOSES), None)
    if bar_rows is None:
        return out | {"note": NO_BAR}
    bar = features(bar_rows, bar_rows)
    names = sorted({caps.norm(s) for s in asked})
    forward = estimates.latest(cfg, [x for s in asked for x in spellings(s)], as_of=today, conn=conn) if cfg is not None else {}
    ctx = {"settings": m, "edges": measured, "cutoffs": cutoffs, "forward": forward, "written": str(body.get("written") or "")[:10] or None}
    feats: dict[str, dict | str] = {}
    for n in names:
        mine = next((series(book, s) for s in asked if caps.norm(s) == n), [])
        feats[n] = bar if mine and mine is bar_rows else features(mine, bar_rows)
    pairs: dict[str, tuple[float, float]] = {}
    for where in LISTS:
        for r in rows[where]:
            rule, n = rule_of(r, where), caps.norm(r["s"])
            if rule is None:
                out[where][r["s"]] = {"model": "file", "model_note": KEPT + "no rule is written for this row."}
            elif rule != "basket":
                got = one(r, rule, feats[n], bar, ctx) if isinstance(feats[n], dict) else feats[n]
                if isinstance(got, str):
                    out[where][r["s"]] = {"model": "file", "model_note": KEPT + got}
                    out["waiting"] += 1
                else:
                    out[where][r["s"]] = got[0] | {"model": "desk", "model_note": None, "rule": rule}
                    pairs.setdefault(n, got[1])
    for where in LISTS:
        for r in rows[where]:
            if rule_of(r, where) == "basket":
                got = basket(r, feats, pairs, bar, ctx)
                out["waiting"] += isinstance(got, str)
                out[where][r["s"]] = {"model": "file", "model_note": KEPT + got} if isinstance(got, str) else got | {"model": "desk", "model_note": None}
    return out | {
        "status": "ok",
        "computed": today,
        "note": None,
        "prices_through": bar["day"],
        "benchmark": next(b for b in SP500 if book.get(b) is bar_rows),
        "french_through": str(measured["through"] or "")[:7] or None,
        "returns": RETURNS,
        "momentum_cutoffs_pts": [round(c * 100, 1) for c in cutoffs],
        "momentum_cutoffs_from": "file" if m["momentum_cutoffs"] else "french",
        "edges_pts": {k: [round(x, 2) for x in v] if isinstance(v, list) else round(v, 2) for k, v in measured.items() if k != "through"},
    }
