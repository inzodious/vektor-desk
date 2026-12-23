from datetime import UTC, date, datetime, timedelta

import pytest

from desk.db import connect
from desk.engine import adjust, alpaca, backfill, insider, schema

NOW = datetime(2026, 12, 23, 3, 35, tzinfo=UTC)
FIRST = date(2026, 9, 1)


def weekdays(first: date, n: int) -> list[str]:
    out, d = [], first
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


DAYS = weekdays(FIRST, 82)


def source(days: list[str], events: dict[str, tuple[float, float]], price: float = 100.0, step: float = 1.001) -> list[dict]:
    closes, px = [], price
    for i, day in enumerate(days):
        div, split = events.get(day, (0.0, 1.0))
        px = px if not i else (px * step - div) / split
        closes.append(px)
    factor, out = 1.0, []
    for i in range(len(days) - 1, -1, -1):
        div, split = events.get(days[i], (0.0, 1.0))
        c = closes[i]
        out.append(
            {"date": days[i], "open": c, "high": c, "low": c, "close": c, "adj_close": c * factor, "volume": 1000, "div_cash": div, "split_factor": split}
        )
        if i:
            factor *= (1 - div / closes[i - 1]) / split
    return out[::-1]


def desk(cfg):
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    return conn


def adjusted(conn, table, symbol):
    return {r[0]: r[1] for r in conn.execute(f"SELECT date, adj_close FROM {table} WHERE symbol=? ORDER BY date", (symbol,))}


def growth(conn, table, symbol):
    vals = list(adjusted(conn, table, symbol).values())
    return vals[-1] / vals[0]


# ---- Tiingo bars ----


@pytest.mark.parametrize("event", [(0.8, 1.0), (0.0, 4.0), (0.0, 0.1), (0.5, 2.0)])
def test_a_dividend_or_split_reaches_the_bars_loaded_before_it(cfg, event):
    conn = desk(cfg)
    ex = DAYS[62]
    backfill.store_bars(conn, "ACME", source(DAYS[:60], {}))
    whole = source(DAYS[:66], {ex: event})
    backfill.store_bars(conn, "ACME", whole[54:])
    assert adjusted(conn, "price_bars", "ACME") == pytest.approx({b["date"]: b["adj_close"] for b in whole})
    assert growth(conn, "price_bars", "ACME") == pytest.approx(1.001**65, rel=1e-4 if event[0] == 0 else 2e-3)
    conn.close()


def test_bars_left_behind_by_earlier_runs_are_put_right_once(cfg):
    conn = desk(cfg)
    events = {DAYS[30]: (0.6, 1.0), DAYS[58]: (0.0, 0.2), DAYS[70]: (0.7, 1.0)}
    whole = source(DAYS, events)
    with conn:
        for since, upto in ((0, 20), (15, 34), (29, 60), (55, 72), (67, 80)):
            older = {b["date"]: b["adj_close"] for b in source(DAYS[:upto], {d: e for d, e in events.items() if d in DAYS[:upto]})}
            rows = [b | {"adj_close": older[b["date"]]} for b in whole[:upto]]
            conn.executemany(
                "INSERT OR REPLACE INTO price_bars VALUES ('ACME', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(b["date"], b["open"], b["high"], b["low"], b["close"], b["adj_close"], 1000, b["div_cash"], b["split_factor"]) for b in rows[since:]],
            )
    right = {b["date"]: b["adj_close"] for b in whole}
    assert adjusted(conn, "price_bars", "ACME")[DAYS[0]] / right[DAYS[0]] == pytest.approx(0.2 / (1 - 0.6 / 102.9) / (1 - 0.7 / 530), rel=5e-3)
    backfill.store_bars(conn, "ACME", whole[-5:])
    assert adjusted(conn, "price_bars", "ACME") == pytest.approx(right)
    assert adjust.mend(conn, "ACME") == 0
    conn.close()


def test_a_backup_bar_without_its_dividend_is_left_alone(cfg):
    conn = desk(cfg)
    whole = [b | {"div_cash": 0.0, "split_factor": 1.0} for b in source(DAYS[:40], {DAYS[30]: (0.8, 1.0), DAYS[35]: (0.0, 0.1)})]
    backfill.store_bars(conn, "ACME", whole)
    assert adjusted(conn, "price_bars", "ACME") == pytest.approx({b["date"]: b["adj_close"] for b in whole})
    conn.close()


def test_bars_with_no_adjusted_close_are_read_at_their_close(cfg):
    conn = desk(cfg)
    whole = source(DAYS[:40], {DAYS[34]: (0.0, 2.0)})
    backfill.store_bars(conn, "ACME", [b | {"adj_close": None} for b in whole[:33]])
    backfill.store_bars(conn, "ACME", whole[28:])
    assert adjusted(conn, "price_bars", "ACME") == pytest.approx({b["date"]: b["adj_close"] for b in whole})
    backfill.store_bars(conn, "ACME", [b | {"adj_close": None} for b in whole[-3:]])
    assert adjusted(conn, "price_bars", "ACME")[DAYS[0]] == pytest.approx(whole[0]["adj_close"])
    conn.close()


# ---- Alpaca bars ----


class Res:
    status_code, headers, text = 200, {}, ""

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body


class Feed:
    def __init__(self, bars: dict[str, list[dict]], price_key: str = "date"):
        self.bars, self.starts, self.asks = bars, [], []

    def get(self, url, params=None, headers=None, timeout=None):
        self.starts.append(params["start"])
        self.asks.append(params["symbols"].split(","))
        key = "adj_close" if params["adjustment"] == "all" else "close"
        out = {
            s: [
                {"t": f"{b['date']}T05:00:00Z", "o": b[key], "h": b[key], "l": b[key], "c": b[key], "v": 1, "vw": b[key]}
                for b in self.bars[s]
                if b["date"] >= params["start"][:10]
            ]
            for s in self.asks[-1]
            if s in self.bars
        }
        return Res({"bars": out, "next_page_token": None})


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY_ID", "paper-id")
    monkeypatch.setenv("ALPACA_API_SECRET_KEY", "paper-secret")


def at(day: str) -> datetime:
    return datetime.fromisoformat(f"{day}T22:35:00-05:00")


def test_a_reverse_split_reaches_the_small_cap_bars_loaded_before_it(cfg, keys):
    conn = desk(cfg)
    ex = DAYS[70]
    alpaca.run_bars(conn, Feed({"SMOL": source(DAYS[:68], {})}), ["SMOL"], now=at(DAYS[67]), sleep=lambda s: None)
    whole = source(DAYS[:73], {ex: (0.0, 0.1)})
    alpaca.run_bars(conn, Feed({"SMOL": whole}), ["SMOL"], now=at(DAYS[72]), sleep=lambda s: None)
    got = adjusted(conn, "alpaca_bars", "SMOL")
    assert len(got) > 30 and got == pytest.approx({b["date"]: b["adj_close"] for b in whole if b["date"] in got})
    conn.close()


def test_sunday_reads_the_recent_months_again_and_older_bars_follow(cfg, keys):
    conn = desk(cfg)
    days = weekdays(date(2026, 1, 5), 250)
    whole = source(days, {days[230]: (0.0, 0.05), days[236]: (0.4, 1.0)})
    with conn:
        conn.executemany(
            "INSERT INTO alpaca_bars VALUES ('SMOL', ?, 1, 1, 1, ?, ?, 1, 1)",
            [(b["date"], b["close"], b["adj_close"] if i >= 225 else b["close"]) for i, b in enumerate(whole)],
        )
    sunday = datetime(2026, 12, 20, 22, 35, tzinfo=alpaca.ET)
    http = Feed({"SMOL": whole})
    alpaca.run_bars(conn, http, ["SMOL"], now=sunday, sleep=lambda s: None)
    assert http.starts[0] == (date(2026, 12, 20) - timedelta(days=alpaca.WIDE_DAYS)).isoformat()
    assert adjusted(conn, "alpaca_bars", "SMOL") == pytest.approx({b["date"]: b["adj_close"] for b in whole})
    http = Feed({"SMOL": whole})
    alpaca.run_bars(conn, http, ["SMOL"], now=sunday + timedelta(days=1), sleep=lambda s: None)
    assert http.starts[0] == (date.fromisoformat(days[-1]) - timedelta(days=alpaca.OVERLAP_DAYS)).isoformat()
    conn.close()


def test_small_cap_bars_are_saved_a_batch_at_a_time(cfg, keys, monkeypatch):
    monkeypatch.setattr(alpaca, "CHUNK", 2)
    conn = desk(cfg)
    bars = {s: source(DAYS, {}) for s in ("AAA", "BBB", "CCC")}
    http = Feed(bars)
    out = alpaca.run_bars(conn, http, ["AAA", "BBB", "CCC"], now=at(DAYS[-1]), sleep=lambda s: None)
    assert out["symbols"] == 3 and out["new"] == 3 and out["bars"] == conn.execute("SELECT count(*) FROM alpaca_bars").fetchone()[0]
    assert http.asks == [["AAA", "BBB"], ["AAA", "BBB"], ["CCC"], ["CCC"]]
    conn.close()


def test_the_long_history_replaces_the_short_one_on_one_footing(cfg, keys):
    conn = desk(cfg)
    whole = source(DAYS, {DAYS[-1]: (0.0, 0.1)})
    with conn:
        conn.executemany("INSERT INTO alpaca_bars VALUES ('SMOL', ?, 1, 1, 1, ?, ?, 1, 1)", [(b["date"], b["close"], b["close"]) for b in whole[60:-1]])
    insider.fetch_history(conn, Feed({"SMOL": whole}), ["SMOL"], now=NOW, sleep=lambda s: None)
    assert adjusted(conn, "alpaca_bars", "SMOL") == pytest.approx({b["date"]: b["adj_close"] for b in whole})
    conn.close()
