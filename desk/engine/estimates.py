import importlib
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from desk.config import Config
from desk.db import connect
from desk.engine import KEYS_AT, rapid
from desk.engine.market import ProviderError

# ---- Settings ----

BERKSHIRE = "BRK.B"
ROLES = ("held", "plan", "watch")
FUND = re.compile(r"^[A-Z]{4}X$")
TICKER = re.compile(r"^[A-Z][A-Z0-9]{0,5}([.-][A-Z0-9]{1,3})?$")
MAX_NAMES = 40
AV_CEILING = 490
YH_EVERY_DAYS = 7
YH_PER_RUN = 3
YH_MONTH_ROOM = 20
TZ = ZoneInfo("America/New_York")
SCHEMA = """
CREATE TABLE IF NOT EXISTS forward_estimates (
  symbol TEXT NOT NULL,
  day TEXT NOT NULL,
  forward_pe REAL,
  forward_eps REAL,
  price REAL,
  price_from TEXT,
  price_day TEXT,
  source TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  PRIMARY KEY (symbol, day)
) WITHOUT ROWID;
"""


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


# ---- Names ----


def names(cfg: Config | None, conn: sqlite3.Connection) -> list[str]:
    listed: list[str] = []
    try:
        fn = getattr(importlib.import_module("desk.engine.scorecard"), "names", None)
    except ImportError:
        fn = None
    if fn is not None and cfg is not None:
        try:
            listed = [str(s).upper() for s in fn(cfg) or []]
        except Exception:  # noqa: BLE001
            listed = []
    if not listed:
        if "market_symbols" in _tables(conn):
            marks = ",".join("?" * len(ROLES))
            listed = [r[0] for r in conn.execute(f"SELECT symbol FROM market_symbols WHERE role IN ({marks}) ORDER BY priority, symbol", ROLES)]
        listed.append(BERKSHIRE)
    seen: set[str] = set()
    out = []
    for s in listed:
        if s in seen or not TICKER.match(s) or FUND.match(s):
            continue
        seen.add(s)
        out.append(s)
    return out[:MAX_NAMES]


# ---- Sources ----


def _av(http, api_key: str, symbol: str) -> dict:
    src = rapid.BY_NAME[rapid.AV]
    body = rapid.ask(http, src, "/query", {"function": "OVERVIEW", "symbol": rapid.wire(symbol)}, api_key, symbol) or {}
    if not isinstance(body, dict):
        raise ProviderError(f"{src.title} sent something other than figures for {symbol}")
    if body.get("Error Message"):
        raise ProviderError(f"{src.title} has no overview for {symbol}")
    pe = rapid._num(body.get("ForwardPE"))
    return {"forward_pe": pe if pe and pe > 0 else None, "forward_eps": None, "price": None}


def _raw(value) -> float | None:
    return rapid._num(value.get("raw") if isinstance(value, dict) else value)


def _yh(http, api_key: str, symbol: str) -> dict:
    src = rapid.BY_NAME[rapid.YH]
    params = {"ticker": rapid.wire(symbol), "module": "default-key-statistics"}
    body = rapid.ask(http, src, "/api/v1/markets/stock/modules", params, api_key, symbol) or {}
    stats = body.get("body") if isinstance(body, dict) else None
    if not isinstance(stats, dict):
        raise ProviderError(f"{src.title} has no key statistics for {symbol}")
    pe, eps = _raw(stats.get("forwardPE")), _raw(stats.get("forwardEps"))
    return {"forward_pe": pe if pe and pe > 0 else None, "forward_eps": eps, "price": None}


def _desk_close(conn: sqlite3.Connection, symbol: str) -> tuple[float | None, str | None]:
    if "prices_daily" not in _tables(conn):
        return None, None
    row = conn.execute("SELECT close, date FROM prices_daily WHERE symbol=? ORDER BY date DESC LIMIT 1", (symbol,)).fetchone()
    return (row[0], row[1]) if row else (None, None)


def _row(conn: sqlite3.Connection, symbol: str, day: str, got: dict, source: str, now: datetime) -> dict:
    row = {"symbol": symbol, "day": day, "source": source, "fetched_at": now.isoformat(timespec="seconds")} | got
    row |= {"price_from": "source" if got.get("price") else None, "price_day": day if got.get("price") else None}
    if row["forward_eps"] is None and row["forward_pe"]:
        price, on = (row["price"], day) if row["price"] else _desk_close(conn, symbol)
        if price:
            row["forward_eps"] = round(price / row["forward_pe"], 4)
            if not row["price"]:
                row |= {"price_from": "desk", "price_day": on}
    return row


def _save(conn: sqlite3.Connection, row: dict) -> None:
    with conn:
        conn.execute(
            """INSERT OR REPLACE INTO forward_estimates (symbol, day, forward_pe, forward_eps, price, price_from, price_day, source, fetched_at)
               VALUES (:symbol, :day, :forward_pe, :forward_eps, :price, :price_from, :price_day, :source, :fetched_at)""",
            row,
        )


def _call(conn: sqlite3.Connection, src, fn, http, api_key: str, symbol: str) -> tuple[dict | None, str | None, bool]:
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    got, error, stop = None, None, False
    try:
        got = fn(http, api_key, symbol)
    except ProviderError as e:
        error, stop = str(e), rapid.stops(e)
    except (OSError, ValueError):
        error, stop = f"{src.title} did not answer for {symbol}", True
    with conn:
        conn.execute("INSERT INTO api_calls (provider, at, symbol, ok) VALUES (?, ?, ?, ?)", (src.name, stamp, symbol, int(error is None)))
    if error:
        rapid.note_error(conn, src, stamp, symbol, error)
    return got, error, stop


# ---- Run ----


def run(conn: sqlite3.Connection, http, cfg: Config | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    conn.executescript(SCHEMA)
    api_key = rapid.key()
    if not api_key:
        return {"ok": True, "skipped": f"The RapidAPI key is not set, so no forward P/E was loaded. Add it in {KEYS_AT}."}
    day = now.astimezone(TZ).date().isoformat()
    done = {r[0] for r in conn.execute("SELECT symbol FROM forward_estimates WHERE day=? AND forward_pe IS NOT NULL", (day,))}
    queue = [s for s in names(cfg, conn) if s not in done]
    av, yh = rapid.BY_NAME[rapid.AV], rapid.BY_NAME[rapid.YH]
    av_room = max(0, AV_CEILING - rapid.used(conn, av, now)["day"])
    yh_cap = rapid.limits(yh)["month"] or 0
    yh_room = min(YH_PER_RUN, max(0, yh_cap - YH_MONTH_ROOM - rapid.used(conn, yh, now)["month"]))
    yh_since = (now.astimezone(TZ).date() - timedelta(days=YH_EVERY_DAYS)).isoformat()
    yh_recent = {r[0] for r in conn.execute("SELECT symbol FROM forward_estimates WHERE source=? AND day > ?", (rapid.YH, yh_since))}
    loaded, blank, failed, stopped = [], [], [], None
    for symbol in queue:
        if av_room <= 0:
            stopped = stopped or "Alpha Vantage's day is used up"
            break
        got, error, stop = _call(conn, av, _av, http, api_key, symbol)
        av_room -= 1
        if error and "." in symbol and not stop:
            got, error, stop = _call(conn, av, _av, http, api_key, symbol.replace(".", "-"))
            av_room -= 1
        source = rapid.AV
        if (got is None or got["forward_pe"] is None) and yh_room > 0 and symbol not in yh_recent:
            alt, alt_error, _ = _call(conn, yh, _yh, http, api_key, symbol)
            yh_room -= 1
            if alt is not None and (alt["forward_pe"] or alt["forward_eps"]):
                got, error, source = alt, None, rapid.YH
            elif got is None:
                error = alt_error or error
        if got is not None:
            _save(conn, _row(conn, symbol, day, got, source, now))
            (loaded if got["forward_pe"] or got["forward_eps"] else blank).append(symbol)
        else:
            failed.append(f"{symbol}: {error}")
        if stop:
            stopped = error
            break
    detail = f"Forward P/E for {len(loaded)} of {len(queue)} {'name' if len(queue) == 1 else 'names'}."
    if blank:
        detail += f" No forward figure for {', '.join(blank[:6])}{'…' if len(blank) > 6 else ''}."
    if failed:
        detail += f" {len(failed)} didn't answer."
    if stopped:
        detail += f" Stopped early: {stopped}."
    refused = isinstance(stopped, str) and "refused the key" in stopped
    return {
        "ok": not refused and (bool(loaded) or bool(blank) or not failed),
        "day": day,
        "loaded": loaded,
        "blank": blank,
        "errors": failed,
        "stopped": stopped,
        "detail": detail,
    }


# ---- Read ----


def latest(cfg: Config, symbols: list[str], as_of: date | str | None = None, conn: sqlite3.Connection | None = None) -> dict:
    own = conn is None
    if conn is None:
        if not cfg.desk_db.exists():
            return {}
        conn = connect(cfg.desk_db, readonly=True)
    try:
        if "forward_estimates" not in _tables(conn):
            return {}
        on = (date.fromisoformat(str(as_of)[:10]) if as_of else datetime.now(TZ).date()).isoformat()
        out = {}
        for s in symbols:
            r = conn.execute(
                "SELECT day, forward_pe, forward_eps, price, price_from, price_day, source FROM forward_estimates"
                " WHERE symbol=? AND day<=? AND (forward_pe IS NOT NULL OR forward_eps IS NOT NULL) ORDER BY day DESC LIMIT 1",
                (s, on),
            ).fetchone()
            if r:
                age = (date.fromisoformat(on) - date.fromisoformat(r[0])).days
                out[s] = dict(zip(("day", "forward_pe", "forward_eps", "price", "price_from", "price_day", "source"), r, strict=True)) | {"age_days": age}
        return out
    finally:
        if own:
            conn.close()


def history(cfg: Config, symbol: str, conn: sqlite3.Connection | None = None) -> list[dict]:
    own = conn is None
    if conn is None:
        if not cfg.desk_db.exists():
            return []
        conn = connect(cfg.desk_db, readonly=True)
    try:
        if "forward_estimates" not in _tables(conn):
            return []
        cols = ("day", "forward_pe", "forward_eps", "price", "price_from", "price_day", "source", "fetched_at")
        rows = conn.execute(f"SELECT {', '.join(cols)} FROM forward_estimates WHERE symbol=? ORDER BY day", (symbol,)).fetchall()
        return [dict(zip(cols, r, strict=True)) for r in rows]
    finally:
        if own:
            conn.close()
