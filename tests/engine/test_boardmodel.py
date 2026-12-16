import json
import math
import sys
import types
from datetime import date, timedelta
from statistics import covariance, stdev, variance

import pytest

from desk.db import connect
from desk.engine import boardmodel, estimates, schema

TODAY = "2026-11-04"
EXCESS = {
    "BIG LoPRIOR": -0.2,
    "BIG HiPRIOR": 0.15,
    "ME3 PRIOR1": -0.3,
    "BIG HiOP": 0.1,
    "Qnt 4": 0.05,
    "Hi 20": 0.1,
    "<= 0": -0.1,
}
BOARD = {
    "written": "2026-11-01",
    "prices_through": "2026-10-30",
    "method": {"market_expected": 0.081, "market_vol": 0.16, "risk_free": 0.041, "ep_cutoffs": [2.7, 4.15, 5.75, 8.41], "vol_cap": 0.8},
    "ranked": [
        {"s": "SPY", "n": "S&P 500 fund", "k": "ref", "st": "The bar", "rule": "market", "b5": None, "g12": 1.0},
        {"s": "PAIR", "n": "Both names", "k": "basket", "st": "Basket", "basket_of": ["NEWCO", "WTCH"], "b5": 50.0},
        {"s": "WTCH", "n": "Watched Company", "k": "name", "st": "Watch", "fwd_eps": 2.0, "pe5": 30.0, "b5": 60.0},
        {"s": "NEWCO", "n": "New Company", "k": "name", "st": "Passes", "rule": "name", "fwd_eps": 10.0, "pe5": 20.0, "b5": 10.0, "pe": 9.9},
        {"s": "BLIND", "n": "No Estimate Inc", "k": "name", "st": "Watch", "rule": "name", "b5": 44.0, "vol": 30.0},
    ],
    "holdings": [
        {"s": "PAYER", "n": "Dividend Fund", "k": "hold", "st": "", "rule": "fixed", "rule_pts": -0.75},
        {"s": "THEME", "n": "Theme Fund", "k": "hold", "st": "", "rule": "momentum"},
        {"s": "ROKT", "n": "ROKT", "k": "hold", "st": "", "rule": "unprofitable_midcap"},
        {"s": "YOUNG", "n": "Young Fund", "k": "hold", "st": "", "rule": "none", "vol": 12.0},
        {"s": "ODD", "n": "Odd Fund", "k": "hold", "st": "", "b5": 41.0},
    ],
}


def months(first="1963-07-01", last="2026-10-01"):
    d, out = date.fromisoformat(first), []
    while d.isoformat() <= last:
        out.append(d.isoformat())
        d = date(d.year + d.month // 12, d.month % 12 + 1, 1)
    return out


def sessions(n, end=TODAY):
    d, out = date.fromisoformat(end), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


def wave(i, mod, step):
    return ((i * step) % mod - mod // 2) / (mod // 2)


def path(days, beta=1.0, own=0.0, lift=0.0, start=100.0):
    bar = [0.0004 + 0.01 * wave(i, 13, 7919) for i in range(len(days))]
    rets = [beta * b + own * wave(i, 11, 104729) + (lift if i >= len(days) - 260 else 0.0) for i, b in enumerate(bar)]
    level, out = math.log(start), []
    for day, r in zip(days, rets, strict=True):
        level += r
        out.append((day, math.exp(level)))
    return out, rets


def french(desk, columns=EXCESS, cutoffs=True):
    every = months()
    with desk:
        desk.executemany("INSERT OR REPLACE INTO factors_daily VALUES ('mkt_rf_m', ?, 0.7)", [(d,) for d in every])
        desk.executemany("INSERT OR REPLACE INTO factors_daily VALUES ('rf_m', ?, 0.3)", [(d,) for d in every])
        sets = {
            boardmodel.MOMENTUM_SET: boardmodel.BIG + boardmodel.MID,
            boardmodel.PROFIT_SET: (boardmodel.HIGH_PROFIT, boardmodel.LOW_PROFIT_MID),
            boardmodel.YIELD_SET: boardmodel.YIELDS,
        }
        for set_name, names in sets.items():
            for name in names:
                rows = [(set_name, name, d, 1.0 + columns.get(name, 0.0) + (0.2 if i % 2 else -0.2)) for i, d in enumerate(every)]
                desk.executemany("INSERT OR REPLACE INTO french_returns VALUES (?, ?, ?, ?)", rows)
        if cutoffs:
            for name, cut in zip(boardmodel.QUINTILES, (-20.0, -5.0, 5.0, 20.0), strict=True):
                desk.executemany("INSERT OR REPLACE INTO french_returns VALUES (?, ?, ?, ?)", [(boardmodel.CUTOFF_SET, name, d, cut) for d in every])


def stock(desk, symbol, series):
    with desk:
        desk.executemany("INSERT OR REPLACE INTO prices_daily VALUES (?, ?, ?, ?, 'test')", [(symbol, d, round(v * 1.01, 6), v) for d, v in series])


@pytest.fixture
def desk(cfg):
    conn = connect(cfg.desk_db)
    schema.apply(conn)
    conn.executescript(estimates.SCHEMA)
    yield conn
    conn.close()


def market(desk):
    days = sessions(900)
    paths = {
        "SPY": path(days),
        "NEWCO": path(days, beta=1.5, own=0.01, lift=0.001, start=80.0),
        "WTCH": path(days, beta=0.8, own=0.012, start=40.0),
        "BLIND": path(days, beta=1.1, own=0.01),
        "PAYER": path(days, beta=0.7, own=0.004, start=30.0),
        "THEME": path(days, beta=1.2, own=0.015, lift=-0.002),
        "ROKT": path(days, beta=2.0, own=0.09, lift=-0.002, start=50.0),
        "ODD": path(days, beta=1.0, own=0.01),
    }
    for symbol, (series, _) in paths.items():
        stock(desk, symbol, series)
    stock(desk, "YOUNG", path(days)[0][-100:])
    return paths


# ---- Ken French: edges and cutoffs ----


def test_an_edge_counts_only_where_the_long_sample_is_firm_then_it_is_the_mean_of_the_two_recent_samples():
    every = months()
    flat = {d: 1.0 for d in every}
    firm = {d: 1.0 + (0.5 if d >= "2010-01-01" else 0.3 if d >= "1990-01-01" else 0.1) + (0.2 if i % 2 else -0.2) for i, d in enumerate(every)}
    noise = {d: 1.0 + (8.0 if i % 2 else -8.0) + (0.4 if d >= "1990-01-01" else 0.0) for i, d in enumerate(every)}
    since_1990 = [firm[d] - 1.0 for d in every if d >= "1990-01-01"]
    since_2010 = [firm[d] - 1.0 for d in every if d >= "2010-01-01"]
    want = (sum(since_1990) / len(since_1990) + sum(since_2010) / len(since_2010)) / 2 * 12
    assert boardmodel.spread(firm, flat) == pytest.approx(want, abs=1e-9) and 4.5 < want < 5.5
    assert boardmodel.spread(noise, flat) == 0.0
    assert boardmodel.spread({d: v for d, v in firm.items() if d >= "2025-06-01"}, flat) is None and boardmodel.spread(None, flat) is None


def test_the_edge_table_halves_momentum_and_needs_every_column(desk):
    french(desk)
    got = boardmodel.edges(desk, boardmodel.market_months(desk))
    assert got["momentum_big"] == pytest.approx([-1.2, 0.0, 0.0, 0.0, 0.9], abs=0.01) and got["momentum_mid"][0] == pytest.approx(-1.8, abs=0.01)
    assert got["earnings_yield"] == pytest.approx([-1.2, 0.0, 0.0, 0.0, 0.6, 1.2], abs=0.01)
    assert got["high_profit_big"] == pytest.approx(1.2, abs=0.01) and got["low_profit_mid"] == 0.0 and got["through"] == "2026-10-01"
    with desk:
        desk.execute("DELETE FROM french_returns WHERE name='BIG HiOP'")
    assert boardmodel.edges(desk, boardmodel.market_months(desk)) is None


def test_momentum_cutoffs_are_the_french_breakpoints_relative_to_the_market(desk):
    french(desk)
    got = boardmodel.momentum_cutoffs(desk, boardmodel.market_months(desk))
    year = 1.01**11
    assert got == pytest.approx([0.8 / year - 1, 0.95 / year - 1, 1.05 / year - 1, 1.2 / year - 1], abs=1e-9)
    assert [boardmodel.bucket(v, got) for v in (-0.5, -0.2, -0.1, 0.0, 0.5)] == [0, 1, 2, 3, 4]
    with desk:
        desk.execute("DELETE FROM french_returns WHERE set_name=? AND date < '2025-06-01'", (boardmodel.CUTOFF_SET,))
    assert boardmodel.momentum_cutoffs(desk, boardmodel.market_months(desk)) is None


# ---- The forecast ----


def test_the_forecast_for_the_market_itself_follows_the_stated_formula():
    m = dict(boardmodel.MARKET)
    f = {"vol": 0.16, "beta": 1.0, "te": 0.0, "price": 500.0, "off_high": -0.1, "ytd": 0.05, "days": 756}
    got = boardmodel.numbers(f, 0.0, 0.0, m, is_bar=True)
    assert got["r12"] == [-13.0, 7.0, 31.0] and got["g12"] == 66.0 and got["r5"] == [-2.6, 6.7, 17.0]
    assert got["b12"] is None and got["b5"] is None and got["vol"] == 16.0 and got["e"] == 0.0
    drift, bar = math.log(1.081 + 0.02) - 0.3**2 / 2, math.log(1.081) - 0.16**2 / 2
    name = boardmodel.numbers(f | {"vol": 0.3, "te": 0.25}, 3.0, 2.0, m)
    assert name["b12"] == round(boardmodel.N.cdf((math.log(1.081 + 0.03) - 0.045 - bar) / 0.25) * 100)
    assert name["b5"] == round(boardmodel.N.cdf((drift - bar) * math.sqrt(5) / 0.25) * 100) and name["e"] == 2.0
    assert boardmodel.expected(2.0, m) == pytest.approx(0.081 + 0.5 * 0.67 * 0.04)


# ---- The weekly run ----


def test_the_run_recomputes_each_row_by_its_rule_from_the_desks_own_prices(cfg, desk):
    french(desk)
    paths = market(desk)
    got = boardmodel.run(BOARD, desk, cfg, None, TODAY)
    top, own = got["ranked"], got["holdings"]
    assert got["status"] == "ok" and got["computed"] == TODAY and got["prices_through"] == TODAY and got["benchmark"] == "SPY"
    assert got["french_through"] == "2026-10" and got["momentum_cutoffs_from"] == "french" and got["key"] == boardmodel.key(BOARD)
    assert top["SPY"]["model"] == "desk" and top["SPY"]["b5"] is None and top["SPY"]["beta"] == 1.0 and top["SPY"]["rule"] == "market"
    bar, mine = paths["SPY"][1][-756:], paths["NEWCO"][1][-756:]
    new = top["NEWCO"]
    assert new["beta"] == pytest.approx(covariance(mine, bar) / variance(bar), abs=0.006) and new["vol"] == round(stdev(mine) * math.sqrt(252) * 100)
    assert new["days"] == 756 and new["momentum_bucket"] == 5 and new["price"] == round(paths["NEWCO"][0][-1][1] * 1.01, 2)
    assert new["fwd_eps_from"] == "file" and new["pe"] == round(new["price"] / 10.0, 1) and new["ceiling"] == 200.0
    yield_pts = [-1.2, 0.0, 0.0, 0.0, 0.6, 1.2][new["earnings_yield_bucket"]]
    assert new["earnings_yield_bucket"] == boardmodel.bucket(100 / new["pe"] / 1.1, [2.7, 4.15, 5.75, 8.41]) + 1
    assert new["e"] == pytest.approx(1.2 + yield_pts + 0.9 / 5, abs=0.06)
    assert top["WTCH"]["model"] == "desk" and top["WTCH"]["rule"] == "name"
    assert top["PAIR"]["model"] == "desk" and "price" not in top["PAIR"]
    assert top["PAIR"]["e"] == pytest.approx((new["e"] + top["WTCH"]["e"]) / 2, abs=0.11)
    assert min(new["vol"], top["WTCH"]["vol"]) > top["PAIR"]["vol"] or top["PAIR"]["vol"] < max(new["vol"], top["WTCH"]["vol"])
    assert own["PAYER"]["e"] == -0.8 and own["PAYER"]["model"] == "desk"
    assert own["THEME"]["momentum_bucket"] == 1 and own["THEME"]["e"] == pytest.approx(-1.2 / 5, abs=0.06)
    assert own["ROKT"]["vol"] == 80.0 and own["ROKT"]["e"] == pytest.approx(-1.2 + -1.8 / 5, abs=0.06)
    assert top["BLIND"] == {"model": "file", "model_note": "Keeps the advisor's numbers: it has no forward earnings estimate yet."}
    assert own["YOUNG"]["model"] == "file" and "100 days" in own["YOUNG"]["model_note"] and "253" in own["YOUNG"]["model_note"]
    assert own["ODD"] == {"model": "file", "model_note": "Keeps the advisor's numbers: no rule is written for this row."}
    assert got["waiting"] == 2


def test_the_desks_newer_forward_estimate_replaces_the_files(cfg, desk):
    french(desk)
    market(desk)
    row = ("NEWCO", "2026-11-03", None, 8.0, None, None, None, "test", "2026-11-03T22:00:00+00:00")
    old = ("WTCH", "2026-10-01", None, 9.0, None, None, None, "test", "2026-10-01T22:00:00+00:00")
    with desk:
        desk.executemany("INSERT INTO forward_estimates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [row, old])
    got = boardmodel.run(BOARD, desk, cfg, None, TODAY)["ranked"]
    assert got["NEWCO"]["fwd_eps"] == 8.0 and got["NEWCO"]["fwd_eps_from"] == "desk" and got["NEWCO"]["fwd_eps_day"] == "2026-11-03"
    assert got["NEWCO"]["ceiling"] == 160.0 and got["WTCH"]["fwd_eps"] == 2.0 and got["WTCH"]["fwd_eps_from"] == "file"


def test_the_run_is_weekly_but_retries_daily_while_a_row_waits_and_at_once_when_the_file_changes():
    done = {"status": "ok", "key": "k", "computed": "2026-11-04", "waiting": 0}
    assert not boardmodel.due(done, "k", "2026-11-10") and boardmodel.due(done, "k", "2026-11-11")
    assert not boardmodel.due(done | {"waiting": 2}, "k", "2026-11-04") and boardmodel.due(done | {"waiting": 2}, "k", "2026-11-05")
    assert boardmodel.due(done, "other", "2026-11-05") and boardmodel.due(None, "k", "2026-11-05")
    assert boardmodel.due(done | {"status": "not_ready"}, "k", "2026-11-04")
    assert boardmodel.key(BOARD) != boardmodel.key(BOARD | {"method": {}}) and boardmodel.key(BOARD) == boardmodel.key(BOARD | {"written": "2027-01-01"})


def test_without_the_french_files_or_the_fund_history_the_run_says_why(cfg, desk):
    assert boardmodel.run(None, desk, cfg, None, TODAY)["note"] == boardmodel.NO_BOARD
    assert boardmodel.run(BOARD, desk, cfg, None, TODAY) | {"key": None} == {
        "as_of": TODAY,
        "status": "not_ready",
        "key": None,
        "computed": None,
        "note": boardmodel.NO_FRENCH,
        "ranked": {},
        "holdings": {},
        "waiting": 0,
    }
    french(desk, cutoffs=False)
    assert boardmodel.run(BOARD, desk, cfg, None, TODAY)["note"] == boardmodel.NO_FRENCH
    given = BOARD | {"method": BOARD["method"] | {"momentum_cutoffs": [-27.4, -12.7, 0.1, 17.2]}}
    assert boardmodel.run(given, desk, cfg, None, TODAY)["note"] == boardmodel.NO_BAR
    market(desk)
    got = boardmodel.run(given, desk, cfg, None, TODAY)
    assert got["status"] == "ok" and got["momentum_cutoffs_from"] == "file" and got["momentum_cutoffs_pts"] == [-27.4, -12.7, 0.1, 17.2]


def test_a_stale_symbol_keeps_the_advisors_numbers(desk):
    days = sessions(900)
    bar = [(d, v, v) for d, v in path(days)[0]]
    old = [(d, v, v) for d, v in path(days[:-20])[0]]
    assert boardmodel.features(old, bar) == f"its newest price here is from {days[-21]}."
    fresh = boardmodel.features(bar, bar)
    assert fresh["te"] == 0.0 and fresh["beta"] == 1.0 and fresh["days"] == 756 and fresh["day"] == TODAY


def test_a_flat_price_or_a_broken_input_never_stops_the_engine_build(cfg, desk, monkeypatch):
    from desk.engine import core

    days = sessions(900)
    bar = [(d, v, v) for d, v in path(days)[0]]
    assert boardmodel.features([(d, 1.0, 1.0) for d in days], bar) == "its price has not moved, so it has no swing to measure."
    monkeypatch.setattr(boardmodel, "run", lambda *a: 1 / 0)
    got = core._board_model(cfg, desk, TODAY)
    assert got["status"] == "not_ready" and got["note"] == boardmodel.FAILED and got["error"] == "ZeroDivisionError" and got["ranked"] == {}


# ---- The route ----


def test_the_route_lays_the_desks_numbers_over_the_file_and_re_ranks(cfg, desk, client, monkeypatch):
    french(desk)
    market(desk)
    body = boardmodel.run(BOARD, desk, cfg, None, TODAY)
    with desk:
        desk.execute("INSERT OR REPLACE INTO engine_views VALUES (?, ?, ?)", (boardmodel.NAME, TODAY, json.dumps(body)))
    monkeypatch.setitem(sys.modules, "desk.decisions.strategyboard", types.SimpleNamespace(load=lambda cfg: BOARD))
    got = client.get("/api/engine/strategy-board").json()
    assert got["source"] == "desk" and got["prices_through"] == TODAY and got["written"] == "2026-11-01"
    assert got["model"] == {
        "status": "ok",
        "note": None,
        "computed": TODAY,
        "prices_through": TODAY,
        "benchmark": "SPY",
        "french_through": "2026-10",
        "every_days": 7,
        "desk_rows": 7,
        "file_rows": 3,
    }
    names = [r["s"] for r in got["ranked"]]
    assert names[:2] == ["SPY", "PAIR"] and set(names[2:]) == {"NEWCO", "WTCH", "BLIND"}
    assert [r["b5"] for r in got["ranked"][2:]] == sorted((r["b5"] for r in got["ranked"][2:]), reverse=True)
    rows = {r["s"]: r for r in got["ranked"] + got["holdings"]}
    assert rows["NEWCO"]["model"] == "desk" and rows["NEWCO"]["pe"] != 9.9 and rows["NEWCO"]["chip"] == "Passes" and rows["NEWCO"]["n"] == "New Company"
    assert rows["BLIND"]["model"] == "file" and rows["BLIND"]["vol"] == 30.0 and rows["BLIND"]["b5"] == 44.0
    assert rows["YOUNG"]["vol"] == 12.0 and rows["ODD"]["b5"] == 41.0 and rows["SPY"]["g12"] != 1.0
    assert got["method"]["desk"]["returns"] == boardmodel.RETURNS and got["method"]["desk"]["edges_pts"]["high_profit_big"] == 1.2
    assert got["method"]["market_vol"] == 0.16


def test_a_board_the_desk_has_not_recomputed_stays_the_files_and_says_so(cfg, desk, client, monkeypatch):
    stale = {"status": "ok", "key": "another-file", "ranked": {"NEWCO": {"model": "desk", "b5": 99.0}}, "holdings": {}}
    with desk:
        desk.execute("INSERT OR REPLACE INTO engine_views VALUES (?, ?, ?)", (boardmodel.NAME, TODAY, json.dumps(stale)))
    monkeypatch.setitem(sys.modules, "desk.decisions.strategyboard", types.SimpleNamespace(load=lambda cfg: BOARD))
    got = client.get("/api/engine/strategy-board").json()
    assert got["source"] == "file" and got["prices_through"] == "2026-10-30" and [r["s"] for r in got["ranked"]] == [r["s"] for r in BOARD["ranked"]]
    assert got["model"]["status"] == "not_ready" and got["model"]["note"] and got["model"]["desk_rows"] == 0
    assert all(r["model"] == "file" and r["model_note"] is None for r in got["ranked"] + got["holdings"]) and "desk" not in got["method"]
